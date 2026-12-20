"""Doğum bilgisinden güneş, ay ve yükselen burcu; günün yorumu internetten. Doğum bilgisi saklanmaz."""

import asyncio
import html
import json
import logging
import math
import re
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from muzik import MuzikHatasi

log = logging.getLogger("micup.burc")

# ad, simge, güneş, yükselen, ay
BURCLAR = [
    ("Koç", "♈", "Aklına koyduğunu beklemeden yaparsın. Cesur ve açık sözlüsün; sabır sonradan öğrendiğin bir şey.",
     "Ortama girince enerjin hemen fark edilir. İnsanlar seni lafını esirgemeyen biri olarak tanır.",
     "Çabuk parlar, çabuk sönersin. Kırıldığında susmaz, o an söylersin."),
    ("Boğa", "♉", "Ayağın yere basar. Rahatına, sofrana ve sözüne düşkünsün; inadın tuttu mu kimse yerinden oynatamaz.",
     "Sakin ve güven veren bir havan var. Acele ettirilmekten hiç hoşlanmazsın.",
     "Huzuru bildik şeylerde bulursun. Ani değişiklik seni göründüğünden çok yorar."),
    ("İkizler", "♊", "Merakın hiç bitmez. Aynı anda üç iş, beş sohbet götürürsün; sıkılmak en büyük düşmanın.",
     "Konuşkan ve hazırcevapsın. Tanımadığın biriyle bile lafı hemen kurarsın.",
     "Duygularını anlatarak çözersin. Kafan geceleri susmak bilmez."),
    ("Yengeç", "♋", "Sevdiklerini kanatlarının altına alırsın. Her şeyi hatırlarsın, kırıldığın günü bile.",
     "İlk bakışta çekingen, alışınca sıcacık birisin. Kime güveneceğini sezersin.",
     "Duyguların gelgit gibi. Evinde, kendi insanlarının yanında toparlanırsın."),
    ("Aslan", "♌", "Işığın üstünde olmasını seversin ve taşırsın da. Cömertsin; emeğinin görülmemesi seni üzer.",
     "Girdiğin yerde fark edilirsin. Duruşun çoğu zaman sözünden önce konuşur.",
     "Sevildiğini duymak istersin. Gururun incinince bunu belli etmemeye çalışırsın."),
    ("Başak", "♍", "Kimsenin görmediği ayrıntıyı sen görürsün. Yardımcı ve düzenlisin; en sert eleştiriyi kendine yaparsın.",
     "Derli toplu ve ölçülü görünürsün. Önce izler, sonra konuşursun.",
     "Kafanı işle meşgul ederek rahatlarsın. Olmayacak şeyi bile dert edebilirsin."),
    ("Terazi", "♎", "Dengeyi ve güzelliği ararsın. Herkesi dinlersin, bu yüzden karar vermek uzun sürer.",
     "Kibar ve çekicisin. İnsanlar yanında kendini rahat hisseder.",
     "Kavga seni yorar. Huzur bozulmasın diye bazen içindekini yutarsın."),
    ("Akrep", "♏", "Ya hep ya hiçsin. Sezgin güçlü, sadakatin derin; sırrı sende kalır, kazığı da unutmazsın.",
     "Bakışın insanı tartar. Az konuşursun ama merak uyandırırsın.",
     "Her şeyi derinden yaşarsın. Canın yandığında bunu pek kimse bilmez."),
    ("Yay", "♐", "Özgürlüğüne düşkün, neşeli ve açık sözlüsün. Yeni yer, yeni insan, yeni fikir sana iyi gelir.",
     "Rahat ve güler yüzlüsün. Dobralığın bazen patavatsızlığa kaçar.",
     "Daraldığında uzaklaşmak istersin. Umudunu çabuk toparlarsın."),
    ("Oğlak", "♑", "Hedefini koyar, yavaş yavaş tırmanırsın. Sorumluluğu erken öğrenmişsin; şakan kuru ama sağlam.",
     "Ciddi ve mesafeli görünürsün. Tanıyan içindeki esprili insanı bilir.",
     "Duygunu göstermekte zorlanırsın. Sevgini sözle değil, yaptıklarınla anlatırsın."),
    ("Kova", "♒", "Kalabalığın gittiği yöne gitmezsin. Fikirlerin farklı, arkadaşlığın kıymetli; kurala pek gelemezsin.",
     "Kendine has bir havan var. İnsanlar seni çözmekte zorlanır, bu da hoşuna gider.",
     "Duygularına biraz uzaktan bakarsın. Daralınca yalnız kalmak istersin."),
    ("Balık", "♓", "Hayal gücün geniş, kalbin yumuşak. Başkasının derdini kendi derdin gibi taşırsın.",
     "Dalgın ve yumuşak bir havan var. Ortamın duygusunu hemen kaparsın.",
     "Müzik, film, bir söz seni alıp götürür. Hayır demek sana zor gelir."),
]
_AYLAR = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()
# Şehir adı sayılmayan kelimeler
_BOS = re.compile(
    r"(burc|burç|yükselen|yorum|doğ|saat|tarih|söyle|bak|hesapla|öğren)\w*|"
    r"ne|nedir|neymiş|benim|bana|bize|bir|bu|şu|lütfen|günlük|bugün\w*|ve|ile|de|da|lavuk|hadi|misin|mısın"
)


def kucult(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


# --- gökyüzü ---


def _gun(an):
    """J2000'den bu yana gün."""
    return (an - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400


def _sin(derece):
    return math.sin(math.radians(derece))


def gunes(an):
    """Güneşin tutulum boylamı (derece)."""
    g = _gun(an)
    m = 357.529 + 0.98560028 * g
    return (280.459 + 0.98564736 * g + 1.915 * _sin(m) + 0.020 * _sin(2 * m)) % 360


def ay(an):
    """Ayın tutulum boylamı; en büyük terimlerle, yaklaşık 0,2 derece hatayla."""
    g = _gun(an)
    m = 134.963 + 13.064993 * g  # ayın ayrıklığı
    d = 297.850 + 12.190749 * g  # güneşten uzaklığı
    s = 357.529 + 0.98560028 * g
    f = 93.272 + 13.229350 * g
    return (
        218.316 + 13.176396 * g + 6.289 * _sin(m) + 1.274 * _sin(2 * d - m) + 0.658 * _sin(2 * d)
        + 0.214 * _sin(2 * m) - 0.185 * _sin(s) - 0.114 * _sin(2 * f) + 0.059 * _sin(2 * d - 2 * m)
        + 0.057 * _sin(2 * d - s - m) + 0.053 * _sin(2 * d + m) + 0.046 * _sin(2 * d - s)
        - 0.041 * _sin(s - m) - 0.035 * _sin(d) - 0.031 * _sin(s + m)
    ) % 360


def yukselen(an, enlem, boylam):
    """O an doğu ufkunda yükselen tutulum boylamı."""
    g = _gun(an)
    yildiz = math.radians((280.46062 + 360.98564737 * g + boylam) % 360)
    egim = math.radians(23.4393 - 3.563e-7 * g)
    return (
        math.degrees(
            math.atan2(
                math.cos(yildiz),
                -(math.sin(yildiz) * math.cos(egim) + math.tan(math.radians(enlem)) * math.sin(egim)),
            )
        )
        % 360
    )


def burc_no(boylam):
    return int(boylam // 30) % 12


# --- doğum bilgisi ---


def coz(metin):
    """(tarih, burç no, (saat, dakika), şehir); bulunmayan None. Tarih ya da burç mutlaka vardır."""
    metin = " ".join(re.findall(r"\w+", kucult(metin)))
    tarih = zaman = burc = None
    if m := re.search(rf"\b(\d{{1,2}}) (\d{{1,2}}|{'|'.join(_AYLAR)}) (\d{{4}})\w*", metin):
        ay_no = int(m[2]) if m[2].isdigit() else _AYLAR.index(m[2]) + 1
        try:
            tarih = date(int(m[3]), ay_no, int(m[1]))
        except ValueError:
            raise MuzikHatasi("Böyle bir tarih yok. Gün.ay.yıl diye yaz: 15.03.1998") from None
        if not date(1900, 1, 1) <= tarih <= date.today():
            raise MuzikHatasi("Doğum tarihi 1900 ile bugün arasında olmalı.")
        metin = metin[: m.start()] + metin[m.end() :]
    if m := re.search(r"\b(?:saat )?(\d{1,2}) (\d{2})\b|\bsaat (\d{1,2})\b", metin):
        zaman = int(m[1] or m[3]), int(m[2] or 0)
        if zaman[0] > 23 or zaman[1] > 59:
            raise MuzikHatasi("Saati 14:30 gibi yaz.")
        metin = metin[: m.start()] + metin[m.end() :]
    kelimeler = metin.split()
    if not tarih:
        adlar = [kucult(b[0]) for b in BURCLAR]
        burc = next((adlar.index(k) for k in kelimeler if k in adlar), None)
    if not tarih and burc is None:
        raise MuzikHatasi(
            "Doğum tarihini de yaz: `15.03.1998`. Yükselen için saatle şehri de ekle: `15.03.1998 14:30 Sivas`. "
            "Yalnız günlük yorum istersen burcunu yaz: `koç burcu`."
        )
    sehir = " ".join(k for k in kelimeler if not _BOS.fullmatch(k) and not k.isdigit()) if tarih else ""
    return tarih, burc, zaman, sehir or None


@lru_cache(256)
def sehir_bul(ad):
    """(görünen ad, enlem, boylam, saat dilimi). Dışarıya yalnız şehir adı gider."""
    sorgu = urllib.parse.urlencode({"name": ad, "count": 10, "language": "tr"})
    try:
        with urllib.request.urlopen("https://geocoding-api.open-meteo.com/v1/search?" + sorgu, timeout=8) as y:
            yerler = json.load(y).get("results") or []
    except (OSError, ValueError) as hata:
        log.warning("Şehir aranamadı: %r", hata)
        raise MuzikHatasi("Şehri bulmak için internete ulaşamadım, birazdan tekrar dene.") from None
    yerler = [y for y in yerler if y.get("timezone")]
    if not yerler:
        raise MuzikHatasi("Bu adda bir şehir bulamadım. Yalnız şehir adını yaz: Sivas")
    y = max(yerler, key=lambda y: y.get("population") or 0)
    ulke = "Türkiye" if y.get("country_code") == "TR" else y.get("country", "")
    return f"{y['name']}, {ulke}", y["latitude"], y["longitude"], y["timezone"]


# --- günün yorumu ---


def _adres(no):
    sade = unicodedata.normalize("NFKD", kucult(BURCLAR[no][0]).replace("ı", "i")).encode("ascii", "ignore").decode()
    return f"https://www.mynet.com/kadin/burclar-astroloji/{sade}-burcu-gunluk-yorumu.html"


def _tanitim(sayfa):
    """Sayfanın bağlantı önizlemesi için verdiği kısa tanıtım, son tam cümlesine kadar."""
    m = re.search(r'<meta property="og:description" content="([^"]*)"', sayfa)
    metin = html.unescape(m[1]) if m else ""
    metin = re.sub(r"^.{0,12}Burcu Günlük Yorumu\.?\s*", "", metin).replace("\ufffd", "").strip()
    metin = re.sub(r"\.([A-ZÇĞİÖŞÜ])", r". \1", metin)
    kesik = metin.rstrip(".… ")
    son = max(kesik.rfind("."), kesik.rfind("!"), kesik.rfind("?"))
    if metin.endswith("..") and son >= 40:
        kesik = kesik[: son + 1]
    elif kesik:
        kesik = kesik.rsplit(" ", 1)[0].rstrip(",;") + "…" if metin.endswith("..") else kesik + "."
    return kesik[:1].upper().replace("I", "İ" if kesik[:1] == "i" else "I") + kesik[1:]


@lru_cache(24)
def _gunun_yorumu(no, gun):
    istek = urllib.request.Request(_adres(no), headers={"User-Agent": "micup-muzik/1.0"})
    with urllib.request.urlopen(istek, timeout=8) as y:
        metin = _tanitim(y.read(2_000_000).decode("utf-8", "replace"))
    if not metin:
        raise ValueError("sayfada yorum yok")
    return metin


async def _bugun(no):
    try:
        metin = await asyncio.to_thread(_gunun_yorumu, no, date.today())
        return f"📅 **Bugün {BURCLAR[no][0]} için:** “{metin}”\n-# Devamı: <{_adres(no)}>"
    except (OSError, ValueError) as hata:
        log.warning("Günün yorumu alınamadı: %r", hata)
        return "📅 Bugünün yorumunu internetten alamadım, birazdan tekrar dene."


# --- yorum ---


async def yorumla(metin):
    """(herkese gösterilecek yorum, yalnız soranı ilgilendiren hesap notu)."""
    tarih, burc, zaman, sehir = coz(metin)
    if burc is not None:
        ad, simge, yazi, *_ = BURCLAR[burc]
        return f"{simge} **{ad}**\n{yazi}\n\n{await _bugun(burc)}", ""

    notlar, yuk = [], None
    if zaman and sehir:
        yer, enlem, boylam, dilim = await asyncio.to_thread(sehir_bul, sehir)
        an = datetime(tarih.year, tarih.month, tarih.day, *zaman, tzinfo=ZoneInfo(dilim)).astimezone(timezone.utc)
        g, a, derece = burc_no(gunes(an)), burc_no(ay(an)), yukselen(an, enlem, boylam)
        yuk = burc_no(derece)
        notlar.append(f"Hesap: {tarih:%d.%m.%Y} {zaman[0]:02}:{zaman[1]:02}, {yer}.")
        if min(derece % 30, 30 - derece % 30) < 2:
            diger = BURCLAR[(yuk + (1 if derece % 30 > 15 else -1)) % 12][0]
            notlar.append(f"Yükselenin sınırda; doğum saatin birkaç dakika oynarsa {diger} olur.")
    else:
        bas = datetime(tarih.year, tarih.month, tarih.day, tzinfo=timezone(timedelta(hours=3)))
        son = bas + timedelta(days=1)
        g = burc_no(gunes(bas + timedelta(hours=12)))
        ay_bas, ay_son = burc_no(ay(bas)), burc_no(ay(son))
        a = ay_bas if ay_bas == ay_son else None
        notlar.append(f"Hesap: {tarih:%d.%m.%Y}.")
        if burc_no(gunes(bas)) != burc_no(gunes(son)):
            notlar.append("Güneş o gün burç değiştirmiş; kesin sonuç için saatle şehri de yaz.")
        eksik = " ve ".join(x for x, var in (("doğum saatini", zaman), ("doğduğun şehri", sehir)) if not var)
        notlar.append(f"Yükselenin için {eksik} de yaz: 15.03.1998 14:30 Sivas")

    satirlar = [f"{BURCLAR[g][1]} **Güneş burcun {BURCLAR[g][0]}**\n{BURCLAR[g][2]}"]
    if yuk is not None:
        satirlar.append(f"{BURCLAR[yuk][1]} **Yükselenin {BURCLAR[yuk][0]}** (dışarıdan görünen)\n{BURCLAR[yuk][3]}")
    if a is not None:
        satirlar.append(f"🌙 **Ay burcun {BURCLAR[a][0]}** (iç dünyan)\n{BURCLAR[a][4]}")
    satirlar.append(await _bugun(g))
    return "\n\n".join(satirlar), " ".join(notlar)
