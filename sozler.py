"""Eşzamanlı şarkı sözleri (LRCLIB, anahtarsız). Ayrıştırma ve zamanlama da burada."""

import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from bisect import bisect_right
from typing import NamedTuple

import yaml

ADRES = "https://lrclib.net/api/"
SURE_PAYI = 3  # sn; süresi bundan farklı kayıt başka bir sürümdür, sözler kayar

ARA_SN = 5  # bundan uzun sessizlik ayrı bir çalgı arası satırı olur


class Satir(NamedTuple):
    bas: float
    metin: str  # boşsa çalgı arası
    kelimeler: tuple = ()  # (başlangıç, bitiş, metin); metinler birleşince satırı verir


_ETIKET = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_KELIME_ETIKETI = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
_KAYDIRMA = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.I)
_FAZLALIK = re.compile(
    r"\b(official|resmi|orijinal|original)\b.*$|\b(lyrics?|lyric video|remaster(ed)?|hd|4k|audio|video|klip)\b.*$", re.I
)


def ayristir(lrc):
    """LRC metnini zamana göre sıralı [(saniye, metin)] listesine çevirir; kelime zamanları tahminidir."""
    eslesme = _KAYDIRMA.search(lrc or "")
    kaydirma = int(eslesme[1]) / 1000 if eslesme else 0  # artı değer sözleri öne alır
    satirlar = []
    for satir in (lrc or "").splitlines():
        satir = satir.strip()
        zamanlar = []
        while e := _ETIKET.match(satir):
            kesir = float(f"0.{e[3]}") if e[3] else 0
            zamanlar.append(int(e[1]) * 60 + int(e[2]) + kesir)
            satir = satir[e.end() :].lstrip()
        metin = " ".join(_KELIME_ETIKETI.sub("", satir).split())
        satirlar += [(max(0.0, z - kaydirma), metin) for z in zamanlar]
    satirlar.sort(key=lambda s: s[0])
    if not any(metin for _, metin in satirlar):
        return []
    sonlar = [z for z, _ in satirlar[1:]] + [float("inf")]
    return [Satir(z, metin, _tahmin(z, son, metin)) for (z, metin), son in zip(satirlar, sonlar)]


def _tahmin(bas, son, metin):
    """Kelime zamanı verilmemiş satırın süresini kelimelere harf sayısına göre paylaştırır."""
    parcalar = re.findall(r"[\u3040-\u30ff\u3400-\u9fff]\s*|[^\s\u3040-\u30ff\u3400-\u9fff]+\s*", metin)
    harf = sum(len(p.strip()) for p in parcalar)
    if not harf:
        return ()
    birim = min((son - bas) * 0.9, max(1.0, harf * 0.14)) / harf
    kelimeler = []
    for p in parcalar:
        bitis = bas + len(p.strip()) * birim
        kelimeler.append((bas, bitis, p))
        bas = bitis
    return tuple(kelimeler)


def kelimeli_ayristir(dosya):
    """LRCLIB'in kelime zamanlı dosyasını (YAML) okur. Kelime zamanı yoksa boş liste."""
    satirlar, onceki_son = [], None
    ham = sorted((yaml.safe_load(dosya or "") or {}).get("lines") or [], key=lambda s: s["start_ms"])
    for s, sonraki_satir in zip(ham, [*ham[1:], None]):
        bas, kelimeler = s["start_ms"] / 1000, s.get("words") or []
        if onceki_son is not None and bas - onceki_son > ARA_SN:
            satirlar.append(Satir(onceki_son, ""))
        son = (s.get("end_ms") or 0) / 1000
        if kelimeler:
            baslar = [k["start_ms"] / 1000 for k in kelimeler]
            # Kaynakta satır sonu çoğu zaman son kelimenin başına yapışık; kelime birden yanmasın.
            en_gec = sonraki_satir["start_ms"] / 1000 if sonraki_satir else float("inf")
            son_kelime = len(str(kelimeler[-1]["text"]).strip())
            son = max(son, min(en_gec, baslar[-1] + max(0.35, 0.09 * son_kelime)))
            parcalar = tuple(
                # Kelimeden sonra susuluyorsa dolgu sessizliğe yayılmasın.
                (b, max(b, min(sonraki, b + 0.5 + 0.25 * len(str(k["text"]).strip()))), str(k["text"]))
                for k, b, sonraki in zip(kelimeler, baslar, baslar[1:] + [son])
            )
            parcalar = tuple(h for p in parcalar for h in _harflere_bol(*p))
        else:
            parcalar = _tahmin(bas, son if son > bas else float("inf"), str(s["text"]))
        satirlar.append(Satir(bas, "".join(p[2] for p in parcalar).strip(), parcalar))
        onceki_son = son if son > bas else None
    return satirlar


def _harflere_bol(bas, son, metin):
    """Boşluksuz yazılan dillerde "kelime" bütün satır olabiliyor; harf harf ilerlesin ve alt satıra geçebilsin."""
    if not re.search(r"[\u3040-\u30ff\u3400-\u9fff]", metin):
        return [(bas, son, metin)]
    adim = (son - bas) / len(metin)
    return [(bas + n * adim, bas + (n + 1) * adim, h) for n, h in enumerate(metin)]


def dolgu(satir, konum):
    """(kelime no, o kelimenin 0-1 arası söylenen kısmı). İlk kelimeden önce (-1, 0)."""
    no = bisect_right(satir.kelimeler, konum, key=lambda k: k[0]) - 1
    if no < 0:
        return -1, 0.0
    bas, son, _ = satir.kelimeler[no]
    return no, min(1.0, (konum - bas) / (son - bas)) if son > bas else 1.0


def satir_no(satirlar, konum):
    """`konum` saniyesinde söylenen satır; ilk satırdan önce -1."""
    return bisect_right(satirlar, konum, key=lambda s: s[0]) - 1


def _sade(metin):
    metin = unicodedata.normalize("NFKD", metin.casefold().replace("ı", "i"))
    return re.sub(r"[\W_]+", "", "".join(h for h in metin if not unicodedata.combining(h)))


def _temiz(ad):
    sade = re.sub(r"[\(\[].*?[\)\]]", " ", ad)
    sade = _FAZLALIK.sub("", sade)
    return " ".join(sade.split()).strip(" -–|") or ad


def adaylar(ad, sanatci):
    """Aranacak (sanatçı, ad) çiftleri. YouTube videolarında sanatçı çoğu zaman başlıktadır."""
    ilk = re.split(r",| & | feat\.? | ft\.? ", sanatci, flags=re.I)[0].strip()
    ciftler = [(ilk, _temiz(ad))]
    parcalar = re.split(r"\s[-–|]\s", ad, maxsplit=1)
    if len(parcalar) == 2:
        ciftler.insert(0, (parcalar[0].strip(), _temiz(parcalar[1])))
    return list(dict.fromkeys(c for c in ciftler if all(c)))


def sec(kayitlar, sanatci, ad, sure):
    """Arama sonuçlarından aynı şarkıyı seçer; önce kelime zamanlı, sonra süresi yakın olan."""
    uygun = []
    for k in kayitlar:
        if not k.get("syncedLyrics"):
            continue
        s1, s2 = _sade(sanatci), _sade(k.get("artistName") or "")
        a1, a2 = _sade(_temiz(ad)), _sade(_temiz(k.get("trackName") or ""))
        if not (s1 and s2 and (s1 in s2 or s2 in s1)) or not a1 or a1 != a2:
            continue
        fark = abs((k.get("duration") or 0) - sure) if sure else 0
        if fark <= SURE_PAYI:
            uygun.append((not k.get("hasWordSync"), fark, k))
    return min(uygun, key=lambda u: u[:2])[2] if uygun else None


def _iste(yol, **sorgu):
    istek = urllib.request.Request(
        ADRES + yol + "?" + urllib.parse.urlencode(sorgu), headers={"User-Agent": "micup-muzik/1.0"}
    )
    try:
        with urllib.request.urlopen(istek, timeout=10) as yanit:
            return json.load(yanit)
    except urllib.error.HTTPError as hata:
        if hata.code == 404:
            return None
        raise


def getir(ad, sanatci, sure):
    """Şarkının eşzamanlı sözleri; yoksa boş liste. Ağ hatasını yükseltir."""
    for s, a in adaylar(ad, sanatci):
        if kayit := sec(_iste("search", track_name=a, artist_name=s) or [], s, a, sure):
            if kayit.get("hasWordSync"):
                try:
                    if satirlar := kelimeli_ayristir(kayit.get("lyricsfile")):
                        return satirlar
                except (yaml.YAMLError, KeyError, TypeError, AttributeError):
                    pass  # dosya bozuksa satır zamanları yine iş görür
            return ayristir(kayit["syncedLyrics"])
    return []
