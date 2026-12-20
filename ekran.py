"""Ses kanalındaki "şu an çalıyor" görüntüsünü çizer. Micup'tan ve çalma döngüsünden bağımsızdır."""

import io
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

import sozler

EN, BOY = 1280, 720
ZEMIN, KOYU = "#1d1138", "#100820"
VURGU, YAZI, SOLUK = "#ff4fb8", "#faf5ff", "#ad9bd1"
YAZI_YANAN = "#ff8fd2"  # tam o an söylenen kelime; söylenip geçen VURGU renginde kalır

KAYMA_SN = 0.35
ONDE_SN = 0.15  # görüntünün kodlanıp ulaşması sesten biraz geç; satır o kadar erken yansın

# Micup karonun sol alt köşesine (yaklaşık 290x70) isim etiketi koyuyor; orası boş kalmalı.
CUBUK_Y = 620
KAPAK = 340
SOZ_X, SOZ_EN = 490, 730
SOZ_UST, SOZ_ALT = 40, 560
PARLAMA = 22  # söylenen kelimenin çevresindeki ışığın payı

_EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]")


@lru_cache(64)
def _font(boy, kalin, yazi):
    dosyalar = {
        "latin": ("segoeuib.ttf", "segoeui.ttf"),
        "kore": ("malgunbd.ttf", "malgun.ttf"),
        "japon": ("YuGothB.ttc", "YuGothM.ttc"),
        "cin": ("msyhbd.ttc", "msyh.ttc"),
    }[yazi]
    try:
        return ImageFont.truetype(dosyalar[0 if kalin else 1], boy)
    except OSError:
        return ImageFont.load_default(boy)


def font(metin, boy, kalin=True):
    """Metnin yazı sistemine uygun font; Segoe UI'da Uzakdoğu harfleri yok."""
    yazi = "latin"
    if re.search("[\uac00-\ud7af\u1100-\u11ff]", metin):
        yazi = "kore"
    elif re.search("[\u3040-\u30ff]", metin):
        yazi = "japon"
    elif re.search("[\u3400-\u9fff]", metin):
        yazi = "cin"
    return _font(boy, kalin, yazi)


def sure_yaz(saniye):
    dakika, sn = divmod(max(0, int(saniye)), 60)
    saat, dakika = divmod(dakika, 60)
    return f"{saat}:{dakika:02}:{sn:02}" if saat else f"{dakika}:{sn:02}"


def bol(metin, yazi_font, en, en_cok):
    """Metni `en` genişliğe sığan en çok `en_cok` satıra böler, sığmazsa … ile keser."""
    satirlar, kalan = [], " ".join(_EMOJI.sub("", metin).split())
    while kalan and len(satirlar) < en_cok:
        if yazi_font.getlength(kalan) <= en:
            satirlar.append(kalan)
            break
        son = len(satirlar) == en_cok - 1
        n = len(kalan)
        while n > 1 and yazi_font.getlength(kalan[:n].rstrip() + ("…" if son else "")) > en:
            n -= 1
        if son:
            satirlar.append(kalan[:n].rstrip() + "…")
            break
        bosluk = n if kalan[n : n + 1] == " " else kalan.rfind(" ", 0, n)
        n = bosluk if bosluk > 0 else n
        satirlar.append(kalan[:n].rstrip())
        kalan = kalan[n:].lstrip()
    return satirlar


def _diz(kelimeler, yazi_font, en):
    """Kelimeleri genişliğe göre alt alta satırlara dizer."""
    sira = [[]]
    for kelime in kelimeler:
        if sira[-1] and yazi_font.getlength("".join(sira[-1]) + kelime.rstrip()) > en:
            sira.append([])
        sira[-1].append(kelime)
    return sira


def _renk(a, b, oran):
    ikisi = zip(Image.new("RGB", (1, 1), a).getpixel((0, 0)), Image.new("RGB", (1, 1), b).getpixel((0, 0)))
    return tuple(round(x + (y - x) * oran) for x, y in ikisi)


def _kapak_ac(veri):
    if not veri:
        return None
    try:
        return ImageOps.fit(Image.open(io.BytesIO(veri)).convert("RGB"), (KAPAK, KAPAK), Image.Resampling.LANCZOS)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _nota(boy):
    """Kapağı olmayan şarkılar için."""
    resim = Image.new("RGB", (boy, boy), _renk(ZEMIN, VURGU, 0.25))
    c, b = ImageDraw.Draw(resim), boy / 100
    c.ellipse((26 * b, 62 * b, 46 * b, 78 * b), fill=VURGU)
    c.ellipse((58 * b, 56 * b, 78 * b, 72 * b), fill=VURGU)
    c.rectangle((42 * b, 28 * b, 46 * b, 70 * b), fill=VURGU)
    c.rectangle((74 * b, 22 * b, 78 * b, 64 * b), fill=VURGU)
    c.polygon([(42 * b, 28 * b), (78 * b, 22 * b), (78 * b, 33 * b), (42 * b, 39 * b)], fill=VURGU)
    return resim


class Sahne:
    """Tek bir şarkının görüntüsü. Değişmeyen kısımları bir kez çizer."""

    def __init__(self, ad, sanatci, sure, kapak=None, satirlar=()):
        self.ad, self.sanatci, self.sure = ad, sanatci, sure
        self.satirlar = list(satirlar)
        self._kapak = _kapak_ac(kapak)
        self._sonraki = None
        self._zemin = None
        self._taban = self._taban_ciz()
        self._maskeler, self._yerler, self._ortalar = self._sozleri_hazirla()

    # --- değişmeyen kısım ---

    def _taban_ciz(self):
        resim = Image.new("RGB", (EN, BOY), KOYU)
        if self._kapak:
            bulanik = ImageOps.fit(self._kapak, (EN // 8, BOY // 8)).filter(ImageFilter.GaussianBlur(10))
            bulanik = ImageEnhance.Brightness(bulanik.resize((EN, BOY), Image.Resampling.BICUBIC)).enhance(0.5)
            resim = Image.blend(bulanik, Image.new("RGB", (EN, BOY), KOYU), 0.72)
        sozlu = bool(self.satirlar)
        x, y = (70, 60) if sozlu else (110, 130)
        maske = Image.new("L", (KAPAK * 2, KAPAK * 2), 0)
        ImageDraw.Draw(maske).rounded_rectangle((0, 0, KAPAK * 2 - 1, KAPAK * 2 - 1), 44, fill=255)
        resim.paste(self._kapak or _nota(KAPAK), (x, y), maske.resize((KAPAK, KAPAK), Image.Resampling.LANCZOS))

        cizim = ImageDraw.Draw(resim)
        if sozlu:
            self._baslik(cizim, x, y + KAPAK + 18, KAPAK + 40, 36, 26)
        else:
            self._baslik(cizim, x + KAPAK + 60, y + 60, EN - x - KAPAK - 60 - 70, 60, 38)
        return resim

    def _baslik(self, cizim, x, y, en, boy, kucuk):
        f = font(self.ad, boy)
        for satir in bol(self.ad, f, en, 2):
            cizim.text((x, y), satir, font=f, fill=YAZI)
            y += round(boy * 1.25)
        f = font(self.sanatci, kucuk, False)
        for satir in bol(self.sanatci, f, en, 1):
            cizim.text((x, y + 4), satir, font=f, fill=SOLUK)

    def _sozleri_hazirla(self):
        """Her satırın yazı maskesi, kelimelerinin maskedeki yeri ve alt alta dizilince ortası."""
        maskeler, yerler, ortalar, y = [], [], [], 0
        for satir in self.satirlar:
            kelimeler = [_EMOJI.sub("", k[2]) for k in satir.kelimeler] or ["• • •"]
            for boy in (42, 36, 30):
                f = font(satir.metin, boy)
                sira = _diz(kelimeler, f, SOZ_EN)
                if len(sira) <= 2:
                    break
            adim = round(boy * 1.3)
            maske = Image.new("L", (SOZ_EN + 8, adim * len(sira) + 6), 0)
            cizim = ImageDraw.Draw(maske)
            yer = []
            for n, parcalar in enumerate(sira):
                cizim.text((2, adim * n), "".join(parcalar), font=f, fill=255)
                metin = ""
                for parca in parcalar:
                    sol = 2 + f.getlength(metin)
                    sag = 2 + f.getlength(metin + parca.rstrip())
                    metin += parca
                    ust = adim * n
                    yer.append((round(sol), ust, round(sag), maske.height if n == len(sira) - 1 else ust + adim))
            maskeler.append(maske)
            yerler.append(yer if satir.kelimeler else [])
            ortalar.append(y + maske.height / 2)
            y += maske.height + 24
        return maskeler, yerler, ortalar

    # --- değişen kısım ---

    def _kaydirma(self, konum):
        no = sozler.satir_no(self.satirlar, konum)
        if no < 0:
            return no, self._ortalar[0]
        if no == 0:
            return no, self._ortalar[0]
        oran = min(1.0, (konum - self.satirlar[no][0]) / KAYMA_SN)
        oran = 1 - (1 - oran) ** 3
        return no, self._ortalar[no - 1] + (self._ortalar[no] - self._ortalar[no - 1]) * oran

    def anahtar(self, konum, duraklatildi=False, sonraki=""):
        """Aynı anahtar aynı görüntü demektir; boşuna çizmemek için."""
        soz = None
        if self.satirlar:
            no, y = self._kaydirma(konum + ONDE_SN)
            soz = no, round(y), self._dolu(no, konum + ONDE_SN)
        return int(konum), duraklatildi, sonraki, soz

    def _dolu(self, no, konum):
        """(kelime no, söylenen kısmın sağ kenarı): yazı buraya kadar yanar."""
        if no < 0 or not self._yerler[no]:
            return -1, 0
        kelime, oran = sozler.dolgu(self.satirlar[no], konum)
        if kelime < 0:
            return -1, 0
        sol, _, sag, _ = self._yerler[no][kelime]
        return kelime, round(sol + (sag - sol) * oran)

    def kare(self, konum, duraklatildi=False, sonraki=""):
        """1280x720 RGB görüntü."""
        if self.sure:
            konum = min(konum, self.sure)
        if self._zemin is None or sonraki != self._sonraki:
            self._zemin, self._sonraki = self._taban.copy(), sonraki
            if sonraki:
                f = font(sonraki, 24, False)
                metin = bol(f"Sıradaki: {sonraki}", f, EN - 70 - 400, 1)[0]
                ImageDraw.Draw(self._zemin).text((EN - 70, CUBUK_Y + 62), metin, font=f, fill=SOLUK, anchor="rm")
        resim = self._zemin.copy()
        if self.satirlar:
            self._sozleri_ciz(resim, konum + ONDE_SN)
        self._cubugu_ciz(resim, konum, duraklatildi)
        return resim

    def _sozleri_ciz(self, resim, konum):
        no, kaydirma = self._kaydirma(konum)
        orta = (SOZ_UST + SOZ_ALT) / 2
        for n, (maske, y) in enumerate(zip(self._maskeler, self._ortalar)):
            merkez = orta + y - kaydirma
            ust = round(merkez - maske.height / 2)
            if ust < SOZ_UST or ust + maske.height > SOZ_ALT:
                continue
            if n != no:
                solma = min(0.85, 0.5 + abs(merkez - orta) / 480)
                resim.paste(_renk(YAZI, KOYU, solma), (SOZ_X, ust), maske)
                continue
            if not self._yerler[n]:
                resim.paste(VURGU, (SOZ_X, ust), maske)
                continue
            # Söylenmeyen kısım beyaz durur, söylendikçe soldan sağa yanar.
            kelime, kenar = self._dolu(n, konum)
            yanan, isikli = list(self._yerler[n][: kelime + 1]), False
            if yanan:
                sol, y0, sag, y1 = yanan[-1]
                yanan[-1] = (sol, y0, kenar, y1)
                isikli = sol < kenar < sag
            if isikli:
                isik = Image.new("L", (kenar - sol + 2 * PARLAMA, y1 - y0 + 2 * PARLAMA), 0)
                isik.paste(maske.crop(yanan[-1]), (PARLAMA, PARLAMA))
                isik = isik.filter(ImageFilter.GaussianBlur(9)).point(lambda p: min(255, p * 2))
                resim.paste(VURGU, (SOZ_X + sol - PARLAMA, ust + y0 - PARLAMA), isik)
            resim.paste(_renk(YAZI, KOYU, 0.15), (SOZ_X, ust), maske)
            for yer in yanan:
                if yer[2] > yer[0]:
                    renk = YAZI_YANAN if isikli and yer is yanan[-1] else VURGU
                    resim.paste(renk, (SOZ_X + yer[0], ust + yer[1]), maske.crop(yer))

    def _cubugu_ciz(self, resim, konum, duraklatildi):
        c = ImageDraw.Draw(resim)
        sol, sag, y = 180, EN - 180, CUBUK_Y
        f = font("", 26)
        c.text((sol - 22, y), sure_yaz(konum), font=f, fill=YAZI, anchor="rm")
        c.text((sag + 22, y), sure_yaz(self.sure) if self.sure else "--:--", font=f, fill=SOLUK, anchor="lm")
        c.rounded_rectangle((sol, y - 5, sag, y + 5), 5, fill=_renk(ZEMIN, SOLUK, 0.3))
        if self.sure:
            x = sol + (sag - sol) * konum / self.sure
            c.rounded_rectangle((sol, y - 5, max(x, sol + 10), y + 5), 5, fill=VURGU)
            c.ellipse((x - 11, y - 11, x + 11, y + 11), fill=YAZI)
        if duraklatildi:
            c.text((EN / 2, y - 34), "DURAKLATILDI", font=font("", 24), fill=YAZI, anchor="mm")


def bos_kare():
    """Hiçbir şey çalmazken."""
    resim = Image.new("RGB", (EN, BOY), KOYU)
    resim.paste(_nota(200), ((EN - 200) // 2, 170))
    c = ImageDraw.Draw(resim)
    c.text((EN / 2, 440), "Şu an bir şey çalmıyor", font=font("", 48), fill=YAZI, anchor="mm")
    c.text((EN / 2, 505), "/çal yazıp şarkı iste", font=font("", 32, False), fill=SOLUK, anchor="mm")
    return resim
