"""Micup müzik ve oyun botu. Çalıştırmak için baslat.bat'a çift tıkla.

Geliştiren: Abdullah Emin Dikyar
"""

import asyncio
import json
import logging
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request

import discord
import discord.gateway
import discord.http
import yarl
from discord import app_commands
from dotenv import load_dotenv

import dinle
import ekran
import muzik
import fal
import oyunlar
import sohbet
from panel import Kumanda, Panel, aktif_calar, hata_bildir, liste_metni
from ses import Calar, MicupSes

log = logging.getLogger("micup.bot")


def micupa_yonlendir():
    """discord.py'yi Micup'a çevirir. Bağlanmadan önce çalışmazsa token Discord'a gider."""
    # Micup, Python'un varsayılan istemci adını 403 ile reddediyor.
    istek = urllib.request.Request(
        "https://micup.gg/.well-known/fluxer", headers={"User-Agent": "micup-muzik/1.0"}
    )
    while True:
        try:
            with urllib.request.urlopen(istek, timeout=15) as yanit:
                uclar = json.load(yanit)["endpoints"]
            break
        except urllib.error.HTTPError:
            raise
        except OSError:  # bilgisayar yeni açıldıysa internet henüz bağlanmamış olabilir
            print("Micup'a ulaşılamıyor, 5 saniye sonra tekrar deneyeceğim...")
            time.sleep(5)
    discord.http.Route.BASE = uclar["api_public"].rstrip("/") + "/v10"
    discord.gateway.DiscordWebSocket.DEFAULT_GATEWAY = yarl.URL(uclar["gateway"])
    discord.Asset.BASE = uclar["media"]


class Bot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.agac = app_commands.CommandTree(self)
        self.calarlar = {}
        self.kilitler = {}
        self.yazi_okur = False

    async def setup_hook(self):
        # Kapalıyken istersek Micup bağlantıyı 4014 ile keser; o yüzden önce uygulamanın anahtarına bak.
        bayrak = self.application.flags
        self.yazi_okur = bayrak.gateway_message_content or bayrak.gateway_message_content_limited
        self._connection._intents.message_content = self.yazi_okur
        self.add_view(Kumanda())  # önceki açılıştan kalan butonlar da cevap versin
        await self.agac.sync()

    async def on_ready(self):
        print(f"\n✅ {self.user.name} hazır! Bir ses kanalına gir ve /çal yaz.\n")
        if not self.yazi_okur:
            print("ℹ️ Sohbette “lavuk ...” yazılanları göremiyorum. Micup'ta Ayarlar › Uygulamalar › bu uygulama ›")
            print("   Ayrıcalıklı ağ geçidi niyetleri › Mesaj içeriği'ni aç, sonra botu yeniden başlat.\n")

    async def on_message(self, mesaj):
        if mesaj.author.bot or not mesaj.guild:
            return
        # Etiketlenen mesajın içeriği izin kapalıyken de gelir.
        etiket = re.match(rf"\s*<@!?{self.user.id}>", mesaj.content)
        metin = mesaj.content[etiket.end() :] if etiket else mesaj.content
        sonuc = sohbet.komut_ayikla(metin) or (sohbet.komut_ayikla(metin, uyandi=True) if etiket else None)
        if not sonuc:
            return
        try:
            cevap = await sohbet.uygula(self, *sonuc, mesaj.author, mesaj.channel)
        except muzik.MuzikHatasi as hata:
            cevap = str(hata)
        except Exception:
            log.exception("Sohbet komutu hatası")
            cevap = "Bir şey ters gitti, birazdan tekrar dene."
        if cevap:
            try:
                await mesaj.channel.send(cevap, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as hata:
                log.warning("Cevap yazılamadı: %s", hata)

    async def on_voice_state_update(self, uye, once, sonra):
        """Kanalda kimse kalmadıysa bir dakika sonra çık."""
        ses = uye.guild.voice_client
        if ses and self._yalniz(ses):
            await asyncio.sleep(60)
            if uye.guild.voice_client is ses and self._yalniz(ses):
                await ses.disconnect()

    def _yalniz(self, ses):
        return not [k for k in ses.channel.voice_states if k != self.user.id]

    async def calar_al(self, uye, metin_kanali):
        """Üyenin ses kanalındaki çaları döndürür, gerekirse kanala girer."""
        if not uye.voice or not uye.voice.channel:
            raise muzik.MuzikHatasi("Önce bir ses kanalına gir.")
        sunucu = uye.guild
        async with self.kilitler.setdefault(sunucu.id, asyncio.Lock()):
            if calar := self.calarlar.get(sunucu.id):
                if calar.ses.channel.id != uye.voice.channel.id:
                    raise muzik.MuzikHatasi(f"Şu an **{calar.ses.channel.name}** kanalındayım, oraya gel.")
                return calar
            try:
                ses = await uye.voice.channel.connect(cls=MicupSes, timeout=15)
            except Exception as hata:
                log.warning("Ses kanalına girilemedi: %r", hata)
                if sunucu.voice_client:
                    await sunucu.voice_client.disconnect(force=True)
                raise muzik.MuzikHatasi(
                    "Ses kanalına giremedim. Bağlan ve Konuş iznim var mı, kanal dolu mu, bir bak."
                ) from hata

            async def duyur(metin):
                try:
                    await metin_kanali.send(metin, allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException as hata:
                    log.warning("Mesaj atılamadı: %s", hata)

            if not ses.ekran_izni:
                await duyur("🖥️ Şarkı ekranını gösteremiyorum: bana bu kanalda **Yayın (ekran/kamera)** izni ver, sonra `/çık` ve `/çal`.")

            calar = self.calarlar[sunucu.id] = Calar(ses, duyur)
            panel = calar.panel = Panel(calar, metin_kanali)

            def kapaninca():
                self.calarlar.pop(sunucu.id, None)
                calar.kapat()
                self.loop.create_task(panel.kapat())

            ses.kapaninca = kapaninca
            return calar

    async def istek(self, calar, sorgu, isteyen):
        """Şarkıyı bulup kuyruğa atar, gösterilecek metni döndürür."""
        sarki = await asyncio.to_thread(muzik.bul, sorgu)
        if sarki.sure > muzik.EN_UZUN_SN:
            raise muzik.MuzikHatasi("2 saatten uzun şeyleri çalamıyorum.")
        sarki.isteyen = isteyen
        sira = calar.ekle(sarki)
        return f"▶️ **{sarki}** geliyor." if sira == 0 else f"➕ **{sarki}** kuyrukta {sira}. sırada."


bot = Bot()


@bot.agac.error
async def hata_yakala(i, hata):
    await hata_bildir(i, getattr(hata, "original", hata))


@bot.agac.command(name="çal", description="Şarkı adı ya da YouTube / YouTube Music / Apple Music linki")
@app_commands.describe(şarkı="Şarkı adı veya link")
@app_commands.guild_only()
async def cal(i: discord.Interaction, şarkı: str):
    await i.response.defer()
    calar = await bot.calar_al(i.user, i.channel)
    await i.followup.send(
        await bot.istek(calar, şarkı, i.user.display_name), allowed_mentions=discord.AllowedMentions.none()
    )


@bot.agac.command(name="geç", description="Sıradaki şarkıya geçer")
@app_commands.guild_only()
async def gec(i: discord.Interaction):
    aktif_calar(i).gec()
    await i.response.send_message("⏭️ Geçtim.")


@bot.agac.command(name="duraklat", description="Müziği duraklatır ya da devam ettirir")
@app_commands.guild_only()
async def duraklat(i: discord.Interaction):
    calar = aktif_calar(i)
    if calar.duraklatildi:
        calar.devam()
        await i.response.send_message("▶️ Devam.")
    else:
        calar.duraklat()
        await i.response.send_message("⏸️ Duraklattım. Tekrar `/duraklat` yazınca devam ederim.")


@bot.agac.command(name="sar", description="Şarkıda istediğin yere gider")
@app_commands.describe(süre="1:30 gibi bir yer, ya da +15 / -15 ile ileri geri")
@app_commands.guild_only()
async def sar(i: discord.Interaction, süre: str):
    calar = aktif_calar(i)
    hedef = muzik.sure_coz(süre, calar.konum)
    calar.sar(hedef)
    await i.response.send_message(f"⏩ {ekran.sure_yaz(hedef)}")


@bot.agac.command(name="ekran", description="Kanaldaki şarkı ve söz ekranını açar/kapatır")
@app_commands.guild_only()
async def ekran_komutu(i: discord.Interaction):
    calar = aktif_calar(i)
    if not calar.ses.ekran_izni:
        raise muzik.MuzikHatasi("Bu kanalda **Yayın (ekran/kamera)** iznim yok. İzni verip `/çık`, sonra `/çal` yaz.")
    await i.response.defer()
    await calar.ses.ekrani_ayarla(not calar.ses.ekran_acik)
    if calar.ses.ekran_acik and not calar.ses.goruntu:
        raise muzik.MuzikHatasi("Ekranı açamadım, birazdan tekrar dene.")
    await i.followup.send(f"🖥️ Şarkı ekranı: **{'açık' if calar.ses.ekran_acik else 'kapalı'}**")


@bot.agac.command(name="ses", description="Ses seviyesi")
@app_commands.describe(seviye="0 ile 100 arası")
@app_commands.guild_only()
async def ses_seviyesi(i: discord.Interaction, seviye: app_commands.Range[int, 0, 100]):
    aktif_calar(i).seviye = seviye / 100
    await i.response.send_message(f"🔊 Ses: %{seviye}")


@bot.agac.command(name="kuyruk", description="Çalan ve sıradaki şarkılar")
@app_commands.guild_only()
async def kuyruk(i: discord.Interaction):
    calar = aktif_calar(i)
    await i.response.send_message(liste_metni(calar), allowed_mentions=discord.AllowedMentions.none())


@bot.agac.command(name="otomatik", description="Kuyruk bitince benzer şarkılardan devam etmeyi açar/kapatır")
@app_commands.guild_only()
async def otomatik(i: discord.Interaction):
    calar = aktif_calar(i)
    calar.otomatik = not calar.otomatik
    calar._yeni.set()
    calar._degisti()
    await i.response.send_message(f"📻 Benzer şarkılardan devam: **{'açık' if calar.otomatik else 'kapalı'}**")


@bot.agac.command(name="dinle", description="Sesli komutları açar/kapatır: “Lavuk, Tarkan Kuzu Kuzu çal”")
@app_commands.guild_only()
async def dinle_komutu(i: discord.Interaction):
    await i.response.defer()
    calar = await bot.calar_al(i.user, i.channel)
    if calar.ses.dinliyor:
        await calar.ses.dinlemeyi_ayarla(None)
        await i.followup.send("🔇 Sesli komutlar kapandı, artık kimseyi dinlemiyorum.")
        return
    await dinle.modeli_yukle()

    async def komut_geldi(komut, sorgu, kimlik):
        try:
            uye_id = kimlik.split("_")[1] if kimlik.startswith("user_") else "0"
            uye = i.guild.get_member(int(uye_id))
            cevap = await sohbet.uygula(bot, komut, sorgu, uye, i.channel, calar)
            if cevap and komut not in sohbet.SESSIZ:
                await calar.duyur("🎤 " + cevap)
        except muzik.MuzikHatasi as hata:
            await calar.duyur(f"🎤 {hata}")
        except Exception:
            log.exception("Sesli komut hatası")

    await calar.ses.dinlemeyi_ayarla(dinle.Dinleyici(komut_geldi))
    await i.followup.send(
        "🎤 **Sesli komutlar açık: bu kanalda konuşulanları dinliyorum.** Konuşmalar yalnız botun çalıştığı "
        "bilgisayarda yazıya çevrilir, kaydedilmez. Kapatmak için tekrar `/dinle`.\n"
        "Örnek: “Lavuk, Tarkan Kuzu Kuzu çal” · “Lavuk, geç” · “Lavuk, dur” · “Lavuk, devam et” · “Lavuk, çık”"
    )


async def _yardim(i: discord.Interaction):
    await i.response.send_message(sohbet.yardim_metni(bot), ephemeral=True)


for _ad in ("yardım", "yardim"):  # Türkçe klavyesi olmayan da bulsun
    bot.agac.add_command(
        app_commands.Command(name=_ad, description="Neler yapabildiğimi listeler", callback=_yardim)
    )


@bot.agac.command(name="tkm", description="Taş kağıt makas turnuvası; tek kişiysen bota karşı")
@app_commands.guild_only()
async def tkm(i: discord.Interaction):
    await oyunlar.baslat(i, "tkm")


@bot.agac.command(name="paraşüt", description="Bayrağa en yakın inen kazanır")
@app_commands.guild_only()
async def parasut(i: discord.Interaction):
    await oyunlar.baslat(i, "parasut")


@bot.agac.command(name="replik", description="Aynı repliği sırayla söyleyin, en iyi söyleyen kazansın")
@app_commands.guild_only()
async def replik(i: discord.Interaction):
    await oyunlar.baslat(i, "replik")


@bot.agac.command(name="zar", description="Herkes iki zar atar, yüksek atan kazanır; tek kişiysen bota karşı")
@app_commands.guild_only()
async def zar(i: discord.Interaction):
    await oyunlar.baslat(i, "zar")


@bot.agac.command(name="yazıtura", description="Yazı mı tura mı?")
async def yazi_tura(i: discord.Interaction):
    await i.response.send_message(fal.yazi_tura())


@bot.agac.command(name="fal", description="Kahve falına ya da tarotuna bakar; eğlencelik")
@app_commands.describe(tur="Hangi fal?")
@app_commands.rename(tur="tür")
@app_commands.choices(tur=[app_commands.Choice(name="Kahve", value="kahve"), app_commands.Choice(name="Tarot", value="tarot")])
async def fal_bak(i: discord.Interaction, tur: str = "kahve"):
    await i.response.send_message(
        fal.bak(oyunlar.temiz(i.user.display_name), tur), allowed_mentions=discord.AllowedMentions.none()
    )


@bot.agac.command(name="burç", description="Burcun, yükselenin ve bugünün yorumu. Doğum bilgin kaydedilmez")
@app_commands.describe(
    dogum="Doğum tarihin (15.03.1998) ya da yalnız burcun (koç)",
    saat="Doğum saatin, yükselen için (14:30)",
    sehir="Doğduğun şehir, yükselen için (Sivas)",
)
@app_commands.rename(dogum="doğum", sehir="şehir")
async def burc_yorumu(i: discord.Interaction, dogum: str, saat: str = "", sehir: str = ""):
    await oyunlar.burc_yanitla(i, f"{dogum} {saat} {sehir}"[:150])


@bot.agac.command(name="sıralama", description="Oyunların puan tablosu")
@app_commands.guild_only()
async def siralama(i: discord.Interaction):
    await i.response.send_message(oyunlar.puan_metni(i.guild_id), allowed_mentions=discord.AllowedMentions.none())


@bot.agac.command(name="çık", description="Müziği kapatıp kanaldan çıkar")
@app_commands.guild_only()
async def cik(i: discord.Interaction):
    calar = aktif_calar(i)
    await i.response.send_message("👋 Görüşürüz.")
    await calar.ses.disconnect()


def tek_calis():
    """Bot zaten açıksa çıkar; iki kopya aynı komutlara birlikte cevap vermeye çalışır."""
    kilit = socket.socket()
    try:
        kilit.bind(("127.0.0.1", 47653))
    except OSError:
        sys.exit("Bot zaten çalışıyor. Bu pencereyi kapatabilirsin.")
    return kilit


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    kilit = tek_calis()  # noqa: F841 - program bitene kadar açık kalmalı
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    token = os.getenv("MICUP_TOKEN", "").strip()
    if not token:
        sys.exit("MICUP_TOKEN boş. .env dosyasını Not Defteri'yle aç, bot tokenını = işaretinden sonra yapıştır.")
    micupa_yonlendir()
    discord.utils.setup_logging(level=logging.INFO)
    try:
        bot.run(token, log_handler=None)
    except discord.LoginFailure:
        sys.exit("Micup tokenı kabul etmedi. Ayarlar › Uygulamalar'dan yenisini oluşturup .env dosyasına yaz.")


if __name__ == "__main__":
    main()
