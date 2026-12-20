"""Oyunların ekran görüntüleri. Her işlev bir kare döndürür; oyun kurallarından bağımsızdır."""

import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ekran import _EMOJI, BOY, EN, KOYU, SOLUK, VURGU, YAZI, ZEMIN, _renk, bol, font

YESIL = "#3ddc97"
RENKLER = ("#ff4fb8", "#5b8cff", "#3ddc97", "#ffb84f", "#b07cff", "#4fd8ff", "#ff6b6b", "#d4e157")
ELLER = {"taş": "✊", "kağıt": "✋", "makas": "✌"}
ZEMIN_Y = 600


@lru_cache(128)
def emoji(harf, boy):
    """Renkli emoji, boy x boy."""
    try:
        f = ImageFont.truetype("seguiemj.ttf", boy)
    except OSError:
        return Image.new("RGBA", (boy, boy))
    resim = Image.new("RGBA", (boy * 2, boy * 2))
    ImageDraw.Draw(resim).text((boy, boy), harf, font=f, anchor="mm", embedded_color=True)
    kutu = resim.getbbox()
    return ImageOps.pad(resim.crop(kutu), (boy, boy)) if kutu else Image.new("RGBA", (boy, boy))


@lru_cache(8)
def _daire_maskesi(boy):
    maske = Image.new("L", (boy * 4, boy * 4), 0)
    ImageDraw.Draw(maske).ellipse((0, 0, boy * 4 - 1, boy * 4 - 1), fill=255)
    return maske.resize((boy, boy), Image.Resampling.LANCZOS)


@lru_cache(256)
def yuz(resim, ad, boy):
    """Yuvarlak profil resmi; resim yoksa adının baş harfi. `resim` ham dosya baytlarıdır."""
    try:
        kare = ImageOps.fit(Image.open(io.BytesIO(resim)).convert("RGB"), (boy, boy), Image.Resampling.LANCZOS)
        if not resim:
            raise ValueError
    except (OSError, ValueError, TypeError, Image.DecompressionBombError):
        kare = Image.new("RGB", (boy, boy), RENKLER[sum(map(ord, ad)) % len(RENKLER)])
        harf = (_EMOJI.sub("", ad).strip() or "?")[0].upper()
        ImageDraw.Draw(kare).text((boy / 2, boy / 2), harf, font=font(harf, boy // 2), fill=YAZI, anchor="mm")
    kare.putalpha(_daire_maskesi(boy))
    return kare


@lru_cache(1)
def _zemin():
    serit = Image.new("RGB", (1, BOY))
    for y in range(BOY):
        serit.putpixel((0, y), _renk(KOYU, ZEMIN, y / BOY))
    return serit.resize((EN, BOY))


def _yaz(c, xy, metin, boy, renk=YAZI, kalin=True, en=EN - 120, anchor="mm"):
    f = font(metin, boy, kalin)
    satir = bol(metin, f, en, 1)
    if satir:
        c.text(xy, satir[0], font=f, fill=renk, anchor=anchor)


def _baslangic(baslik, alt=""):
    resim = _zemin().copy()
    c = ImageDraw.Draw(resim)
    _yaz(c, (EN / 2, 60), baslik, 46)
    if alt:
        _yaz(c, (EN / 2, 112), alt, 28, SOLUK, False)
    return resim, c


def _sure_cubugu(c, oran, y=640):
    sol, sag = 340, EN - 340
    c.rounded_rectangle((sol, y - 5, sag, y + 5), 5, fill=_renk(ZEMIN, SOLUK, 0.3))
    if oran > 0.02:
        c.rounded_rectangle((sol, y - 5, sol + (sag - sol) * min(1, oran), y + 5), 5, fill=VURGU)


def _izgara(adet, ust=150, alt=600):
    """(yüz boyu, [merkezler], hücre eni): oyuncuları satırlara dağıtır."""
    sutun = adet if adet <= 5 else math.ceil(adet / 2) if adet <= 14 else 7
    satir = math.ceil(adet / sutun)
    hucre = 1160 / max(sutun, 3)
    boy = min(150, int((alt - ust) / satir * 0.55), int(hucre * 0.55))
    yerler = []
    for n in range(adet):
        s = n // sutun
        bu_satirda = min(sutun, adet - s * sutun)
        x = EN / 2 + (n % sutun - (bu_satirda - 1) / 2) * hucre
        yerler.append((x, ust + (s + 0.45) * (alt - ust) / satir))
    return boy, yerler, hucre - 12


def _yuz_koy(resim, c, o, x, y, boy, en, cerceve=None, soluk=False, ad_x=None):
    yuzu = yuz(o.resim, o.ad, boy)
    if soluk:
        yuzu = yuzu.copy()
        yuzu.putalpha(yuzu.getchannel("A").point(lambda p: p // 4))
    if cerceve:
        r = boy / 2 + 6
        c.ellipse((x - r, y - r, x + r, y + r), fill=cerceve)
    resim.paste(yuzu, (round(x - boy / 2), round(y - boy / 2)), yuzu)
    _yaz(c, (x if ad_x is None else ad_x, y + boy / 2 + 22), o.ad, 24, SOLUK if soluk else YAZI, en=en)


def lobi(baslik, kural, oyuncular, oran):
    resim, c = _baslangic(baslik, kural)
    boy, yerler, en = _izgara(len(oyuncular))
    for o, (x, y) in zip(oyuncular, yerler):
        _yuz_koy(resim, c, o, x, y, boy, en)
    _yaz(c, (EN / 2, 675), "Katılmak için sohbetteki butona bas", 26, SOLUK, False, en=600)
    _sure_cubugu(c, oran)
    return resim


def tkm_secim(tur, oyuncular, secenler, oran, baslik="", alt="Sohbetten seçimini yap, kimse görmez", is_adi="seçti"):
    resim, c = _baslangic(baslik or f"Taş Kağıt Makas · {tur}. tur", alt)
    boy, yerler, en = _izgara(len(oyuncular))
    for o, (x, y) in zip(oyuncular, yerler):
        _yuz_koy(resim, c, o, x, y, boy, en, YESIL if o.id in secenler else None)
    _yaz(c, (EN / 2, 675), f"{len(secenler)}/{len(oyuncular)} kişi {is_adi}", 26, SOLUK, False, en=600)
    _sure_cubugu(c, oran)
    return resim


def tkm_sonuc(tur, oyuncular, secimler, elenenler, metin, gecen):
    """Önce 3-2-1 sallar, sonra bütün elleri birden açar."""
    acik = gecen >= 3
    baslik = metin if acik else "Taş…" if gecen < 1 else "Kağıt…" if gecen < 2 else "Makas!"
    resim, c = _baslangic(baslik, f"{tur}. tur")
    boy, yerler, en = _izgara(len(oyuncular))
    el_boyu = max(30, int(boy * 0.8))
    for o, (x, y) in zip(oyuncular, yerler):
        elendi = acik and o.id in elenenler
        _yuz_koy(resim, c, o, x - boy * 0.35, y, boy, en, None if elendi or not acik else YESIL, elendi)
        el = emoji("✊" if not acik else ELLER.get(secimler.get(o.id), "💤"), el_boyu)
        zipla = 0 if acik else -abs(math.sin(gecen * math.pi)) * boy * 0.3
        resim.paste(el, (round(x + boy * 0.22), round(y - el_boyu / 2 + zipla)), el)
    return resim


_BENEKLER = {1: "4", 2: "08", 3: "048", 4: "0268", 5: "02468", 6: "023568"}


@lru_cache(64)
def _zar(sayi, boy):
    b = boy * 4
    p = Image.new("RGBA", (b, b))
    c = ImageDraw.Draw(p)
    c.rounded_rectangle((0, 0, b - 1, b - 1), b // 5, fill=YAZI)
    for yer in map(int, _BENEKLER[sayi]):
        x, y, r = b * (0.25 + yer % 3 * 0.25), b * (0.25 + yer // 3 * 0.25), b * 0.09
        c.ellipse((x - r, y - r, x + r, y + r), fill=KOYU)
    return p.resize((boy, boy), Image.Resampling.LANCZOS)


def zar_sonuc(tur, oyuncular, zarlar, kazananlar, metin, gecen, donme=2.0):
    """zarlar: {id: (a, b)}. Önce döner, `donme` saniye sonra hepsi birden durur."""
    acik = gecen >= donme
    resim, c = _baslangic(metin if acik else "Zarlar dönüyor…", f"{tur}. atış" if tur > 1 else "Yüksek atan kazanır")
    boy, yerler, en = _izgara(len(oyuncular))
    yuz_boyu, zar_boyu = int(boy * 0.7), int(boy * 0.44)
    for n, (o, (x, y)) in enumerate(zip(oyuncular, yerler)):
        kazandi = acik and o.id in kazananlar
        _yuz_koy(resim, c, o, x - boy * 0.5, y, yuz_boyu, en, YESIL if kazandi else None, acik and not kazandi, x)
        for k, sayi in enumerate(zarlar[o.id]):
            if not acik:
                sayi = (int(gecen * 14) * (3 + 2 * k) + n * 5 + k) % 6 + 1
            z = _zar(sayi, zar_boyu)
            zx, zy = x + boy * (0.16 + 0.5 * k), y
            if not acik:
                z = z.rotate(gecen * 400 + n * 40 + k * 70, Image.Resampling.BICUBIC, expand=True)
                zy -= abs(math.sin(gecen * 7 + n + k)) * boy * 0.15
            resim.paste(z, (round(zx - z.width / 2), round(zy - z.height / 2)), z)
    return resim


@lru_cache(64)
def _parasutcu(resim, ad, renk, boy):
    """Kubbe, ipler ve altında profil resmi; çevrilebilsin diye tek parça."""
    en = boy * 2
    p = Image.new("RGBA", (en, en))
    c = ImageDraw.Draw(p)
    yuz_boyu = int(en * 0.42)
    for x in (0.06, 0.34, 0.66, 0.94):
        c.line((en * x, en * 0.3, en / 2, en * 0.7), fill=SOLUK, width=3)
    c.pieslice((0, 0, en - 1, en * 0.62), 180, 360, fill=renk)
    c.pieslice((en * 0.28, 0, en * 0.72, en * 0.62), 180, 360, fill=_renk(renk, YAZI, 0.5))
    y = yuz(resim, ad, yuz_boyu)
    p.paste(y, (round((en - yuz_boyu) / 2), en - yuz_boyu), y)
    return p.resize((boy, boy), Image.Resampling.LANCZOS)


def parasut(ucuslar, gecen, metin=""):
    """ucuslar: [(oyuncu, ucus)]; ucus(gecen) -> (x, 0-1 alçalma, açı)."""
    resim, c = _baslangic(metin or "Paraşüt", "" if metin else "Bayrağa en yakın inen kazanır")
    for n in range(6):
        x, y = (n * 260 + gecen * (8 + n * 3)) % (EN + 240) - 120, 170 + (n * 97) % 300
        renk = _renk(ZEMIN, SOLUK, 0.18)
        for dx, dy, r in ((0, 0, 26), (32, -12, 34), (70, 0, 26)):
            c.ellipse((x + dx - r, y + dy - r * 0.7, x + dx + r, y + dy + r * 0.7), fill=renk)
    c.rectangle((0, ZEMIN_Y, EN, BOY), fill=_renk(KOYU, YESIL, 0.22))
    c.ellipse((EN / 2 - 90, ZEMIN_Y - 8, EN / 2 + 90, ZEMIN_Y + 14), outline=VURGU, width=3)
    bayrak = emoji("🚩", 110)
    resim.paste(bayrak, (EN // 2 - 26, ZEMIN_Y - 106), bayrak)
    boy = 130 if len(ucuslar) <= 8 else 96
    for n, (o, ucus) in enumerate(ucuslar):
        x, y, aci = ucus(gecen)
        p = _parasutcu(o.resim, o.ad, RENKLER[n % len(RENKLER)], boy)
        if abs(aci) > 0.5:
            p = p.rotate(aci, Image.Resampling.BICUBIC)
        ust = -boy + ZEMIN_Y * y
        resim.paste(p, (round(x - boy / 2), round(ust)), p)
        _yaz(c, (x, ust - 12), o.ad, 20, YAZI, en=150)
    return resim


def replik(metin, oyuncu, durum, oran, seviye=0.0, sira=""):
    resim, c = _baslangic(durum, sira)
    f = font(metin, 50)
    satirlar = bol(metin, f, EN - 200, 3)
    y = 255 - len(satirlar) * 33
    for satir in satirlar:
        c.text((EN / 2, y + 33), satir, font=f, fill=YAZI, anchor="mm")
        y += 66
    if seviye > 0.02:  # konuştukça büyüyen halka: mikrofonun duyulduğu belli olsun
        r = 76 + 40 * min(1.0, seviye)
        c.ellipse((EN / 2 - r, 480 - r, EN / 2 + r, 480 + r), fill=_renk(ZEMIN, VURGU, 0.6))
    _yuz_koy(resim, c, oyuncu, EN / 2, 480, 140, 400)
    _sure_cubugu(c, oran)
    return resim


def siralama(baslik, satirlar, alt=""):
    """satirlar: [(oyuncu, sağdaki yazı)], ilk sıra birinci."""
    resim, c = _baslangic(baslik, alt)
    satirlar = satirlar[:7]
    adim = min(88, 470 // max(1, len(satirlar)))
    boy = int(adim * 0.78)
    for n, (o, yazi) in enumerate(satirlar):
        y = 150 + adim * (n + 0.5)
        renk = _renk(ZEMIN, VURGU, 0.35 if n == 0 else 0.08)
        c.rounded_rectangle((200, y - adim / 2 + 4, EN - 200, y + adim / 2 - 4), 16, fill=renk)
        if n < 3:
            madalya = emoji("🥇🥈🥉"[n], int(boy * 0.8))
            resim.paste(madalya, (220, round(y - madalya.height / 2)), madalya)
        else:
            _yaz(c, (220 + boy * 0.4, y), str(n + 1), 30, SOLUK)
        yuzu = yuz(o.resim, o.ad, boy)
        resim.paste(yuzu, (310, round(y - boy / 2)), yuzu)
        _yaz(c, (330 + boy, y), o.ad, 32, en=400, anchor="lm")
        _yaz(c, (EN - 230, y), yazi, 28, YAZI if n == 0 else SOLUK, en=330, anchor="rm")
    return resim
