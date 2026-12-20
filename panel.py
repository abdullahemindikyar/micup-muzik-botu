"""Sohbetteki butonlu müzik kumandası."""

import asyncio
import logging

import discord

import ekran
import muzik

log = logging.getLogger("micup.panel")


def aktif_calar(i):
    """Komutu veren kişinin ses kanalındaki çalar; yetki denetimi de budur."""
    calar = i.client.calarlar.get(i.guild_id)
    if not calar:
        raise muzik.MuzikHatasi("Şu an çalmıyorum. `/çal` ile başlat.")
    if not i.user.voice or i.user.voice.channel != calar.ses.channel:
        raise muzik.MuzikHatasi("Bunu yapmak için benimle aynı ses kanalında olmalısın.")
    return calar


async def hata_bildir(i, hata):
    if isinstance(hata, muzik.MuzikHatasi):
        metin = str(hata)
    else:
        log.error("Komut hatası", exc_info=hata)
        metin = "Bir şey ters gitti, birazdan tekrar dene."
    if i.response.is_done():
        await i.followup.send(metin, ephemeral=True)
    else:
        await i.response.send_message(metin, ephemeral=True)


def liste_metni(calar):
    satirlar = [f"🎶 Çalan: **{calar.simdiki or 'yok'}**"]
    satirlar += [f"{n}. {s}" for n, s in enumerate(list(calar.kuyruk)[:10], 1)]
    if len(calar.kuyruk) > 10:
        satirlar.append(f"… ve {len(calar.kuyruk) - 10} şarkı daha")
    if calar.otomatik and calar.oneriler:
        satirlar += ["", "Sonra benzerlerden:"] + [f"• {s}" for s in list(calar.oneriler)[:5]]
    return "\n".join(satirlar)


class SarkiFormu(discord.ui.Modal, title="Listeye şarkı ekle"):
    sarki = discord.ui.TextInput(
        label="Şarkı adı ya da link", placeholder="Tarkan Kuzu Kuzu", custom_id="sarki", max_length=300
    )

    async def on_submit(self, i):
        await i.response.defer(ephemeral=True, thinking=True)
        calar = await i.client.calar_al(i.user, i.channel)
        metin = await i.client.istek(calar, self.sarki.value, i.user.display_name)
        await i.followup.send(metin, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def on_error(self, i, hata):
        await hata_bildir(i, hata)


class Kumanda(discord.ui.View):
    """custom_id'ler sabit: bot yeniden başlasa da eski mesajdaki butonlar cevap verir."""

    def __init__(self, duraklatildi=False):
        super().__init__(timeout=None)
        self.duraklat.label = "▶️ Devam et" if duraklatildi else "⏸️ Duraklat"
        self.duraklat.style = discord.ButtonStyle.success if duraklatildi else discord.ButtonStyle.primary

    async def on_error(self, i, hata, oge):
        await hata_bildir(i, hata)

    async def _bitir(self, i, calar, ne_yapti):
        panel = calar.panel
        if panel:
            panel.son_islem = f"{i.user.display_name} {ne_yapti}"
        if panel and panel.mesaj and i.message and i.message.id == panel.mesaj.id:
            await i.response.edit_message(**panel.ciz())
        else:
            await i.response.defer()

    async def _kaydir(self, i, fark):
        calar = aktif_calar(i)
        if not calar.simdiki:
            raise muzik.MuzikHatasi("Şu an çalan şarkı yok.")
        hedef = max(0, calar.konum + fark)
        if calar.simdiki.sure and hedef >= calar.simdiki.sure:
            calar.gec()
            await self._bitir(i, calar, "şarkının sonuna geldi, geçiliyor")
            return
        calar.sar(hedef)
        yon = "ileri" if fark > 0 else "geri"
        await self._bitir(i, calar, f"{abs(fark)} saniye {yon} aldı ({ekran.sure_yaz(hedef)})")

    @discord.ui.button(label="⏮️ Önceki", custom_id="muzik:onceki", row=0)
    async def onceki(self, i, _):
        calar = aktif_calar(i)
        calar.onceki()
        await self._bitir(i, calar, "önceki şarkıya döndü")

    @discord.ui.button(label="⏸️ Duraklat", custom_id="muzik:duraklat", row=0)
    async def duraklat(self, i, _):
        calar = aktif_calar(i)
        if calar.duraklatildi:
            calar.devam()
            await self._bitir(i, calar, "devam ettirdi")
        else:
            calar.duraklat()
            await self._bitir(i, calar, "duraklattı")

    @discord.ui.button(label="⏭️ Geç", custom_id="muzik:gec", row=0)
    async def gec(self, i, _):
        calar = aktif_calar(i)
        calar.gec()
        await self._bitir(i, calar, "şarkıyı geçti")

    @discord.ui.button(label="⏪ 10 sn", custom_id="muzik:-10", row=1)
    async def geri10(self, i, _):
        await self._kaydir(i, -10)

    @discord.ui.button(label="◀️ 5 sn", custom_id="muzik:-5", row=1)
    async def geri5(self, i, _):
        await self._kaydir(i, -5)

    @discord.ui.button(label="5 sn ▶️", custom_id="muzik:+5", row=1)
    async def ileri5(self, i, _):
        await self._kaydir(i, 5)

    @discord.ui.button(label="10 sn ⏩", custom_id="muzik:+10", row=1)
    async def ileri10(self, i, _):
        await self._kaydir(i, 10)

    @discord.ui.button(label="➕ Şarkı ekle", custom_id="muzik:ekle", row=2, style=discord.ButtonStyle.success)
    async def ekle(self, i, _):
        await i.response.send_modal(SarkiFormu())

    @discord.ui.button(label="🎮 Oyunlar", custom_id="muzik:oyunlar", row=2, style=discord.ButtonStyle.primary)
    async def oyunlar(self, i, _):
        from oyunlar import OyunMenusu  # döngüsel içe aktarma olmasın

        await i.response.send_message("Hangi oyunu oynayalım?", view=OyunMenusu(), ephemeral=True)

    @discord.ui.button(label="📜 Liste", custom_id="muzik:liste", row=2)
    async def liste(self, i, _):
        await i.response.send_message(
            liste_metni(aktif_calar(i)), ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )


class Panel:
    """Çalan şarkının tek mesajı. Sohbet araya girince yeni şarkıda en alta taşınır."""

    def __init__(self, calar, kanal):
        self.calar = calar
        self.kanal = kanal.guild.get_channel(kanal.id) or kanal
        self.mesaj = None
        self.son_islem = ""
        self._cizilen = None
        self._sarki = None
        self._kilit = asyncio.Lock()
        self._bekleyen = None

    def ciz(self):
        """Mesajın içeriği. Son çizileni de not eder ki değişmeyeni yeniden göndermeyelim."""
        self._cizilen = self._durum()
        sarki, duraklatildi, sonraki, adet, son_islem = self._cizilen
        temiz = discord.utils.escape_markdown
        if sarki is None:
            baslik, satirlar = "Şu an bir şey çalmıyor", []
        else:
            baslik = sarki.ad
            satirlar = [f"**{temiz(sarki.sanatci)}**"] if sarki.sanatci else []
            kim = f"isteyen: {temiz(sarki.isteyen)}" if sarki.isteyen else "benzer şarkı"
            satirlar.append(f"⏱️ {ekran.sure_yaz(sarki.sure)} · {kim}" if sarki.sure else kim)
        if sonraki:
            satirlar.append(f"⏭️ Sıradaki: {temiz(sonraki)}" + (f" (listede {adet} şarkı)" if adet > 1 else ""))
        if son_islem:
            satirlar.append(f"-# {temiz(son_islem)}")
        durum = "⏸️ Duraklatıldı" if duraklatildi else "🎶 Şu an çalıyor"
        gorunum = Kumanda(duraklatildi)
        sonuc = {"view": gorunum, "allowed_mentions": discord.AllowedMentions.none()}
        ben = self.kanal.guild.me
        if ben and not self.kanal.permissions_for(ben).embed_links:
            return {**sonuc, "content": "\n".join([f"{durum}: **{temiz(baslik)}**", *satirlar]), "embed": None}
        gomu = discord.Embed(title=baslik[:250], description="\n".join(satirlar), color=0xFF4FB8)
        gomu.set_author(name=durum)
        if sarki and sarki.kapak:
            gomu.set_thumbnail(url=sarki.kapak)
        return {**sonuc, "content": None, "embed": gomu}

    def _durum(self):
        c = self.calar
        return c.simdiki, c.duraklatildi, str(c.sonraki or ""), len(c.kuyruk), self.son_islem

    async def yeni_sarki(self):
        """Yeni şarkıyı gösterir; mesaj gönderilemezse False döner."""
        async with self._kilit:
            self.son_islem = ""
            eski, eski_sarki, self._sarki = self.mesaj, self._sarki, self.calar.simdiki
            try:
                if eski and getattr(self.kanal, "last_message_id", None) == eski.id:
                    try:
                        await eski.edit(**self.ciz())
                        return True
                    except discord.NotFound:
                        eski = None
                icerik = {k: v for k, v in self.ciz().items() if v is not None}
                self.mesaj = await self.kanal.send(**icerik)
            except discord.HTTPException as hata:
                log.warning("Kumanda gönderilemedi: %s", hata)
                self.mesaj = None
                return False
            finally:
                if eski and eski is not self.mesaj:
                    await self._sadelestir(eski, eski_sarki)
            return True

    async def _sadelestir(self, mesaj, sarki):
        """Eski kumandayı butonsuz tek satıra indirir; çalınanlar sohbette kayıt olarak kalır."""
        try:
            await mesaj.edit(
                content=f"🎶 **{sarki}**", embed=None, view=None, allowed_mentions=discord.AllowedMentions.none()
            )
        except discord.HTTPException as hata:
            log.info("Eski kumanda düzenlenemedi: %s", hata)

    def yenile_yakinda(self):
        """Art arda gelen değişiklikleri tek düzenlemede toplar."""
        if self._bekleyen is None or self._bekleyen.done():
            self._bekleyen = asyncio.create_task(self._yenile())

    async def _yenile(self):
        await asyncio.sleep(1)
        async with self._kilit:
            if not self.mesaj or self._durum() == self._cizilen:
                return
            try:
                await self.mesaj.edit(**self.ciz())
            except discord.HTTPException as hata:
                log.info("Kumanda yenilenemedi: %s", hata)

    async def kapat(self):
        if self._bekleyen:
            self._bekleyen.cancel()
        async with self._kilit:
            mesaj, self.mesaj = self.mesaj, None
            if mesaj:
                await self._sadelestir(mesaj, self._sarki)
