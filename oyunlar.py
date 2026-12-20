"""Ses kanalı oyunları: taş kağıt makas, paraşüt, replik, zar."""

import asyncio
import logging
import math
import os
import random
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import discord

import burc
import dinle
import fal
import muzik
import oyun_ekrani as cizim
import puanlar
from panel import aktif_calar, hata_bildir

log = logging.getLogger("micup.oyun")
EN_COK = 20
MAVI, YESIL, GRI, KIRMIZI = (
    discord.ButtonStyle.primary,
    discord.ButtonStyle.success,
    discord.ButtonStyle.secondary,
    discord.ButtonStyle.danger,
)
temiz = discord.utils.escape_markdown


@dataclass(eq=False)
class Oyuncu:
    id: int
    ad: str
    resim: bytes = field(default=None, repr=False)

    async def resmi_al(self, uye):
        try:
            self.resim = await asyncio.wait_for(uye.display_avatar.with_size(128).read(), 8)
        except Exception as hata:  # resim yoksa baş harfi çizilir
            log.info("%s profil resmi alınamadı: %r", self.ad, hata)


class _Dugmeler(discord.ui.View):
    """(yazı, biçim, async işlev) üçlülerinden butonlar."""

    def __init__(self, *tanimlar):
        super().__init__(timeout=None)
        for yazi, bicim, islev in tanimlar:
            dugme = discord.ui.Button(label=yazi, style=bicim)
            dugme.callback = islev
            self.add_item(dugme)

    async def on_error(self, i, hata, oge):
        await hata_bildir(i, hata)


class Oyun:
    ad = kural = ""
    LOBI_SN = 30
    SON_SN = 8

    def __init__(self, calar, kanal, baslatan):
        self.calar, self.kanal = calar, kanal
        self.baslatan = baslatan.id
        self.oyuncular = {}
        self.mesaj = None
        self._gorunum = None
        self._basla = asyncio.Event()
        self._iptal = False
        self._gorevler = set()
        self._kat(baslatan)

    # --- ortak parçalar ---

    def _kat(self, uye):
        o = self.oyuncular[uye.id] = Oyuncu(uye.id, uye.display_name)
        gorev = asyncio.create_task(o.resmi_al(uye))
        self._gorevler.add(gorev)
        gorev.add_done_callback(self._gorevler.discard)

    async def _mesaj(self, metin, *dugmeler):
        """Oyunun sohbetteki tek mesajını günceller."""
        eski, self._gorunum = self._gorunum, _Dugmeler(*dugmeler) if dugmeler else None
        icerik = {"content": f"**{self.ad}**\n{metin}", "allowed_mentions": discord.AllowedMentions.none()}
        if self.mesaj is None:
            if self._gorunum:
                icerik["view"] = self._gorunum
            self.mesaj = await self.kanal.send(**icerik)
        else:
            await self.mesaj.edit(view=self._gorunum, **icerik)
        if eski:
            eski.stop()

    def _ekran(self, ciz):
        """ciz(geçen saniye) -> resim. Ekran kapalıysa oyun sohbetten sürer."""
        bas = time.monotonic()
        self.calar.oyun_sahnesi = lambda: ciz(time.monotonic() - bas)

    async def _bekle(self, olay, sure):
        try:
            await asyncio.wait_for(olay.wait(), sure)
        except asyncio.TimeoutError:
            pass

    def _odul_ver(self, gruplar):
        """gruplar: [[birinciler], [ikinciler], ...]. Tek kişilik oyun puan getirmez."""
        if len(self.oyuncular) < 2:
            return
        kazanc, sira = [], 0
        for grup in gruplar:
            if sira >= len(puanlar.ODUL):
                break
            kazanc += [(o.id, o.ad, puanlar.ODUL[sira], sira == 0) for o in grup]
            sira += len(grup)
        puanlar.ekle(self.kanal.guild.id, kazanc)

    # --- akış ---

    async def calistir(self):
        try:
            if await self._lobi():
                await self.oyna()
        except asyncio.CancelledError:
            if self.mesaj:
                asyncio.get_running_loop().create_task(self._kapanis("Oyun yarıda kaldı."))
            raise
        except Exception:
            log.exception("%s oyunu bozuldu", self.ad)
            await self._kapanis("Oyunda bir şey ters gitti, kapattım.")
        finally:
            self.calar.oyun_sahnesi = None
            self.calar.oyun = None

    async def _kapanis(self, metin):
        try:
            await self._mesaj(metin)
        except discord.HTTPException as hata:
            log.info("Oyun mesajı kapatılamadı: %s", hata)

    def _lobi_metni(self):
        adlar = ", ".join(temiz(o.ad) for o in self.oyuncular.values())
        return f"{self.kural}\n\nKatılanlar ({len(self.oyuncular)}): {adlar}\nOyun {self.LOBI_SN} saniye içinde başlar."

    async def _lobi(self):
        async def katil(i):
            aktif_calar(i)
            if self._basla.is_set():
                raise muzik.MuzikHatasi("Oyun başladı, bir sonrakine katılırsın.")
            if i.user.id in self.oyuncular:
                if i.user.id == self.baslatan:
                    raise muzik.MuzikHatasi("Oyunu sen açtın; vazgeçtiysen İptal'e bas.")
                del self.oyuncular[i.user.id]
            elif len(self.oyuncular) >= EN_COK:
                raise muzik.MuzikHatasi(f"Oyun dolu, en çok {EN_COK} kişi.")
            else:
                self._kat(i.user)
            await i.response.edit_message(
                content=f"**{self.ad}**\n{self._lobi_metni()}", allowed_mentions=discord.AllowedMentions.none()
            )

        def yalniz_baslatan(iptal):
            async def islev(i):
                if i.user.id != self.baslatan:
                    raise muzik.MuzikHatasi("Bunu yalnız oyunu açan yapabilir.")
                self._iptal = iptal
                self._basla.set()
                await i.response.defer()

            return islev

        self._ekran(lambda t: cizim.lobi(self.ad, self.kural, list(self.oyuncular.values()), 1 - t / self.LOBI_SN))
        await self._mesaj(
            self._lobi_metni(),
            ("✋ Katıl / Ayrıl", YESIL, katil),
            ("▶️ Başlat", MAVI, yalniz_baslatan(False)),
            ("İptal", KIRMIZI, yalniz_baslatan(True)),
        )
        await self._bekle(self._basla, self.LOBI_SN)
        self._basla.set()
        if self._iptal:
            await self._mesaj("Oyun iptal edildi.")
        return not self._iptal

    async def oyna(self):
        raise NotImplementedError


# --- taş kağıt makas ---

YENER = {"taş": "makas", "makas": "kağıt", "kağıt": "taş"}


def tkm_elenenler(secimler):
    """secimler: {oyuncu: seçim ya da None}. Elenenlerin kümesi; beraberlikte boş.

    Seçmeyen elenir. Kalabalıkta üç seçim birden çıkınca klasik kural hep berabere kalırdı; onun yerine
    yendiğine göre en çok yenilen seçim elenir. İki çeşit seçimde bu, bildiğimiz kuralla aynıdır.
    """
    secen = [s for s in secimler.values() if s]
    if not secen:
        return set()
    skor = {s: secen.count(YENER[s]) - sum(YENER[d] == s for d in secen) for s in secen}
    en_az = min(skor.values())
    kotu = {s for s in skor if skor[s] == en_az} if en_az < max(skor.values()) else set()
    return {o for o, s in secimler.items() if not s or s in kotu}


class TasKagitMakas(Oyun):
    ad = "✊ Taş Kağıt Makas"
    kural = "Herkes gizlice seçer, kaybeden elenir."
    SECIM_SN = 15
    SAYIM_SN = 3  # ekranda taş-kağıt-makas sayımı; sohbet sonucu ondan önce söylemesin
    ACILIS_SN = 3.5
    EN_COK_TUR = 15

    async def oyna(self):
        yasayan = dict(self.oyuncular)
        bot = None
        if len(yasayan) == 1:
            ben = self.kanal.guild.me
            bot = yasayan[ben.id] = Oyuncu(ben.id, ben.display_name)
            await bot.resmi_al(ben)
        sirali = []
        tur = 0
        while len(yasayan) > 1 and tur < self.EN_COK_TUR:
            tur += 1
            secimler = await self._sectir(tur, list(yasayan.values()), bot)
            if not secimler:
                await self._mesaj("Kimse seçim yapmadı, oyun bitti.")
                return
            elenen = tkm_elenenler({k: secimler.get(k) for k in yasayan})
            kalan = [o for k, o in yasayan.items() if k not in elenen]
            if not elenen:
                metin = "Berabere! Tekrar"
            elif len(kalan) == 1:
                metin = f"{kalan[0].ad} kazandı!"
            else:
                metin = f"{len(elenen)} kişi elendi"
            self._sonucu_goster(tur, list(yasayan.values()), secimler, elenen, metin)
            await asyncio.sleep(self.SAYIM_SN)
            eller = "\n".join(
                f"{cizim.ELLER.get(secimler.get(k), '💤')} {temiz(o.ad)}" + (" ❌" if k in elenen else "")
                for k, o in yasayan.items()
            )
            await self._mesaj(f"{tur}. tur\n{eller}\n\n**{temiz(metin)}**")
            await asyncio.sleep(self.ACILIS_SN)
            if elenen:
                sirali.insert(0, [yasayan.pop(k) for k in elenen])
        sirali.insert(0, list(yasayan.values()))
        await asyncio.to_thread(self._odul_ver, sirali)

    def _sonucu_goster(self, tur, oyuncular, secimler, elenen, metin):
        self._ekran(lambda t: cizim.tkm_sonuc(tur, oyuncular, secimler, elenen, metin, t))

    async def _sectir(self, tur, oyuncular, bot):
        """{oyuncu id: seçim}; gerçek oyunculardan hiçbiri seçmediyse boş."""
        secimler, bitti = {}, asyncio.Event()
        gercek = {o.id for o in oyuncular if o is not bot}

        def sec(secim):
            async def islev(i):
                if i.user.id not in gercek:
                    raise muzik.MuzikHatasi("Bu turda oynamıyorsun.")
                if bitti.is_set():
                    raise muzik.MuzikHatasi("Seçim bitti.")
                secimler[i.user.id] = secim
                if gercek <= secimler.keys():
                    bitti.set()
                await i.response.send_message(f"Seçimin: {cizim.ELLER[secim]} {secim}", ephemeral=True)

            return islev

        self._ekran(lambda t: cizim.tkm_secim(tur, oyuncular, set(secimler), 1 - t / self.SECIM_SN))
        await self._mesaj(
            f"{tur}. tur · {len(oyuncular)} kişi. {self.SECIM_SN} saniyen var, seçmeyen elenir.",
            ("✊ Taş", GRI, sec("taş")),
            ("✋ Kağıt", GRI, sec("kağıt")),
            ("✌️ Makas", GRI, sec("makas")),
        )
        await self._bekle(bitti, self.SECIM_SN)
        bitti.set()
        sonuc = dict(secimler)
        if sonuc and bot:
            sonuc[bot.id] = random.choice(list(YENER))
        return sonuc


# --- paraşüt ---


class Ucus:
    """Önceden çekilen iniş yerine giden süzülüş. Rüzgâr yolda savurur, inişe doğru söner."""

    def __init__(self, zar=random):
        self.sapma = zar.uniform(-1, 1) * 480
        self.sure = zar.uniform(9, 13)
        self._bas = zar.uniform(120, 1160)
        self._dalga = [(zar.uniform(40, 130) / n, zar.uniform(0.08, 0.16) * n, zar.uniform(0, 6.3)) for n in (1, 2)]

    @property
    def uzaklik(self):
        return abs(self.sapma) / 10

    def __call__(self, gecen):
        y = min(1.0, max(0.0, gecen / self.sure))
        yumusak = y * y * (3 - 2 * y)
        son = cizim.EN / 2 + self.sapma
        ruzgar = sum(g * math.sin(6.3 * f * gecen + faz) for g, f, faz in self._dalga) * (1 - y)
        x = self._bas + (son - self._bas) * yumusak + ruzgar
        aci = 14 * math.sin(gecen * 2.1 + self._dalga[0][2]) * (1 - y)
        return min(1220, max(60, x)), y, aci


class Parasut(Oyun):
    ad = "🪂 Paraşüt"
    kural = "Bayrağa en yakın inen kazanır."
    HIZ = 1.0

    async def oyna(self):
        ucuslar = [(o, Ucus()) for o in self.oyuncular.values()]
        await self._mesaj("Atladılar! Ekrana bak 🪂")
        self._ekran(lambda t: cizim.parasut(ucuslar, t * self.HIZ))
        await asyncio.sleep((max(u.sure for _, u in ucuslar) + 1) / self.HIZ)

        sirali = sorted(ucuslar, key=lambda u: u[1].uzaklik)
        birinci, inis = sirali[0]
        metin = f"{birinci.ad} " + ("bayrağı kaptı!" if inis.uzaklik < 4 else "kazandı!")
        self._ekran(lambda t: cizim.parasut(ucuslar, 99, metin))
        sonuc = [(o, f"{u.uzaklik:.1f} m") for o, u in sirali]
        await self._mesaj(
            f"🏆 **{temiz(metin)}**\n" + "\n".join(f"{n}. {temiz(o.ad)}: {m}" for n, (o, m) in enumerate(sonuc, 1))
        )
        await asyncio.to_thread(self._odul_ver, [[o] for o, _ in sirali])
        await asyncio.sleep(4 / self.HIZ)
        self._ekran(lambda t: cizim.siralama("Paraşüt", sonuc, "Bayrağa uzaklık"))
        await asyncio.sleep(self.SON_SN)


# --- replik ---


def replikleri_oku():
    yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "replikler.txt")
    with open(yol, encoding="utf-8-sig") as d:
        satirlar = [s.strip() for s in d]
    satirlar = [s for s in satirlar if s and not s.startswith("#")]
    if not satirlar:
        raise ValueError("replikler.txt boş")
    return satirlar


def _kelimeler(metin):
    return " ".join(re.findall(r"\w+", metin.replace("İ", "i").replace("I", "ı").lower()))


def dogruluk(replik, duyulan):
    """0-100: duyulan söz repliğe ne kadar benziyor. Ses tanıma ufak hata yapar; %92 benzerlik tam sayılır."""
    duyulan = _kelimeler(duyulan)
    if not duyulan:
        return 0
    oran = SequenceMatcher(None, _kelimeler(replik), duyulan, autojunk=False).ratio()
    return round(100 * min(1.0, max(0.0, (oran - 0.3) / 0.62)))


def toplam_puan(dogru, oylar):
    """Yarısı doğru söyleme, yarısı odanın 1-5 yıldızı. Oy veren olmadıysa yalnız doğruluk."""
    if not oylar:
        return dogru
    return round(dogru / 2 + sum(oylar) / len(oylar) * 10)


class Replik(Oyun):
    ad = "🎤 Replik"
    kural = "Herkes aynı repliği sırayla söyler; puanı bot ve oda verir."
    GERI_SAYIM_SN = 3
    OY_SN = 12

    def _lobi_metni(self):
        return super()._lobi_metni() + (
            "\n-# Sırası gelenin mikrofonu birkaç saniye dinlenir, botun bilgisayarında yazıya çevrilir, kaydedilmez."
        )

    async def oyna(self):
        await self._mesaj("Replik hazırlanıyor…")
        await dinle.modeli_yukle()
        metin = random.choice(await asyncio.to_thread(replikleri_oku))
        sira = list(self.oyuncular.values())
        random.shuffle(sira)
        muzik_caliyordu = not self.calar.duraklatildi
        if muzik_caliyordu:
            self.calar.duraklat()  # müzik mikrofona karışmasın
        try:
            sonuc = [(o, *await self._sira(metin, o, f"{n}/{len(sira)}")) for n, o in enumerate(sira, 1)]
        finally:
            if muzik_caliyordu:
                self.calar.devam()

        sonuc.sort(key=lambda s: -s[1])
        gruplar = {}
        for o, puan, *_ in sonuc:
            if puan > 0:
                gruplar.setdefault(puan, []).append(o)
        await asyncio.to_thread(self._odul_ver, list(gruplar.values()))
        birinciler = next(iter(gruplar.values()), [])
        baslik = " ve ".join(o.ad for o in birinciler) + " kazandı!" if birinciler else "Kimse söyleyemedi"
        self._ekran(lambda t: cizim.siralama(baslik, [(o, f"{p} puan") for o, p, *_ in sonuc], metin))
        await self._mesaj(
            f"“{metin}”\n\n🏆 **{temiz(baslik)}**\n"
            + "\n".join(
                f"{n}. {temiz(o.ad)}: **{p}** (doğruluk {d}"
                + (f", yıldız {sum(y) / len(y):.1f}/5)" if y else ", oy yok)")
                for n, (o, p, d, y) in enumerate(sonuc, 1)
            )
        )
        await asyncio.sleep(self.SON_SN)

    async def _sira(self, metin, o, sira):
        """Bir oyuncunun turu: (puan, doğruluk, oylar)."""
        sure = 3.5 + len(metin) * 0.09
        async with self.calar.ses.dinlenen(o.id) as kaydet:
            await self._mesaj(f"“{metin}”\n\n🎤 Sıra **{temiz(o.ad)}** kişisinde ({sira})")
            if kaydet is None:
                self._ekran(lambda t: cizim.replik(metin, o, f"{o.ad} duyulmuyor, geçiyorum", 0, sira=sira))
                await asyncio.sleep(self.GERI_SAYIM_SN)
                return 0, 0, []
            self._ekran(
                lambda t: cizim.replik(
                    metin, o, f"Hazır ol {o.ad}: {max(1, math.ceil(self.GERI_SAYIM_SN - t))}", 1, sira=sira
                )
            )
            await asyncio.sleep(self.GERI_SAYIM_SN)
            seviye = [0.0]
            self._ekran(lambda t: cizim.replik(metin, o, "ŞİMDİ SÖYLE!", 1 - t / sure, seviye[0], sira))
            ses = await kaydet(sure, seviye)
        yazi = asyncio.create_task(asyncio.to_thread(self._cevir, ses))
        try:
            oylar = await self._oylat(metin, o, sira)
            duyulan = await yazi
        finally:
            yazi.cancel()
        dogru = dogruluk(metin, duyulan)
        # Hiç konuşmayan, oyla puan toplamasın.
        return (toplam_puan(dogru, oylar) if duyulan.strip() else 0), dogru, oylar

    @staticmethod
    def _cevir(ses):
        if len(ses) < dinle.HZ // 2 or float(abs(ses).max()) < 0.01:
            return ""
        return dinle.sirayla_cevir(ses)

    async def _oylat(self, metin, o, sira):
        oylar, bitti = {}, asyncio.Event()
        ben = self.kanal.guild.me.id
        secmen = {k for k in self.calar.ses.channel.voice_states if k not in (o.id, ben)}
        if not secmen:
            return []

        def oy(yildiz):
            async def islev(i):
                aktif_calar(i)
                if i.user.id == o.id:
                    raise muzik.MuzikHatasi("Kendine oy veremezsin 🙂")
                if bitti.is_set():
                    raise muzik.MuzikHatasi("Oylama bitti.")
                oylar[i.user.id] = yildiz
                if secmen <= oylar.keys():
                    bitti.set()
                await i.response.send_message(f"Oyun: {'⭐' * yildiz}", ephemeral=True)

            return islev

        self._ekran(
            lambda t: cizim.replik(metin, o, f"{o.ad} nasıldı? ({len(oylar)} oy)", 1 - t / self.OY_SN, sira=sira)
        )
        await self._mesaj(
            f"“{metin}”\n\n**{temiz(o.ad)}** nasıl söyledi? {self.OY_SN} saniye içinde oy ver.",
            *((f"{n} ⭐", GRI, oy(n)) for n in range(1, 6)),
        )
        await self._bekle(bitti, self.OY_SN)
        bitti.set()
        return list(oylar.values())


# --- zar ---


class ZarAt(Oyun):
    ad = "🎲 Zar"
    kural = "Herkes iki zar atar, yüksek atan kazanır."
    ATIS_SN = 12
    DONME_SN = 2
    ACILIS_SN = 3.5
    EN_COK_TUR = 10

    async def oyna(self):
        yasayan = dict(self.oyuncular)
        bot = None
        if len(yasayan) == 1:
            ben = self.kanal.guild.me
            bot = yasayan[ben.id] = Oyuncu(ben.id, ben.display_name)
            await bot.resmi_al(ben)
        sirali, dokum = [], []
        tur = 0
        while len(yasayan) > 1 and tur < self.EN_COK_TUR:
            tur += 1
            await self._attir(tur, list(yasayan.values()), bot)
            zarlar = {k: (random.randint(1, 6), random.randint(1, 6)) for k in yasayan}
            en_yuksek = max(map(sum, zarlar.values()))
            ust = {k for k in zarlar if sum(zarlar[k]) == en_yuksek}
            if len(ust) == 1:
                metin = f"{yasayan[next(iter(ust))].ad} kazandı!"
            else:
                metin = f"{len(ust)} kişi {en_yuksek} attı, tekrar!"
            self._zarlari_goster(tur, list(yasayan.values()), zarlar, ust, metin)
            await asyncio.sleep(self.DONME_SN)
            siralama = sorted(yasayan, key=lambda k: -sum(zarlar[k]))
            dokum.append(
                (f"{tur}. atış\n" if tur > 1 else "")
                + "\n".join(f"{temiz(yasayan[k].ad)}: {zarlar[k][0]} + {zarlar[k][1]} = **{sum(zarlar[k])}**" for k in siralama)
            )
            await self._mesaj("\n\n".join(dokum[-2:]) + f"\n\n🏆 **{temiz(metin)}**")
            await asyncio.sleep(self.ACILIS_SN)
            gruplar = {}
            for k in siralama:
                if k not in ust:
                    gruplar.setdefault(sum(zarlar[k]), []).append(yasayan.pop(k))
            sirali = list(gruplar.values()) + sirali
        await asyncio.to_thread(self._odul_ver, [list(yasayan.values())] + sirali)

    def _zarlari_goster(self, tur, oyuncular, zarlar, ust, metin):
        self._ekran(lambda t: cizim.zar_sonuc(tur, oyuncular, zarlar, ust, metin, t, self.DONME_SN))

    async def _attir(self, tur, oyuncular, bot):
        atan, bitti = set(), asyncio.Event()
        gercek = {o.id for o in oyuncular if o is not bot}

        async def at(i):
            if i.user.id not in gercek:
                raise muzik.MuzikHatasi("Bu atışta yoksun.")
            atan.add(i.user.id)
            if gercek <= atan:
                bitti.set()
            await i.response.defer()

        baslik = "Zar" if tur == 1 else "Berabere, tekrar atın"
        self._ekran(
            lambda t: cizim.tkm_secim(
                tur, oyuncular, atan, 1 - t / self.ATIS_SN, baslik, "Sohbetteki Zar at butonuna bas", "attı"
            )
        )
        await self._mesaj(
            f"{baslik}! {len(oyuncular)} kişi. {self.ATIS_SN} saniye içinde basmayanın zarını ben atarım.",
            ("🎲 Zar at", YESIL, at),
        )
        await self._bekle(bitti, self.ATIS_SN)


# --- başlatma ---

OYUNLAR = {"tkm": TasKagitMakas, "parasut": Parasut, "replik": Replik, "zar": ZarAt}


def ac(calar, kanal, uye, tur):
    if calar.oyun:
        raise muzik.MuzikHatasi(f"Şu an {calar.oyun.ad} oynanıyor, bitsin sonra.")
    oyun = calar.oyun = OYUNLAR[tur](calar, kanal, uye)
    calar.oyun_gorevi = asyncio.create_task(oyun.calistir())
    return oyun


async def baslat(i, tur):
    """Komuttan ya da butondan oyun açar. i henüz yanıtlanmamış olmalı."""
    await i.response.defer(ephemeral=True, thinking=True)
    calar = await i.client.calar_al(i.user, i.channel)
    oyun = ac(calar, i.channel, i.user, tur)
    ek = "" if calar.ses.goruntu else " Şarkı ekranı kapalı, oyun yalnız sohbetten görünecek."
    await i.followup.send(f"{oyun.ad} açıldı, sohbete bak.{ek}", ephemeral=True)


def puan_metni(sunucu_id):
    tablo = puanlar.siralama(sunucu_id)[:15]
    if not tablo:
        return "Henüz puan yok. `/tkm`, `/paraşüt`, `/replik` ya da `/zar` ile oyna."
    return "🏆 **Oyun sıralaması**\n" + "\n".join(
        f"{n}. **{temiz(ad)}**: {puan} puan · {g} galibiyet" for n, (ad, puan, g) in enumerate(tablo, 1)
    )


async def burc_yanitla(i, metin):
    """Yorum herkese, doğum bilgisi yalnız sorana görünür."""
    burc.coz(metin)  # yanlış yazılmışsa, herkese açık yanıt başlamadan yalnız sorana söylensin
    await i.response.defer(thinking=True)
    yorum, hesap = await burc.yorumla(metin)
    await i.followup.send(
        f"🔮 **{temiz(i.user.display_name)}**\n\n{yorum}", allowed_mentions=discord.AllowedMentions.none()
    )
    if hesap:
        await i.followup.send(hesap, ephemeral=True)


class BurcFormu(discord.ui.Modal, title="Burç yorumu"):
    dogum = discord.ui.TextInput(
        label="Doğum tarihi (ya da burcun)", placeholder="15.03.1998", custom_id="dogum", max_length=30
    )
    saat = discord.ui.TextInput(
        label="Doğum saati (yükselen için)", placeholder="14:30", custom_id="saat", required=False, max_length=10
    )
    sehir = discord.ui.TextInput(
        label="Doğduğun şehir (yükselen için)", placeholder="Sivas", custom_id="sehir", required=False, max_length=60
    )

    async def on_submit(self, i):
        await burc_yanitla(i, f"{self.dogum.value} {self.saat.value} {self.sehir.value}")

    async def on_error(self, i, hata):
        await hata_bildir(i, hata)


class OyunMenusu(_Dugmeler):
    def __init__(self):
        def acan(tur):
            async def islev(i):
                await baslat(i, tur)

            return islev

        async def sirala(i):
            await i.response.send_message(
                puan_metni(i.guild_id), ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
            )

        async def burc_ac(i):
            await i.response.send_modal(BurcFormu())

        def fal_ac(tur):
            async def islev(i):
                await i.response.send_message(
                    fal.bak(temiz(i.user.display_name), tur), allowed_mentions=discord.AllowedMentions.none()
                )

            return islev

        super().__init__(*((t.ad, GRI, acan(k)) for k, t in OYUNLAR.items()), ("🏆 Sıralama", MAVI, sirala),
            ("🔮 Burç", GRI, burc_ac), ("☕ Kahve falı", GRI, fal_ac("kahve")), ("🃏 Tarot", GRI, fal_ac("tarot")))
