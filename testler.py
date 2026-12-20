"""Çalıştırmak için: python testler.py (Micup'a bağlanmaz, internet istemez)."""

import asyncio
import base64
import io
import json
import unittest
import wave
from types import SimpleNamespace

import numpy as np
from livekit import rtc

import discord

import ekran
import muzik
import panel
import ses
import sozler

LRC = "[ar:Biri]\n[00:01.50]bir\n[00:03.00][00:07.00]nakarat\n[00:05.00]\n[00:06.5]<00:06.50>iki <00:06.90>üç\nzamansız"


KELIMELI = """
lines:
- {text: "Bak, sen", start_ms: 1000, end_ms: 2000, words: [{text: "Bak, ", start_ms: 1000}, {text: sen, start_ms: 1500}]}
- {text: gel, start_ms: 9000, end_ms: 9500}
"""


class SozTesti(unittest.TestCase):
    def test_ayristir(self):
        self.assertEqual(
            [s[:2] for s in sozler.ayristir(LRC)], [(1.5, "bir"), (3.0, "nakarat"), (5.0, ""), (6.5, "iki üç"), (7.0, "nakarat")]
        )
        self.assertEqual(sozler.ayristir("[offset:+500]\n[00:02.00]a")[0][:2], (1.5, "a"))
        for bos in ("", None, "düz yazı", "[00:01.00]\n[00:02.00]"):
            self.assertEqual(sozler.ayristir(bos), [])

    def test_kelime_zamani(self):
        s = sozler.kelimeli_ayristir(KELIMELI)
        self.assertEqual([x.metin for x in s], ["Bak, sen", "", "gel"])
        for konum, beklenen in ((0.9, (-1, 0)), (1.25, (0, 0.5)), (1.5, (1, 0)), (1.75, (1, 0.5)), (4, (1, 1))):
            self.assertEqual(sozler.dolgu(s[0], konum), beklenen, konum)
        self.assertEqual(sozler.kelimeli_ayristir(""), [])

        tahmin = sozler.ayristir("[00:10.00]bir iki\n[00:12.00]son")[0]
        self.assertEqual("".join(k[2] for k in tahmin.kelimeler), "bir iki")
        self.assertEqual((tahmin.kelimeler[0][0], tahmin.kelimeler[0][1]), (10, tahmin.kelimeler[1][0]))
        self.assertLessEqual(tahmin.kelimeler[-1][1], 12)

    def test_satir_no(self):
        s = sozler.ayristir(LRC)
        for konum, no in ((0, -1), (1.49, -1), (1.5, 0), (2.99, 0), (3, 1), (6.4, 2), (999, 4)):
            self.assertEqual(sozler.satir_no(s, konum), no, konum)

    def test_secim(self):
        def k(ad, sanatci, sure, soz="[00:01.00]a"):
            return {"trackName": ad, "artistName": sanatci, "duration": sure, "syncedLyrics": soz}

        dogru = k("Kuzu Kuzu", "TARKAN", 233)
        kayitlar = [k("Kuzu Kuzu", "Tarkan", 234, None), k("Kuzu Kuzu", "Tarkan", 242), k("Dudu", "Tarkan", 234),
                    k("Kuzu Kuzu", "Başkası", 234), dogru]
        self.assertIs(sozler.sec(kayitlar, "Tarkan", "Kuzu Kuzu", 234), dogru)
        kelimeli = {**dogru, "duration": 232, "hasWordSync": True}
        self.assertIs(sozler.sec([*kayitlar, kelimeli], "Tarkan", "Kuzu Kuzu", 234), kelimeli)
        self.assertIsNone(sozler.sec(kayitlar[:4], "Tarkan", "Kuzu Kuzu", 234))

    def test_adaylar(self):
        self.assertEqual(sozler.adaylar("Kuzu Kuzu Orijinal Versiyon", "Tarkan"), [("Tarkan", "Kuzu Kuzu")])
        self.assertEqual(sozler.adaylar("Tarkan - Dudu (Official Video)", "netd müzik")[0], ("Tarkan", "Dudu"))
        self.assertEqual(sozler.adaylar("Video", "X"), [("X", "Video")])


class EkranTesti(unittest.TestCase):
    def test_kareler(self):
        for ad in ("Kısa", "Çok " * 60, "夜に駆ける", "사랑", ""):
            for satirlar in ([], sozler.ayristir(LRC)):
                for sure in (0, 200):
                    s = ekran.Sahne(ad, ad, sure, b"bozuk resim", satirlar)
                    for konum in (0, 3.1, 500):
                        self.assertEqual(s.kare(konum, True, ad).size, (1280, 720))
        self.assertEqual(len(ekran.bos_kare().tobytes()), 1280 * 720 * 3)

    def test_anahtar_yalniz_degisince_degisir(self):
        s = ekran.Sahne("a", "b", 100, None, sozler.ayristir(LRC))
        self.assertNotEqual(s.anahtar(1.6), s.anahtar(1.7))
        self.assertEqual(s.anahtar(2.6), s.anahtar(2.8))
        self.assertNotEqual(s.anahtar(2.8), s.anahtar(2.9))
        self.assertNotEqual(s.anahtar(2.2), s.anahtar(2.2, True))


class YardimciTesti(unittest.TestCase):
    def test_sure_coz(self):
        for metin, beklenen in (("1:30", 90), ("90", 90), ("+15", 55), ("-15", 25), ("-1:00", 0), ("1:00:05", 3605)):
            self.assertEqual(muzik.sure_coz(metin, 40), beklenen)
        with self.assertRaises(muzik.MuzikHatasi):
            muzik.sure_coz("yarısı")

    def test_kamera_izni(self):
        def jeton(**izin):
            return "x." + base64.urlsafe_b64encode(json.dumps({"video": izin}).encode()).decode().rstrip("=") + ".y"

        self.assertTrue(ses.kamera_izni(jeton(canPublish=True, canPublishSources=["microphone", "camera"])))
        self.assertTrue(ses.kamera_izni(jeton(canPublish=True)))
        self.assertFalse(ses.kamera_izni(jeton(canPublish=True, canPublishSources=["microphone"])))
        self.assertFalse(ses.kamera_izni("bozuk"))


class _Veri(io.BytesIO):
    def kapat(self):
        pass


def _wav(sn):
    """Her saniyesi kendi numarasını taşıyan ses: n. saniyedeki örneklerin değeri n*100."""
    veri = _Veri()
    with wave.open(veri, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes(np.repeat(np.arange(sn, dtype=np.int16) * 100, 96000).tobytes())
    return veri


class _Kaynak:
    """Gerçek LiveKit ses kuyruğu; verilen örnekleri de not eder."""

    def __init__(self):
        self._asil = rtc.AudioSource(48000, 2, queue_size_ms=400)
        self.son = 0

    async def capture_frame(self, kare):
        self.son = kare.data[0]
        await self._asil.capture_frame(kare)

    def __getattr__(self, ad):
        return getattr(self._asil, ad)


class _Ses:
    def __init__(self):
        self.kaynak, self.goruntu, self.kareler = _Kaynak(), True, []

    def goruntu_gonder(self, rgb):
        self.kareler.append(rgb)


class CalarTesti(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.eski = muzik.indirmeye_basla, muzik.ekran_bilgisi
        muzik.indirmeye_basla = lambda s: _wav(s.sure)
        muzik.ekran_bilgisi = lambda s: (None, sozler.ayristir(LRC))

        async def duyur(metin):
            self.mesajlar.append(metin)

        self.mesajlar, self.ses = [], _Ses()
        self.calar = ses.Calar(self.ses, duyur)
        self.calar.otomatik, self.calar.seviye = False, 1

    async def asyncTearDown(self):
        self.calar.kapat()
        muzik.indirmeye_basla, muzik.ekran_bilgisi = self.eski

    async def bekle(self, kosul):
        async with asyncio.timeout(5):
            while not kosul():
                await asyncio.sleep(0.01)

    async def test_konum_kaymaz(self):
        c, dongu = self.calar, asyncio.get_running_loop()
        c.ekle(muzik.Sarki("a", "A", "S", 30))
        c.ekle(muzik.Sarki("b", "B", "S", 3))
        await self.bekle(lambda: c.konum > 0.1)

        bas, k = dongu.time(), c.konum
        await asyncio.sleep(1.5)
        self.assertAlmostEqual(c.konum - k, dongu.time() - bas, delta=0.12)

        c.duraklat()
        await asyncio.sleep(0.1)
        k = c.konum
        await asyncio.sleep(0.7)
        self.assertEqual(c.konum, k)
        c.sar(20)  # duraklatılmışken sarınca ekran hemen oraya gitsin
        self.assertEqual(c.konum, 20)
        c.devam()
        await self.bekle(lambda: c.konum > 20.2)
        self.assertEqual(self.ses.kaynak.son, 2000)  # gerçekten 20. saniyenin sesi
        self.assertLess(c.konum, 20.6)

        c.sar(4.5)
        await self.bekle(lambda: 4.6 < c.konum < 5)
        self.assertEqual(self.ses.kaynak.son // 100, int(c._ornek / 48000 - 0.001))
        with self.assertRaises(muzik.MuzikHatasi):
            c.sar(30)

        c.gec()
        await self.bekle(lambda: c.simdiki and c.simdiki.id == "b")
        self.assertLess(c.konum, 0.3)
        await self.bekle(lambda: c.simdiki is None)
        self.assertFalse([m for m in self.mesajlar if "⚠️" in m])
        await asyncio.sleep(0.3)
        self.assertEqual(self.ses.kareler[-1], ekran.bos_kare().tobytes())
        self.assertGreater(len(set(self.ses.kareler)), 10)


    async def test_onceki(self):
        c = self.calar
        with self.assertRaises(muzik.MuzikHatasi):
            c.onceki()
        for kimlik in "abc":
            c.ekle(muzik.Sarki(kimlik, kimlik, "S", 30))
        for beklenen in "ab":
            await self.bekle(lambda: c.simdiki and c.simdiki.id == beklenen and c.konum > 0)
            c.gec()
        await self.bekle(lambda: c.simdiki and c.simdiki.id == "c" and c.konum > 0)
        c.onceki()
        with self.assertRaises(muzik.MuzikHatasi):  # çift tıklama iki şarkı geri atmasın
            c.onceki()
        await self.bekle(lambda: c.simdiki and c.simdiki.id == "b" and c.konum > 0)
        c.onceki()
        await self.bekle(lambda: c.simdiki and c.simdiki.id == "a" and c.konum > 0)
        self.assertEqual([s.id for s in c.kuyruk], ["b", "c"])
        with self.assertRaises(muzik.MuzikHatasi):
            c.onceki()

    async def test_kumanda(self):
        c, kanal = self.calar, _Kanal()
        c.ses.channel = "oda"
        c.panel = p = panel.Panel(c, kanal)
        c.ekle(muzik.Sarki("a", "A_ad", "S", 30, "ben", "https://x/y.jpg"))
        c.ekle(muzik.Sarki("b", "B", "S", 30))
        await self.bekle(lambda: p.mesaj and c.konum > 0.1)
        ilk = p.mesaj
        self.assertEqual(ilk.son["embed"].title, "A_ad")
        satirlar = ilk.son["view"].to_components()
        self.assertEqual([len(s["components"]) for s in satirlar], [3, 4, 3])

        async def bas(kimlik, oda="oda"):
            yanit = _Yanit(ilk)
            i = SimpleNamespace(
                client=SimpleNamespace(calarlar={1: c}), guild_id=1, message=p.mesaj, response=yanit,
                user=SimpleNamespace(display_name="Ali", voice=SimpleNamespace(channel=oda)),
            )
            gorunum = panel.Kumanda()
            dugme = next(d for d in gorunum.children if d.custom_id == "muzik:" + kimlik)
            try:
                await dugme.callback(i)
            except muzik.MuzikHatasi as hata:
                await gorunum.on_error(i, hata, dugme)
            return yanit

        for kimlik, hedef in (("+10", 10), ("+5", 15), ("-5", 10), ("-10", 0)):
            await bas(kimlik)
            self.assertAlmostEqual(c.konum, hedef, delta=0.8)
        await bas("duraklat")
        self.assertTrue(c.duraklatildi)
        self.assertIn("Devam", ilk.son["view"].duraklat.label)
        self.assertIn("Ali duraklattı", ilk.son["embed"].description)
        await bas("duraklat")
        self.assertFalse(c.duraklatildi)
        self.assertIn("aynı ses kanalında", (await bas("gec", "başka oda")).metin)
        self.assertEqual(c.simdiki.id, "a")
        self.assertIsInstance((await bas("ekle")).form, panel.SarkiFormu)
        self.assertIn("1. S - B", (await bas("liste")).metin)

        kanal.last_message_id = 999  # araya sohbet girdi
        await bas("gec")
        await self.bekle(lambda: p.mesaj is not ilk and ilk.son["view"] is None)
        self.assertEqual((p.mesaj.son["embed"].title, ilk.son["content"]), ("B", "🎶 **S - A_ad**"))
        ikinci = p.mesaj
        await bas("onceki")
        await self.bekle(lambda: ikinci.son["embed"].title == "A_ad")
        self.assertIs(p.mesaj, ikinci)  # en alttaysa yeni mesaj atmaz
        await p.kapat()
        self.assertIsNone(ikinci.son["view"])
        self.assertFalse(self.mesajlar)


class _Mesaj:
    def __init__(self, kimlik, son):
        self.id, self.son = kimlik, son

    async def edit(self, **icerik):
        self.son = icerik


class _Kanal:
    id = 5
    last_message_id = None

    def __init__(self):
        self.guild = SimpleNamespace(me=object(), get_channel=lambda _: self)

    def permissions_for(self, _):
        return discord.Permissions(embed_links=True)

    async def send(self, **icerik):
        self.last_message_id = (self.last_message_id or 0) + 1
        return _Mesaj(self.last_message_id, icerik)


class _Yanit:
    def __init__(self, mesaj):
        self.mesaj, self.metin, self.form = mesaj, None, None

    def is_done(self):
        return False

    async def edit_message(self, **icerik):
        self.mesaj.son = icerik

    async def defer(self):
        pass

    async def send_message(self, metin, **_):
        self.metin = metin

    async def send_modal(self, form):
        self.form = form


class YayinTesti(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.op4, self.yayinlar, self.kapatilan = [], [], []
        test = self

        class Kisi:
            async def publish_track(self, iz, secenek):
                if test.hata:
                    raise RuntimeError("izin yok")
                test.yayinlar.append(secenek)
                return SimpleNamespace(sid="TR_1")

            async def unpublish_track(self, sid):
                test.kapatilan.append(sid)

        async def gonder(veri):
            self.op4.append(veri["d"])

        self.hata = False
        ws = SimpleNamespace(send_as_json=gonder)
        istemci = SimpleNamespace(_connection=SimpleNamespace(_get_websocket=lambda _: ws))
        self.s = ses.MicupSes(istemci, SimpleNamespace(id=2, guild=SimpleNamespace(id=1)))
        self.s.oda, self.s.baglanti_id = SimpleNamespace(local_participant=Kisi()), "c"

    async def test_ac_kapat(self):
        self.s.ekran_izni = True
        await self.s.ekrani_ayarla(True)
        await self.s.ekrani_ayarla(True)
        self.assertEqual([y.source for y in self.yayinlar], [rtc.TrackSource.SOURCE_CAMERA])
        self.assertEqual([d["self_video"] for d in self.op4], [True])
        self.s.goruntu_gonder(ekran.bos_kare().tobytes())
        await self.s.ekrani_ayarla(False)
        self.assertEqual(self.kapatilan, ["TR_1"])
        self.assertEqual([d["self_video"] for d in self.op4], [True, False])

    async def test_izin_yoksa_ya_da_hata_olursa_muzik_surer(self):
        await self.s.ekrani_ayarla(True)
        self.s.ekran_izni = self.hata = True
        with self.assertLogs("micup.ses", "WARNING"):
            await self.s.ekrani_ayarla(True)
        self.assertEqual((self.s.goruntu, self.op4, self.yayinlar), (None, [], []))


if __name__ == "__main__":
    unittest.main()
