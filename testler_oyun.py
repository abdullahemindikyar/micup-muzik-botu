"""Çalıştırmak için: python testler_oyun.py (Micup'a bağlanmaz, internet istemez)."""

import asyncio
import os
import random
import re
import tempfile
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace

import numpy as np
from livekit import rtc

import burc
import dinle
import muzik
import oyun_ekrani
import oyunlar
import puanlar
import ses


class KuralTesti(unittest.TestCase):
    def test_tkm_iki_kisi(self):
        for a, b, elenen in (("taş", "makas", "b"), ("taş", "kağıt", "a"), ("makas", "kağıt", "b"), ("taş", "taş", "")):
            self.assertEqual(oyunlar.tkm_elenenler({"a": a, "b": b}), set(elenen), (a, b))

    def test_tkm_kalabalik(self):
        e = oyunlar.tkm_elenenler
        self.assertEqual(e({1: "taş", 2: "kağıt", 3: "makas"}), set())
        self.assertEqual(e({1: "taş", 2: "taş", 3: "makas", 4: None}), {3, 4})
        self.assertEqual(e({1: None, 2: None}), set())
        self.assertEqual(e({1: "taş", 2: "taş", 3: "kağıt", 4: "makas"}), {4})
        # Kaç kişi olursa olsun herkes birden elenmez.
        for _ in range(500):
            secim = {n: random.choice(list(oyunlar.YENER)) for n in range(random.randint(2, 20))}
            self.assertLess(len(e(secim)), len(secim))

    def test_replik_puani(self):
        for replik in oyunlar.replikleri_oku():
            self.assertEqual(oyunlar.dogruluk(replik, re.sub("[,.!?]", "", replik)), 100)
        self.assertEqual(oyunlar.dogruluk("Anne, ben geldim.", ""), 0)
        tam = "Paran senin olsun, ben gururumu satmam!"
        yarim, alakasiz = oyunlar.dogruluk(tam, "paran senin olsun"), oyunlar.dogruluk(tam, "hava çok güzel bugün")
        self.assertTrue(100 > yarim > alakasiz, (yarim, alakasiz))
        self.assertEqual(oyunlar.toplam_puan(100, [5, 5]), 100)
        self.assertEqual(oyunlar.toplam_puan(80, [1]), 50)
        self.assertEqual(oyunlar.toplam_puan(80, []), 80)

    def test_ucus(self):
        for tohum in range(200):
            u = oyunlar.Ucus(random.Random(tohum))
            x, y, aci = u(u.sure + 1)
            self.assertAlmostEqual(abs(x - 640) / 10, u.uzaklik)
            self.assertEqual((y, aci), (1, 0))
            for t in np.arange(0, u.sure, 0.05):
                self.assertLess(abs(u(t + 0.05)[0] - u(t)[0]), 25)

    def test_cizim_her_kalabalikta(self):
        for n in (1, 2, 5, 6, 14, 20):
            o = [oyunlar.Oyuncu(k, "😀" if k == 1 else f"Çok uzun isimli oyuncu {k}", b"bozuk") for k in range(n)]
            sec = {k: "taş" for k in range(n)}
            for resim in (
                oyun_ekrani.lobi("a", "b", o, 0.5), oyun_ekrani.tkm_secim(1, o, {0}, 0),
                oyun_ekrani.tkm_sonuc(1, o, sec, {0}, "x", 1.2), oyun_ekrani.tkm_sonuc(1, o, {}, {0}, "x", 4),
                oyun_ekrani.parasut([(k, oyunlar.Ucus()) for k in o], 5),
                oyun_ekrani.zar_sonuc(1, o, {k: (k % 6 + 1, 6) for k in range(n)}, {0}, "x", 1),
                oyun_ekrani.zar_sonuc(2, o, {k: (k % 6 + 1, 6) for k in range(n)}, {0}, "x", 3),
                oyun_ekrani.siralama("a", [(k, "1") for k in o]), oyun_ekrani.replik("Uzun " * 60, o[0], "d", 1, 2.0),
            ):
                self.assertEqual((resim.size, resim.mode), ((1280, 720), "RGB"))


class _Yanit:
    def __init__(self, test):
        self.test, self.metin = test, None

    def is_done(self):
        return False

    async def edit_message(self, **icerik):
        self.test.mesaj.update(icerik)

    async def defer(self, **_):
        pass

    async def send_message(self, metin, **_):
        self.metin = metin


class OyunTesti(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.addCleanup(self.klasor.cleanup)
        eski = puanlar.DOSYA
        self.addCleanup(lambda: setattr(puanlar, "DOSYA", eski))
        puanlar.DOSYA = os.path.join(self.klasor.name, "puanlar.json")
        self.mesaj, self.metinler, self.kumanda = {}, [], []
        test = self

        class Mesaj:
            async def edit(self, **icerik):
                test.mesaj = icerik
                test.metinler.append(icerik["content"])

        async def send(**icerik):
            await Mesaj().edit(**icerik)
            return Mesaj()

        self.kisiler = {k: self._kisi(k, ad) for k, ad in ((1, "Ali"), (2, "Ayşe"), (3, "Can"), (9, "Bot"))}
        self.oda = SimpleNamespace(voice_states=dict.fromkeys(self.kisiler))
        for k in self.kisiler.values():
            k.voice = SimpleNamespace(channel=self.oda)
        self.kanal = SimpleNamespace(guild=SimpleNamespace(id=7, me=self.kisiler[9]), send=send)
        self.calar = SimpleNamespace(
            ses=SimpleNamespace(channel=self.oda), oyun=None, oyun_sahnesi=None, duraklatildi=False,
            duraklat=lambda: self.kumanda.append("dur"), devam=lambda: self.kumanda.append("devam"),
        )

    def _kisi(self, kimlik, ad):
        return SimpleNamespace(id=kimlik, display_name=ad, display_avatar=None)

    async def bas(self, kimlik, yazi):
        yanit = _Yanit(self)
        i = SimpleNamespace(
            user=self.kisiler[kimlik], guild_id=7, response=yanit, client=SimpleNamespace(calarlar={7: self.calar})
        )
        gorunum = self.mesaj["view"]
        dugme = next(d for d in gorunum.children if yazi in d.label)
        try:
            await dugme.callback(i)
        except muzik.MuzikHatasi as hata:
            await gorunum.on_error(i, hata, dugme)
        return yanit.metin

    async def bekle(self, kosul):
        async with asyncio.timeout(8):
            while not kosul():
                await asyncio.sleep(0.005)
                if self.calar.oyun_sahnesi:
                    self.assertEqual(self.calar.oyun_sahnesi().size, (1280, 720))

    def ac(self, tur, baslatan=1, **sureler):
        oyun = oyunlar.OYUNLAR[tur](self.calar, self.kanal, self.kisiler[baslatan])
        for ad, deger in {"SON_SN": 0.05, **sureler}.items():
            setattr(oyun, ad, deger)
        self.calar.oyun = oyun
        self.gorev = asyncio.create_task(oyun.calistir())
        return oyun

    async def test_tkm(self):
        self.ac("tkm", SAYIM_SN=0.05, ACILIS_SN=0.05)
        await self.bekle(lambda: "Katılanlar (1)" in self.mesaj.get("content", ""))
        self.assertIsNone(await self.bas(2, "Katıl"))
        await self.bas(3, "Katıl")
        self.assertIn("Katılanlar (3)", self.mesaj["content"])
        self.assertIn("yalnız oyunu açan", await self.bas(2, "Başlat"))
        await self.bas(1, "Başlat")
        await self.bekle(lambda: "1. tur · 3" in self.mesaj["content"])
        await self.bas(1, "Taş")
        self.assertIn("kağıt", await self.bas(1, "Kağıt"))
        await self.bas(2, "Kağıt")
        self.assertNotIn("Ayşe", self.mesaj["content"])
        await self.bas(3, "Taş")
        await self.bekle(lambda: "2. tur · 2" in self.mesaj["content"])
        self.assertIn("oynamıyorsun", await self.bas(3, "Taş"))
        await self.bas(1, "Makas")
        await self.bas(2, "Taş")
        await self.gorev
        self.assertIn("Ayşe kazandı!", self.mesaj["content"])
        self.assertIsNone(self.mesaj["view"])
        self.assertEqual(puanlar.siralama(7), [("Ayşe", 3, 1), ("Ali", 2, 0), ("Can", 1, 0)])
        self.assertIn("1. **Ayşe**: 3 puan", oyunlar.puan_metni(7))
        self.assertEqual((self.calar.oyun, self.calar.oyun_sahnesi), (None, None))

    async def test_tkm_bota_karsi_puansiz(self):
        self.ac("tkm", SAYIM_SN=0, ACILIS_SN=0, LOBI_SN=0.05)
        while not self.gorev.done():
            if self.mesaj.get("view") and "Makas" in str([d.label for d in self.mesaj["view"].children]):
                await self.bas(1, "Makas")
            await asyncio.sleep(0.005)
        await self.gorev
        self.assertIn("kazandı", self.mesaj["content"])
        self.assertEqual(puanlar.siralama(7), [])

    async def test_kimse_secmezse_ve_iptal(self):
        self.ac("tkm", LOBI_SN=0.02, SECIM_SN=0.02)
        await self.gorev
        self.assertIn("Kimse seçim yapmadı", self.mesaj["content"])
        self.ac("parasut")
        await self.bekle(lambda: self.mesaj.get("view"))
        await self.bas(1, "İptal")
        await self.gorev
        self.assertIn("iptal", self.mesaj["content"])

    async def test_parasut(self):
        oyun = self.ac("parasut", HIZ=40)
        await self.bekle(lambda: self.mesaj.get("view"))
        await self.bas(2, "Katıl")
        await self.bas(1, "Başlat")
        await self.gorev
        self.assertEqual(sorted(p for _, p, _ in puanlar.siralama(7)), [2, 3])
        self.assertIn(puanlar.siralama(7)[0][0], self.mesaj["content"].split("\n")[1])
        self.assertEqual(len(oyun.oyuncular), 2)

    async def test_zar_beraberlikte_tekrar(self):
        # Ali 5+5, Ayşe 4+6, Can 1+2; sonra Ali 1+1, Ayşe 6+6
        atis = iter([5, 5, 4, 6, 1, 2, 1, 1, 6, 6])
        eski = oyunlar.random
        oyunlar.random = SimpleNamespace(randint=lambda a, b: next(atis))
        self.addCleanup(lambda: setattr(oyunlar, "random", eski))
        self.ac("zar", DONME_SN=0.02, ACILIS_SN=0.02)
        await self.bekle(lambda: self.mesaj.get("view"))
        await self.bas(2, "Katıl")
        await self.bas(3, "Katıl")
        await self.bas(1, "Başlat")
        await self.bekle(lambda: "3 kişi" in self.mesaj["content"])
        for k in (1, 2, 3):
            await self.bas(k, "Zar at")
        await self.bekle(lambda: "2 kişi. " in self.mesaj["content"])
        self.assertIn("yoksun", await self.bas(3, "Zar at"))
        await self.bas(1, "Zar at")
        await self.bas(2, "Zar at")
        await self.gorev
        self.assertIn("Ayşe kazandı!", self.mesaj["content"])
        self.assertIn("6 + 6 = **12**", self.mesaj["content"])
        self.assertEqual([(a, p) for a, p, _ in puanlar.siralama(7)], [("Ayşe", 3), ("Ali", 2), ("Can", 1)])

    async def test_zar_bota_karsi(self):
        self.ac("zar", LOBI_SN=0.02, ATIS_SN=0.02, DONME_SN=0, ACILIS_SN=0)
        await self.gorev
        self.assertIn("kazandı", self.mesaj["content"])
        self.assertEqual(puanlar.siralama(7), [])

    async def test_menu(self):
        self.assertEqual(len(oyunlar.OyunMenusu().to_components()), 2)
        self.assertEqual(len(oyunlar.BurcFormu().to_dict()["components"]), 3)

    async def test_burc_gizliligi(self):
        olan = []

        async def yorumla(metin):
            return "YORUM", "HESAP 15.03.1998"

        async def defer(**_):
            olan.append("defer")

        async def send(metin, ephemeral=False, **_):
            olan.append((metin, ephemeral))

        eski, burc.yorumla = burc.yorumla, yorumla
        self.addCleanup(lambda: setattr(burc, "yorumla", eski))
        i = SimpleNamespace(
            user=self.kisiler[1], response=SimpleNamespace(defer=defer), followup=SimpleNamespace(send=send)
        )
        with self.assertRaises(muzik.MuzikHatasi):
            await oyunlar.burc_yanitla(i, "bilmem")
        self.assertEqual(olan, [])
        await oyunlar.burc_yanitla(i, "15.03.1998")
        self.assertEqual(olan[0], "defer")
        self.assertFalse(olan[1][1] or "1998" in olan[1][0])
        self.assertEqual(olan[2], ("HESAP 15.03.1998", True))

    async def test_replik(self):
        metin, acik = "Paran senin olsun, ben gururumu satmam!", []
        duyulan = {1: metin, 2: "paran senin", 3: ""}

        @asynccontextmanager
        async def dinlenen(kimlik):
            async def kaydet(sure, seviye):
                return np.full(16000, kimlik / 10, np.float32)

            acik.append(kimlik)
            yield None if kimlik == 3 else kaydet
            acik.remove(kimlik)

        async def yukle():
            pass

        self.calar.ses.dinlenen = dinlenen
        eski = dinle.modeli_yukle, dinle.sirayla_cevir, oyunlar.replikleri_oku
        dinle.modeli_yukle = yukle
        dinle.sirayla_cevir = lambda s: duyulan[round(float(s[0]) * 10)]
        oyunlar.replikleri_oku = lambda: [metin]
        try:
            self.ac("replik", GERI_SAYIM_SN=0.02)
            await self.bekle(lambda: self.mesaj.get("view"))
            self.assertIn("kaydedilmez", self.mesaj["content"])
            await self.bas(2, "Katıl")
            await self.bas(3, "Katıl")
            await self.bas(1, "Başlat")
            for _ in range(2):  # Can duyulmuyor, oylanmaz
                onceki = self.mesaj
                await self.bekle(lambda: self.mesaj is not onceki and self.mesaj.get("view") and "oy ver" in self.mesaj["content"])
                self.assertEqual(acik, [])  # oylamada mikrofon kapalı
                sirada = 1 if "Ali" in self.mesaj["content"] else 2
                self.assertIn("Kendine", await self.bas(sirada, "5"))
                for k in {1, 2, 3} - {sirada}:
                    await self.bas(k, "5")
            await self.gorev
        finally:
            dinle.modeli_yukle, dinle.sirayla_cevir, oyunlar.replikleri_oku = eski
        self.assertIn("1. Ali: **100** (doğruluk 100, yıldız 5.0/5)", self.mesaj["content"])
        self.assertIn("3. Can: **0**", self.mesaj["content"])
        self.assertEqual(self.kumanda, ["dur", "devam"])
        self.assertEqual([(a, p) for a, p, _ in puanlar.siralama(7)], [("Ali", 3), ("Ayşe", 2)])

    async def test_bot_kanaldan_cikarsa(self):
        self.ac("parasut")
        await self.bekle(lambda: self.mesaj.get("view"))
        self.gorev.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await self.gorev
        await self.bekle(lambda: "yarıda kaldı" in self.mesaj["content"])
        self.assertIsNone(self.mesaj["view"])

    def test_bozuk_puan_dosyasi_silinmez(self):
        with open(puanlar.DOSYA, "w") as d:
            d.write("{bozuk")
        puanlar.ekle(7, [(1, "Ali", 3, True)])
        self.assertEqual(puanlar.siralama(7), [("Ali", 3, 1)])
        self.assertIn("puanlar.bozuk.json", os.listdir(self.klasor.name))


class DinlemeTesti(unittest.IsolatedAsyncioTestCase):
    async def test_yalniz_sirasi_gelen_dinlenir(self):
        class Yayin:
            kind, source = rtc.TrackKind.KIND_AUDIO, rtc.TrackSource.SOURCE_MICROPHONE
            abone = False

            def set_subscribed(self, deger):
                self.abone = deger

            @property
            def track(self):
                return "iz" if self.abone else None

        op4, yayinlar = [], {k: Yayin() for k in ("user_1_a", "user_12_b")}
        kisiler = {k: SimpleNamespace(identity=k, track_publications={"t": y}) for k, y in yayinlar.items()}

        async def gonder(veri):
            op4.append(veri["d"]["self_deaf"])

        ws = SimpleNamespace(send_as_json=gonder)
        istemci = SimpleNamespace(_connection=SimpleNamespace(_get_websocket=lambda _: ws))
        s = ses.MicupSes(istemci, SimpleNamespace(id=2, guild=SimpleNamespace(id=1)))
        s.oda = SimpleNamespace(remote_participants=kisiler)
        async with s.dinlenen(1) as kaydet:
            self.assertTrue(callable(kaydet))
            self.assertEqual([y.abone for y in yayinlar.values()], [True, False])
        self.assertEqual([y.abone for y in yayinlar.values()], [False, False])
        self.assertEqual(op4, [False, True])  # dinlerken "sağır" görünmüyor, sonra yine görünüyor
        async with s.dinlenen(5) as kaydet:
            self.assertIsNone(kaydet)


if __name__ == "__main__":
    unittest.main()
