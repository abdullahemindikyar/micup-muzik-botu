"""Çalıştırmak için: python testler_sohbet.py (Micup'a bağlanmaz, internet istemez)."""

import asyncio
import random
import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace

import bot as bot_modulu
import burc
import fal
import muzik
import sohbet


class AyiklamaTesti(unittest.TestCase):
    def test_yazi(self):
        for metin, beklenen in {
            "Lavuk": ("efendim", ""),
            "lavuk bana yardım komutlarını söyle": ("yardım", ""),
            "lavuk yardım": ("yardım", ""),
            "Lavuk neler yapabiliyorsun?": ("yardım", ""),
            "lavuk şarkıyı geç": ("geç", ""),
            "LAVUK ŞARKIYI GEÇ": ("geç", ""),
            "lavuk hadi şu şarkıyı geçer misin": ("geç", ""),
            "lavuk sonraki şarkı": ("geç", ""),
            "lavuk bir önceki şarkıya dön": ("önceki", ""),
            "lavuk dur": ("duraklat", ""),
            "hey lavuk, devam et": ("devam", ""),
            "lavuk baştan çal": ("sar", "0"),
            "lavuk 10 saniye ileri al": ("sar", "+10"),
            "lavuk geri sar": ("sar", "-10"),
            "lavuk şarkıyı 30 sn geri al": ("sar", "-30"),
            "lavuk sesi kıs": ("ses", "-15"),
            "lavuk sesi aç": ("ses", "+15"),
            "lavuk sesi 50 yap": ("ses", "50"),
            "lavuk ekranı kapat": ("ekran", "kapat"),
            "lavuk ekranı aç": ("ekran", "aç"),
            "lavuk listede ne var": ("liste", ""),
            "lavuk şu an ne çalıyor": ("ne çalıyor", ""),
            "lavuk bu şarkının adı ne": ("ne çalıyor", ""),
            "lavuk taş kağıt makas oynayalım": ("oyun", "tkm"),
            "lavuk paraşüt": ("oyun", "parasut"),
            "lavuk replik oyunu": ("oyun", "replik"),
            "lavuk zar at": ("oyun", "zar"),
            "lavuk zar atalım": ("oyun", "zar"),
            "lavuk yazı tura at": ("yazı tura", ""),
            "lavuk yazı mı tura mı": ("yazı tura", ""),
            "lavuk bana bir fal bak": ("fal", "kahve"),
            "lavuk falıma bak": ("fal", "kahve"),
            "lavuk tarot aç": ("fal", "tarot"),
            "lavuk koç burcu yorumu": ("burç", "koç burcu yorumu"),
            "lavuk burcum ne": ("burç", "burcum ne"),
            "lavuk 15.03.1998 14:30 Sivas yükselenim ne": ("burç", "15 03 1998 14 30 sivas yükselenim ne"),
            "lavuk koç burcu çal": ("çal", "koç burcu"),
            "lavuk yükselen yıldız çal": ("çal", "yükselen yıldız"),
            "lavuk burcu güneş çal": ("çal", "burcu güneş"),
            "lavuk puanlar": ("sıralama", ""),
            "lavuk naber": ("selam", ""),
            "lavuk sağ ol": ("teşekkür", ""),
            "lavuk kanaldan çık": ("çık", ""),
            "lavuk Tarkan Kuzu Kuzu çal": ("çal", "tarkan kuzu kuzu"),
            "lavuk çal Tarkan'dan Dudu": ("çal", "tarkan dudu"),
            "lavuk bana kıvırcık ali açar mısın": ("çal", "kıvırcık ali"),
            "lavuk yardım et bana çal": ("çal", "yardım et"),
            "lavuk bir derdim var çal": ("çal", "bir derdim var"),
            "lavuk devam et gece çal": ("çal", "devam et gece"),
            "lavuk bugün hava güzel": ("?", ""),
        }.items():
            self.assertEqual(sohbet.komut_ayikla(metin), beklenen, metin)

    def test_seslenilmediyse_karismaz(self):
        for metin in ("", "şarkıyı geç", "ya lavuk şarkıyı geç", "müzik geç", "bot çık", "hey", "lavukça konuşma", "!!!"):
            self.assertIsNone(sohbet.komut_ayikla(metin), metin)

    def test_ses(self):
        for metin, beklenen in {
            "Müzik, geç.": ("geç", ""),
            "Hey bot, dur.": ("duraklat", ""),
            "Lavuk, Tarkan Kuzu Kuzu çağır.": ("çal", "tarkan kuzu kuzu"),
            "Lavuğ, devam et.": ("devam", ""),
            "Müzik, çık.": ("çık", ""),
        }.items():
            self.assertEqual(sohbet.komut_ayikla(metin, sesli=True), beklenen, metin)


class BurcTesti(unittest.IsolatedAsyncioTestCase):
    def test_coz(self):
        t = date(1998, 3, 15)
        for metin, beklenen in {
            "15.03.1998": (t, None, None, None),
            "15/3/1998 14:30 Sivas": (t, None, (14, 30), "sivas"),
            "15 Mart 1998 saat 8 İstanbul yükselenim ne": (t, None, (8, 0), "istanbul"),
            "15 mart 1998 14 30 new york doğumluyum": (t, None, (14, 30), "new york"),
            "Yengeç": (None, 3, None, None),
            "KOÇ burcu yorumu": (None, 0, None, None),
        }.items():
            self.assertEqual(burc.coz(metin), beklenen, metin)
        for metin in ("31.02.1998", "15.03.2999", "15.03.1998 25:00", "", "burcum ne", "15.03"):
            with self.assertRaises(muzik.MuzikHatasi):
                burc.coz(metin)

    def test_burc_sinirlari(self):
        for (a, g), ad in {(3, 25): "Koç", (4, 25): "Boğa", (6, 10): "İkizler", (7, 5): "Yengeç", (8, 5): "Aslan",
                           (9, 5): "Başak", (10, 5): "Terazi", (11, 5): "Akrep", (12, 5): "Yay", (1, 5): "Oğlak",
                           (2, 5): "Kova", (3, 5): "Balık"}.items():
            for yil in (1950, 1998, 2020):
                an = datetime(yil, a, g, tzinfo=timezone.utc)
                self.assertEqual(burc.BURCLAR[burc.burc_no(burc.gunes(an))][0], ad)

    async def test_yorum(self):
        eski = burc.sehir_bul, burc._gunun_yorumu
        self.addCleanup(lambda: (setattr(burc, "sehir_bul", eski[0]), setattr(burc, "_gunun_yorumu", eski[1])))
        burc.sehir_bul = lambda ad: ("Sivas, Türkiye", 39.75, 37.02, "Europe/Istanbul")
        burc._gunun_yorumu = lambda no, gun: "Güzel gün."
        yorum, hesap = await burc.yorumla("15.03.1998 14:30 Sivas")
        for parca in ("Güneş burcun Balık", "Yükselenin Aslan", "Ay burcun Terazi", "Güzel gün."):
            self.assertIn(parca, yorum)
        self.assertNotIn("1998", yorum)  # doğum bilgisi herkese açık metinde yok
        self.assertIn("14:30, Sivas", hesap)
        self.assertIn("doğum saatini ve doğduğun şehri", (await burc.yorumla("15.03.1998"))[1])

        def bozuk(no, gun):
            raise OSError("internet yok")

        burc._gunun_yorumu = bozuk
        self.assertIn("alamadım", (await burc.yorumla("koç"))[0])

    def test_tanitim(self):
        def sayfa(x):
            return f'<meta property="og:description" content="Koç Burcu Günlük Yorumu. {x}">'

        self.assertEqual(burc._tanitim(sayfa("Bugün sakin kalmak sana çok iyi gelecek gibi.İş...")),
                         "Bugün sakin kalmak sana çok iyi gelecek gibi.")
        self.assertEqual(burc._tanitim(sayfa("içinde bir heves var, güze...")), "İçinde bir heves var…")
        self.assertEqual(burc._tanitim("<html>"), "")

    def test_fal(self):
        for tohum in range(200):
            for tur in ("kahve", "tarot"):
                metin = fal.bak("Ali", tur, random.Random(tohum))
                self.assertIn("Ali", metin)
                self.assertLess(len(metin), 1500)
        self.assertEqual({fal.yazi_tura(random.Random(n))[-9:] for n in range(40)}.__len__(), 2)


class UygulamaTesti(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.olan = []

        def not_et(ad):
            return lambda *a: self.olan.append((ad, *a))

        async def cik():
            self.olan.append(("çık",))

        self.oda = SimpleNamespace()
        self.calar = SimpleNamespace(
            ses=SimpleNamespace(channel=self.oda, disconnect=cik), simdiki=muzik.Sarki("a", "Dudu", "Tarkan", 100),
            konum=20, seviye=0.5, kuyruk=[], oneriler=[], otomatik=False,
            **{ad: not_et(ad) for ad in ("gec", "onceki", "duraklat", "devam", "sar")},
        )
        self.b = bot_modulu.bot
        self.b.calarlar[7] = self.calar
        self.addCleanup(self.b.calarlar.clear)
        self.b._connection.user = SimpleNamespace(id=99, name="LavukMuzik")
        self.yazilan = []

        async def send(metin, **_):
            self.yazilan.append(metin)

        self.kanal = SimpleNamespace(guild=SimpleNamespace(id=7), send=send)

    async def yaz(self, metin, oda=None, bot=False):
        self.yazilan.clear()
        yazan = SimpleNamespace(bot=bot, display_name="Ali", voice=SimpleNamespace(channel=oda or self.oda))
        await self.b.on_message(
            SimpleNamespace(author=yazan, guild=self.kanal.guild, channel=self.kanal, content=metin)
        )
        await asyncio.sleep(0)
        return self.yazilan[0] if self.yazilan else None

    async def test_sohbet_komutlari(self):
        self.assertIn("Geçtim", await self.yaz("lavuk şarkıyı geç"))
        self.assertIn("%35", await self.yaz("lavuk sesi kıs"))
        self.assertIn("%80", await self.yaz("lavuk sesi 80 yap"))
        self.assertIn("0:30", await self.yaz("lavuk 10 saniye ileri al"))
        self.assertIn("geçtim", await self.yaz("lavuk 90 saniye ileri al"))
        self.assertIn("Tarkan - Dudu", await self.yaz("lavuk ne çalıyor"))
        self.assertIn("Görüşürüz", await self.yaz("<@99> çık"))
        self.assertEqual(self.olan, [("gec",), ("sar", 30), ("gec",), ("çık",)])
        self.assertIn("/çal", await self.yaz("<@99> lavuk yardım"))
        self.assertIn("kahve falı", await self.yaz("lavuk fal bak"))
        self.assertIn("Doğum tarihini", await self.yaz("lavuk burcum ne"))
        self.assertRegex(await self.yaz("lavuk yazı tura"), "Yazı|Tura")
        self.assertIn("anlamadım", await self.yaz("lavuk bugün hava güzel"))

    async def test_yetki_ve_sessizlik(self):
        self.assertIn("aynı ses kanalında", await self.yaz("lavuk geç", oda=object()))
        self.assertIsNone(await self.yaz("selam millet"))
        self.assertIsNone(await self.yaz("lavuk geç", bot=True))
        self.assertEqual(self.olan, [])

    def test_yardim(self):
        for self.b.yazi_okur in (True, False):
            metin = sohbet.yardim_metni(self.b)
            self.assertLess(len(metin), 2000)
            for komut in self.b.agac.get_commands():
                if komut.name not in ("yardım", "yardim"):
                    self.assertIn(f"/{komut.name}", metin)


if __name__ == "__main__":
    unittest.main()
