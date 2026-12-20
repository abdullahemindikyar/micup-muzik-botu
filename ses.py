"""Micup ses kanalı bağlantısı (LiveKit) ve çalma döngüsü."""

import asyncio
import base64
import json
import logging
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import replace

import discord
import numpy as np
from livekit import rtc

import dinle
import ekran
import muzik

log = logging.getLogger("micup.ses")

EKRAN_FPS = 20  # yalnız söz kayarken; durağanken saniyede 2 kare gider


def kamera_izni(token):
    """Sunucunun verdiği LiveKit izninde kamera yayını var mı? Micup bunu "Yayın" (STREAM) iznine bağlıyor."""
    try:
        govde = token.split(".")[1]
        izin = json.loads(base64.urlsafe_b64decode(govde + "=" * (-len(govde) % 4)))["video"]
        kaynaklar = izin.get("canPublishSources")
        return izin.get("canPublish", True) and (not kaynaklar or "camera" in kaynaklar)
    except (IndexError, KeyError, ValueError, AttributeError):
        return False


class MicupSes(discord.VoiceProtocol):
    """discord.py'nin ses istemcisinin yerine geçer: op 4 gönderir, gelen izinle LiveKit'e bağlanır."""

    def __init__(self, client, channel):
        super().__init__(client, channel)
        self.kaynak = rtc.AudioSource(muzik.ORNEKLEME, 2, queue_size_ms=400)
        self.oda = None
        self.baglanti_id = None
        self.dinliyor = False
        self.dinleyici = None
        self._dinlenen = None  # replik oyununda sırası gelenin kimliği
        self.kapaninca = None
        self.ekran_acik = True
        self.ekran_izni = False
        self.goruntu = None  # rtc.VideoSource; yalnız yayındayken dolu
        self._goruntu_yayini = None
        self._ekran_kilidi = asyncio.Lock()
        self._izin = None
        self._kilit = asyncio.Lock()
        self._bitti = False

    # --- gateway ---

    async def _durum_gonder(self, kanal_id):
        veri = {
            "guild_id": str(self.channel.guild.id),
            "channel_id": str(kanal_id) if kanal_id else None,
            "self_mute": False,
            # Dinlemiyorken kanalda "sağır" görünür; kimse gizlice dinlendiğini sanmasın.
            "self_deaf": not self.dinliyor and self._dinlenen is None,
            "self_video": self.goruntu is not None and kanal_id is not None,
        }
        if self.baglanti_id:
            veri["connection_id"] = self.baglanti_id
        ws = self.client._connection._get_websocket(self.channel.guild.id)
        await ws.send_as_json({"op": 4, "d": veri})

    async def connect(self, *, timeout, reconnect, self_deaf=False, self_mute=False):
        self._izin = asyncio.get_running_loop().create_future()
        await self._durum_gonder(self.channel.id)
        try:
            veri = await asyncio.wait_for(self._izin, timeout)
        finally:
            self._izin = None
        await self._odaya_gir(veri)

    async def on_voice_server_update(self, data):
        if self._izin and not self._izin.done():
            self._izin.set_result(data)
        elif not self._bitti:  # başka kanala taşındı ya da bölge değişti
            await self._odaya_gir(data)

    async def on_voice_state_update(self, data):
        if self._bitti or self._izin or not self.baglanti_id:
            return
        if data.get("channel_id") is None and data.get("connection_id") in (None, self.baglanti_id):
            await self.disconnect(force=True)

    # --- LiveKit ---

    async def _odaya_gir(self, veri):
        async with self._kilit:
            eski, self.oda = self.oda, None
            self._goruntu_yayini = None
            if eski:
                await eski.disconnect()
            self.baglanti_id = veri.get("connection_id")
            kanal = self.channel.guild.get_channel(int(veri.get("channel_id") or self.channel.id))
            self.channel = kanal or self.channel

            secenek = rtc.RoomOptions(auto_subscribe=False)
            if anahtar := veri.get("e2ee_key"):
                secenek.encryption = rtc.E2EEOptions(
                    key_provider_options=rtc.KeyProviderOptions(shared_key=anahtar.encode())
                )
            oda = rtc.Room()
            oda.on("track_published", self._abone)
            oda.on("track_subscribed", self._iz_geldi)
            oda.on("disconnected", lambda *_: self._oda_koptu(oda))
            await asyncio.wait_for(oda.connect(veri["endpoint"], veri["token"], secenek), 25)
            self.oda = oda

            iz = rtc.LocalAudioTrack.create_audio_track("muzik", self.kaynak)
            yayin = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE, dtx=False)
            yayin.audio_encoding.max_bitrate = min(getattr(self.channel, "bitrate", None) or 96000, 128000)
            await oda.local_participant.publish_track(iz, yayin)
            self._abonelikleri_ayarla()
            log.info("Ses kanalına girildi: %s", self.channel)
            self.ekran_izni = kamera_izni(veri["token"])
        await self.ekrani_ayarla(self.ekran_acik)

    async def ekrani_ayarla(self, acik):
        """Görüntü yayınını açar/kapatır. Olmazsa müzik görüntüsüz devam eder."""
        self.ekran_acik = acik
        async with self._ekran_kilidi:
            oda, onceki = self.oda, self.goruntu
            if not oda or self._bitti:
                return
            try:
                if acik and self.ekran_izni:
                    if self._goruntu_yayini is None:
                        await asyncio.wait_for(self._goruntu_yayinla(oda), 10)
                else:
                    yayin, self._goruntu_yayini, self.goruntu = self._goruntu_yayini, None, None
                    if yayin:
                        await asyncio.wait_for(oda.local_participant.unpublish_track(yayin.sid), 10)
            except Exception as hata:
                log.warning("Görüntü yayını ayarlanamadı: %r", hata)
                if self._goruntu_yayini is None:
                    self.goruntu = None
            # Kanaldaki kamera simgesi yayına uysun; değişmediyse bildirilmez.
            if (self.goruntu is None) != (onceki is None) and not self._bitti:
                await self._durum_gonder(self.channel.id)

    async def _goruntu_yayinla(self, oda):
        # Ekran içeriği modu yazıyı keskin tutar: bant daralınca çözünürlük değil kare düşer.
        kaynak = rtc.VideoSource(ekran.EN, ekran.BOY, is_screencast=True)
        iz = rtc.LocalVideoTrack.create_video_track("ekran", kaynak)
        # Kamera olarak gider: ekran paylaşımında herkesin ayrıca "İzle"ye basması gerekirdi.
        yayin = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_CAMERA, simulcast=False)
        yayin.video_encoding.max_bitrate = 1_500_000
        yayin.video_encoding.max_framerate = EKRAN_FPS
        self._goruntu_yayini = await oda.local_participant.publish_track(iz, yayin)
        self.goruntu = kaynak
        log.info("Görüntü yayını açıldı")

    def goruntu_gonder(self, rgb):
        if self.goruntu:
            self.goruntu.capture_frame(rtc.VideoFrame(ekran.EN, ekran.BOY, rtc.VideoBufferType.RGB24, rgb))

    def _abone(self, yayin, kisi):
        if yayin.kind == rtc.TrackKind.KIND_AUDIO and yayin.source == rtc.TrackSource.SOURCE_MICROPHONE:
            yayin.set_subscribed(self.dinliyor or kisi.identity == self._dinlenen)

    def _abonelikleri_ayarla(self):
        for kisi in self.oda.remote_participants.values():
            for yayin in kisi.track_publications.values():
                self._abone(yayin, kisi)

    def _iz_geldi(self, iz, yayin, kisi):
        if self.dinliyor and self.dinleyici and iz.kind == rtc.TrackKind.KIND_AUDIO:
            self.dinleyici.izle(iz, kisi.identity)

    @asynccontextmanager
    async def dinlenen(self, uye_id):
        """Yalnız bu üyenin mikrofonunu geçici olarak açar. kaydet(süre, seviye) işlevini verir; duyulmuyorsa None."""
        kisiler = self.oda.remote_participants.values() if self.oda else ()
        kisi = next((k for k in kisiler if k.identity.split("_")[:2] == ["user", str(uye_id)]), None)
        if kisi is None:
            yield None
            return

        def mikrofon():
            for yayin in kisi.track_publications.values():
                if yayin.source == rtc.TrackSource.SOURCE_MICROPHONE and yayin.track:
                    return yayin.track

        self._dinlenen = kisi.identity
        try:
            await self._durum_gonder(self.channel.id)
            self._abonelikleri_ayarla()
            for _ in range(60):
                if mikrofon():
                    break
                await asyncio.sleep(0.05)
            iz = mikrofon()

            async def kaydet(sure, seviye):
                akis = rtc.AudioStream(iz, sample_rate=dinle.HZ, num_channels=1, frame_size_ms=dinle.KARE_MS)
                parcalar = []

                async def topla():
                    async for olay in akis:
                        kare = np.frombuffer(olay.frame.data, np.int16).astype(np.float32) / 32768
                        parcalar.append(kare)
                        seviye[0] = max(seviye[0] * 0.8, min(1.0, float(np.sqrt(np.mean(kare**2))) * 8))

                toplama = asyncio.create_task(topla())
                try:
                    await asyncio.sleep(sure)
                finally:
                    toplama.cancel()
                    await akis.aclose()
                return np.concatenate(parcalar) if parcalar else np.zeros(0, np.float32)

            yield kaydet if iz else None
        finally:
            self._dinlenen = None
            if self.oda and not self._bitti:
                self._abonelikleri_ayarla()
                await self._durum_gonder(self.channel.id)

    async def dinlemeyi_ayarla(self, dinleyici):
        """Dinleyici verilirse mikrofonlara abone olur, None ise bırakır."""
        eski, self.dinleyici = self.dinleyici, dinleyici
        self.dinliyor = dinleyici is not None
        if eski:
            eski.kapat()
        if self.oda:
            self._abonelikleri_ayarla()
        await self._durum_gonder(self.channel.id)

    def _oda_koptu(self, oda):
        if oda is self.oda and not self._bitti:
            log.warning("Ses bağlantısı koptu")
            asyncio.create_task(self.disconnect(force=True))

    async def disconnect(self, *, force=False):
        if self._bitti:
            return
        self._bitti = True
        if self.dinleyici:
            self.dinleyici.kapat()
        try:
            await self._durum_gonder(None)
        except Exception as hata:
            log.debug("Ayrılma bildirimi gönderilemedi: %s", hata)
        if self.oda:
            await self.oda.disconnect()
        self.cleanup()
        if self.kapaninca:
            self.kapaninca()


class Calar:
    """Bir sunucunun kuyruğu. Kuyruk bitince benzer şarkılardan devam eder."""

    def __init__(self, ses, duyur):
        self.ses = ses
        self.duyur = duyur
        self.panel = None
        self.oyun = None
        self.oyun_gorevi = None
        self.oyun_sahnesi = None  # doluysa ekranda şarkı yerine bunun döndürdüğü resim görünür
        self.kuyruk = deque()
        self.oneriler = deque()
        self.gecmis = deque(maxlen=200)
        self.simdiki = None
        self.otomatik = True
        self.seviye = 0.5
        self._gec = asyncio.Event()
        self._devam = asyncio.Event()
        self._devam.set()
        self._yeni = asyncio.Event()
        self._ornek = 0  # şarkının başından bu yana yayına verilen örnek sayısı
        self._sar = None
        self._gorev = asyncio.create_task(self._dongu())
        self._ekran_gorevi = asyncio.create_task(self._ekran_dongusu())

    # --- kumanda ---

    def _degisti(self):
        if self.panel:
            self.panel.yenile_yakinda()

    def ekle(self, sarki):
        """Kuyruktaki sırasını döndürür; 0 ise hemen çalacak."""
        bos = self.simdiki is None and not self.kuyruk
        onerideyiz = self.simdiki is not None and not self.simdiki.isteyen and not self.kuyruk
        self.kuyruk.append(sarki)
        self._yeni.set()
        self._hazirla(self.kuyruk[0])
        self._degisti()
        if onerideyiz:  # istek, otomatik çalan şarkıyı bekletmesin
            self.gec()
        return 0 if bos or onerideyiz else len(self.kuyruk)

    def gec(self):
        self._gec.set()
        self._devam.set()

    def onceki(self):
        """Bir önceki şarkıya döner; şu anki şarkı onun arkasına sıraya girer."""
        if self.simdiki and self._gec.is_set():
            raise muzik.MuzikHatasi("Şarkı değişiyor, bir saniye bekle.")
        calinan = 2 if self.simdiki else 1
        if len(self.gecmis) < calinan:
            raise muzik.MuzikHatasi("Bundan önce çalan şarkı yok.")
        for _ in range(calinan):
            # İnen ses kapatıldı, yeniden hazırlansın; kapak ve sözler dursun.
            self.kuyruk.appendleft(replace(self.gecmis.pop(), hazirlik=None))
        self._yeni.set()
        self.gec()

    @property
    def duraklatildi(self):
        return not self._devam.is_set()

    def duraklat(self):
        self._devam.clear()
        self.ses.kaynak.clear_queue()
        self._degisti()

    def devam(self):
        self._devam.set()
        self._degisti()

    @property
    def konum(self):
        """Şu an duyulan saniye. Saatten değil verilen sesten hesaplanır; duraklatma ve takılmada kaymaz."""
        if self._sar is not None:
            return self._sar
        return max(0.0, self._ornek / muzik.ORNEKLEME - self.ses.kaynak.queued_duration)

    def sar(self, saniye):
        if not self.simdiki:
            raise muzik.MuzikHatasi("Şu an çalan şarkı yok.")
        if self.simdiki.sure and saniye >= self.simdiki.sure:
            raise muzik.MuzikHatasi(f"Şarkı {ekran.sure_yaz(self.simdiki.sure)} sürüyor, daha kısa bir süre yaz.")
        self._sar = saniye
        self.ses.kaynak.clear_queue()

    @property
    def sonraki(self):
        if self.kuyruk:
            return self.kuyruk[0]
        return self.oneriler[0] if self.otomatik and self.oneriler else None

    def kapat(self):
        self._gorev.cancel()
        self._ekran_gorevi.cancel()
        if self.oyun_gorevi:
            self.oyun_gorevi.cancel()
        for sarki in (self.simdiki, *self.kuyruk, *self.oneriler):
            if sarki:
                self._birak(sarki)

    # --- hazırlık ---

    def _hazirla(self, sarki):
        if sarki.hazirlik is None:
            sarki.hazirlik = asyncio.create_task(asyncio.to_thread(muzik.indirmeye_basla, sarki))
            # Sırası gelmeden düşerse "exception was never retrieved" uyarısı çıkmasın.
            sarki.hazirlik.add_done_callback(lambda g: g.cancelled() or g.exception())
        self._ekrani_hazirla(sarki)
        return sarki.hazirlik

    def _ekrani_hazirla(self, sarki):
        if sarki.ekran is None and self.ses.goruntu:
            sarki.ekran = asyncio.create_task(asyncio.to_thread(muzik.ekran_bilgisi, sarki))
            sarki.ekran.add_done_callback(lambda g: g.cancelled() or g.exception())

    def _birak(self, sarki):
        if sarki.hazirlik is None:
            return

        def kapat(gorev):
            if not gorev.cancelled() and not gorev.exception():
                gorev.result().kapat()

        sarki.hazirlik.add_done_callback(kapat)

    async def _onerileri_doldur(self):
        if self.otomatik and not self.oneriler and self.gecmis:
            try:
                yeni = await asyncio.to_thread(muzik.benzerler, self.gecmis[-1], list(self.gecmis))
                self.oneriler.extend(yeni)
            except Exception as hata:
                log.warning("Benzer şarkılar alınamadı: %s", hata)

    async def _sonrakini_hazirla(self):
        await self._onerileri_doldur()
        if self.kuyruk:
            self._hazirla(self.kuyruk[0])
        elif self.otomatik and self.oneriler:
            self._hazirla(self.oneriler[0])
        self._degisti()

    def onerileri_yenile(self):
        for sarki in self.oneriler:
            self._birak(sarki)
        self.oneriler.clear()

    async def _siradaki(self):
        while True:
            self._yeni.clear()
            if self.kuyruk:
                self.onerileri_yenile()  # radyo, yeni istenen şarkıya göre kurulsun
                return self.kuyruk.popleft()
            await self._onerileri_doldur()
            if self.kuyruk:
                continue
            if self.otomatik and self.oneriler:
                return self.oneriler.popleft()
            await self._yeni.wait()

    # --- çalma ---

    async def _dongu(self):
        ust_uste_hata = 0
        while True:
            self.simdiki = None
            sarki = await self._siradaki()
            self._ornek, self._sar = 0, None
            self.simdiki = sarki
            self.gecmis.append(sarki)
            self._gec.clear()
            on_hazirlik = None
            try:
                indirme = await self._hazirla(sarki)
                on_hazirlik = asyncio.create_task(self._sonrakini_hazirla())
                if not self._gec.is_set() and not (self.panel and await self.panel.yeni_sarki()):
                    etiket = f"isteyen: {sarki.isteyen}" if sarki.isteyen else "benzer şarkı"
                    await self.duyur(f"🎶 **{sarki}** ({etiket})")
                await self._cal(indirme)
                ust_uste_hata = 0
            except asyncio.CancelledError:
                raise
            except Exception as hata:
                log.warning("%s çalınamadı: %s", sarki, hata)
                ust_uste_hata += 1
                await self.duyur(f"⚠️ **{sarki}** çalınamadı, geçiyorum.")
                if ust_uste_hata >= 3:
                    ust_uste_hata = 0
                    self.otomatik = False
                    await self.duyur("Art arda 3 şarkı açılmadı, otomatik devam etmeyi kapattım. `/otomatik` ile açabilirsin.")
            finally:
                if on_hazirlik and self._gorev.cancelling():
                    on_hazirlik.cancel()
                self._birak(sarki)

    async def _cal(self, indirme):
        kareler = muzik.pcm(indirme)

        def oku():  # 200 ms
            return [k for _, k in zip(range(10), kareler)]

        while not self._gec.is_set():
            await self._devam.wait()
            if self._gec.is_set():
                break
            if self._sar is not None:
                kareler.close()
                kareler = muzik.pcm(indirme, self._sar)
                self._ornek, self._sar = int(self._sar * muzik.ORNEKLEME), None
                self.ses.kaynak.clear_queue()
            # Yavaş bağlantıda veri beklerken de /geç hemen işlesin.
            okuma = asyncio.create_task(asyncio.to_thread(oku))
            gecis = asyncio.create_task(self._gec.wait())
            await asyncio.wait({okuma, gecis}, return_when=asyncio.FIRST_COMPLETED)
            gecis.cancel()
            if not okuma.done():
                indirme.kapat()
                await asyncio.wait({okuma})
                okuma.exception()
                break
            grup = okuma.result()
            if not grup:
                await self.ses.kaynak.wait_for_playout()
                if self._sar is not None:
                    continue
                return
            for kare in grup:
                await self._devam.wait()
                if self._gec.is_set() or self._sar is not None:
                    break
                ornek = (np.frombuffer(kare, np.int16) * self.seviye).astype(np.int16)
                await self.ses.kaynak.capture_frame(
                    rtc.AudioFrame(ornek.tobytes(), muzik.ORNEKLEME, 2, len(ornek) // 2)
                )
                self._ornek += len(ornek) // 2
        self.ses.kaynak.clear_queue()

    # --- görüntü ---

    async def _ekran_dongusu(self):
        sahne = sahne_kimligi = son_kare = son_anahtar = None
        dongu = asyncio.get_running_loop()
        son_gonderim = 0.0
        while True:
            await asyncio.sleep(1 / EKRAN_FPS)
            if not self.ses.goruntu:
                continue
            try:
                if oyun := self.oyun_sahnesi:
                    kare = await asyncio.to_thread(lambda: oyun().tobytes())
                    self.ses.goruntu_gonder(kare)
                    sahne_kimligi = son_anahtar = None  # oyun bitince şarkı baştan çizilsin
                    continue
                sarki = self.simdiki
                if sarki is None:
                    kimlik = anahtar = "boş"
                else:
                    self._ekrani_hazirla(sarki)
                    bilgi = (None, [])
                    if hazir := sarki.ekran.done() and not sarki.ekran.cancelled() and not sarki.ekran.exception():
                        bilgi = sarki.ekran.result()
                    kimlik = (sarki.id, bool(hazir))
                    if kimlik != sahne_kimligi:
                        sahne = await asyncio.to_thread(ekran.Sahne, sarki.ad, sarki.sanatci, sarki.sure, *bilgi)
                    durum = (self.konum, self.duraklatildi, str(self.sonraki or ""))
                    anahtar = sahne.anahtar(*durum)
                if (kimlik, anahtar) != (sahne_kimligi, son_anahtar):
                    cizim = ekran.bos_kare if sarki is None else lambda: sahne.kare(*durum)
                    son_kare = await asyncio.to_thread(lambda: cizim().tobytes())
                    sahne_kimligi, son_anahtar = kimlik, anahtar
                elif dongu.time() - son_gonderim < 0.5:
                    continue
                # Görüntü değişmese de ara sıra gönder; kanala yeni giren beklemesin.
                self.ses.goruntu_gonder(son_kare)
                son_gonderim = dongu.time()
            except Exception:
                log.exception("Görüntü çizilemedi")
                await asyncio.sleep(5)
