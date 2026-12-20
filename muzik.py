"""Şarkı bulma, benzer şarkılar ve sesi indirirken çözme. Micup'tan bağımsızdır."""

import json
import logging
import re
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

import av
import yt_dlp
from ytmusicapi import YTMusic

import sozler

log = logging.getLogger("micup.muzik")

ORNEKLEME = 48000
KARE = 960  # 20 ms
EN_UZUN_SN = 2 * 60 * 60
PARCA = 2 * 1024 * 1024

_yt = None
_yt_kilit = threading.Lock()


class MuzikHatasi(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek hata."""


@dataclass
class Sarki:
    id: str
    ad: str
    sanatci: str
    sure: int = 0
    isteyen: str = ""  # boşsa benzer şarkılardan gelmiştir
    kapak: str = ""
    hazirlik: object = field(default=None, repr=False, compare=False)
    ekran: object = field(default=None, repr=False, compare=False)  # (kapak, sözler) getiren görev

    def __str__(self):
        return f"{self.sanatci} - {self.ad}" if self.sanatci else self.ad


def _ytmusic():
    global _yt
    with _yt_kilit:
        if _yt is None:
            _yt = YTMusic()
        return _yt


def _saniye(metin):
    toplam = 0
    for parca in (metin or "0").split(":"):
        toplam = toplam * 60 + int(parca)
    return toplam


def sure_coz(metin, simdi=0):
    """"1:30" ya da "90" saniyeye, "+15" / "-15" şimdiki yere göre saniyeye çevrilir."""
    eslesme = re.fullmatch(r"([+-]?)((?:\d{1,3}:){0,2}\d{1,5})", metin.strip())
    if not eslesme:
        raise MuzikHatasi("Süreyi `1:30`, `90`, `+15` ya da `-15` gibi yaz.")
    sn = _saniye(eslesme[2])
    return max(0, simdi + (-sn if eslesme[1] == "-" else sn)) if eslesme[1] else sn


def _kapak(resimler):
    """En büyük kapağın adresi; YouTube Music küçük verse de aynı adresten büyüğü istenebiliyor."""
    if not resimler:
        return ""
    adres = max(resimler, key=lambda r: r.get("width") or 0)["url"]
    return re.sub(r"=w\d+-h\d+", "=w544-h544", adres) if "googleusercontent.com" in adres else adres


def _sarki(kayit):
    sanatcilar = ", ".join(s["name"] for s in kayit.get("artists") or [] if s.get("name"))
    return Sarki(
        kayit["videoId"],
        kayit["title"],
        sanatcilar,
        _saniye(kayit.get("duration") or kayit.get("length")),
        kapak=_kapak(kayit.get("thumbnails") or kayit.get("thumbnail")),
    )


def _ara(sorgu):
    for tur in ("songs", "videos"):
        for kayit in _ytmusic().search(sorgu, filter=tur, limit=5):
            if kayit.get("videoId"):
                return _sarki(kayit)
    raise MuzikHatasi(f"“{sorgu}” için bir şey bulamadım.")


def _youtube_id(url):
    if url.hostname == "youtu.be":
        aday = url.path.strip("/").split("/")[0]
    elif url.path == "/watch":
        aday = urllib.parse.parse_qs(url.query).get("v", [""])[0]
    else:
        eslesme = re.match(r"/(?:shorts|live|embed)/([^/]+)", url.path)
        aday = eslesme[1] if eslesme else ""
    if not re.fullmatch(r"[\w-]{11}", aday):
        raise MuzikHatasi("Bu linkte tek bir şarkı yok. Liste değil, şarkı linki at.")
    return aday


def _apple(url):
    kimlik = urllib.parse.parse_qs(url.query).get("i", [""])[0]
    if not kimlik and "/song/" in url.path:
        kimlik = url.path.rstrip("/").split("/")[-1]
    if not kimlik.isdigit():
        raise MuzikHatasi("Bu Apple Music linki bir şarkıya ait değil. Albüm değil, şarkı linki at.")
    ulke = url.path.strip("/").split("/")[0]
    ulke = ulke if re.fullmatch(r"[a-z]{2}", ulke) else "us"
    adres = f"https://itunes.apple.com/lookup?id={kimlik}&country={ulke}"
    with urllib.request.urlopen(adres, timeout=10) as yanit:
        sonuc = json.load(yanit)["results"]
    if not sonuc:
        raise MuzikHatasi("Apple Music bu şarkıyı tanımadı.")
    return f"{sonuc[0]['artistName']} {sonuc[0]['trackName']}"


def bul(istek):
    """Şarkı adı, YouTube / YouTube Music linki ya da Apple Music linkinden şarkı bulur."""
    istek = istek.strip().strip("<>")
    if not re.match(r"https?://", istek, re.I):
        if not istek:
            raise MuzikHatasi("Şarkı adı ya da link yaz.")
        return _ara(istek)

    url = urllib.parse.urlsplit(istek)
    alan = (url.hostname or "").lower()
    if alan == "music.apple.com":
        return _ara(_apple(url))
    if alan == "youtu.be" or alan == "youtube.com" or alan.endswith(".youtube.com"):
        kimlik = _youtube_id(url)
        bilgi = _ytmusic().get_song(kimlik).get("videoDetails")
        if not bilgi:
            raise MuzikHatasi("Bu video açılamıyor (silinmiş ya da gizli olabilir).")
        if bilgi.get("isLive"):
            raise MuzikHatasi("Canlı yayın çalamıyorum.")
        sanatci = re.sub(r" - Topic$", "", bilgi.get("author", ""))
        kapak = _kapak((bilgi.get("thumbnail") or {}).get("thumbnails"))
        return Sarki(kimlik, bilgi["title"], sanatci, int(bilgi.get("lengthSeconds") or 0), kapak=kapak)
    raise MuzikHatasi("Sadece YouTube, YouTube Music ve Apple Music linkleri çalışıyor.")


def _sade(ad):
    ad = re.sub(r"[\(\[].*?[\)\]]", "", ad.casefold())
    return re.sub(r"\W+", "", ad)


def benzerler(sarki, calinanlar):
    """YouTube Music radyosundan, daha önce çalınmamış benzer şarkılar."""
    idler = {s.id for s in calinanlar}
    adlar = {_sade(s.ad) for s in calinanlar}
    sonuc = []
    for kayit in _ytmusic().get_watch_playlist(sarki.id, radio=True, limit=40)["tracks"]:
        if not kayit.get("videoId"):
            continue
        aday = _sarki(kayit)
        if aday.id in idler or _sade(aday.ad) in adlar or aday.sure > 15 * 60:
            continue
        idler.add(aday.id)
        adlar.add(_sade(aday.ad))
        sonuc.append(aday)
    return sonuc


def ekran_bilgisi(sarki):
    """(kapak resmi, sözler). Biri bulunamazsa diğeri yine gelir; ikisi de şart değil."""
    kapak, satirlar = None, []
    try:
        adres = sarki.kapak or f"https://i.ytimg.com/vi/{sarki.id}/hqdefault.jpg"
        with urllib.request.urlopen(adres, timeout=10) as yanit:
            kapak = yanit.read(5 * 1024 * 1024)
    except (OSError, ValueError) as hata:
        log.info("%s kapağı alınamadı: %s", sarki, hata)
    try:
        satirlar = sozler.getir(sarki.ad, sarki.sanatci, sarki.sure)
        log.info("%s: %s", sarki, f"{len(satirlar)} satır söz" if satirlar else "eşzamanlı söz yok")
    except Exception as hata:  # sözler süs; hiçbir hatası çalmayı etkilemesin
        log.info("%s sözleri alınamadı: %s", sarki, hata)
    return kapak, satirlar


class Indirme:
    """Arka planda inen ses. PyAV'a dosya gibi görünür; veri gelmediyse bekletir."""

    def __init__(self, adresler, basliklar):
        self._adresler = adresler
        self._basliklar = basliklar
        self._veri = bytearray()
        self._toplam = None
        self._hata = None
        self._kapali = False
        self._konum = 0
        self._kosul = threading.Condition()
        threading.Thread(target=self._indir, daemon=True).start()

    def _indir(self):
        deneme = 0
        while not self._kapali and (self._toplam is None or len(self._veri) < self._toplam):
            bas = len(self._veri)
            adres = self._adresler[deneme % len(self._adresler)]
            istek = urllib.request.Request(
                adres, headers={**self._basliklar, "Range": f"bytes={bas}-{bas + PARCA - 1}"}
            )
            try:
                with urllib.request.urlopen(istek, timeout=10) as yanit:
                    aralik = yanit.headers.get("Content-Range", "")
                    if yanit.status != 206 or "/" not in aralik:
                        raise OSError(f"beklenmeyen yanıt: {yanit.status}")
                    self._toplam = int(aralik.rsplit("/", 1)[1])
                    while not self._kapali and (blok := yanit.read(64 * 1024)):
                        with self._kosul:
                            self._veri += blok
                            self._kosul.notify_all()
                if len(self._veri) == bas:
                    raise OSError("boş yanıt")
                # Çalışan sunucuyu başa al ki sonraki parçalar doğrudan ona gitsin.
                self._adresler.remove(adres)
                self._adresler.insert(0, adres)
                deneme = 0
            except (OSError, ValueError) as hata:
                deneme += 1
                if deneme % len(self._adresler) == 0:
                    time.sleep(0.5)
                if deneme >= 3 * len(self._adresler):
                    with self._kosul:
                        self._hata = hata
                        self._kosul.notify_all()
                    return

    def _bekle(self, son):
        """`son` konumuna kadar veri gelene ya da indirme bitene kadar bekler."""
        with self._kosul:
            while len(self._veri) < son and not self._kapali:
                if self._toplam is not None and len(self._veri) >= self._toplam:
                    return
                if self._hata:
                    raise OSError(f"ses indirilemedi: {self._hata}")
                self._kosul.wait(1)

    def read(self, adet=-1):
        self._bekle(self._konum + adet if adet >= 0 else float("inf"))
        with self._kosul:
            if self._kapali:
                return b""
            son = self._konum + adet if adet >= 0 else len(self._veri)
            blok = bytes(self._veri[self._konum : son])
            self._konum += len(blok)
            return blok

    def seek(self, konum, nereden=0):
        if nereden == 1:
            konum += self._konum
        elif nereden == 2:
            self._bekle(1)
            konum += self._toplam or 0
        self._konum = max(0, konum)
        return self._konum

    def tell(self):
        return self._konum

    def seekable(self):
        return True

    def readable(self):
        return True

    def kapat(self):
        with self._kosul:
            self._kapali = True
            self._kosul.notify_all()


def _yedekli(adres):
    """YouTube'un linkte bildirdiği yedek sunucuları da listeye ekler.

    GoodbyeDPI gibi araçlar servis sağlayıcıdaki yakın sunucuya bağlantıyı
    bozabiliyor; yedek sunucu o durumda da çalışıyor.
    """
    url = urllib.parse.urlsplit(adres)
    sorgu = urllib.parse.parse_qs(url.query)
    adresler = [adres]
    no = sorgu.get("fvip", ["1"])[0]
    for sunucu in sorgu.get("mn", [""])[0].split(",")[1:]:
        for n in dict.fromkeys((no, "1", "2")):
            adresler.append(url._replace(netloc=f"rr{n}---{sunucu}.googlevideo.com").geturl())
    return adresler


def indirmeye_basla(sarki):
    """Ses adresini çözer ve indirmeyi başlatır."""
    if sarki.sure > EN_UZUN_SN:
        raise MuzikHatasi("2 saatten uzun şeyleri çalamıyorum.")
    ayar = {
        "format": "bestaudio[protocol^=http]/best[protocol^=http]",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 10,
        "js_runtimes": {"node": {}, "deno": {}},
    }
    try:
        with yt_dlp.YoutubeDL(ayar) as ydl:
            bilgi = ydl.extract_info(f"https://www.youtube.com/watch?v={sarki.id}", download=False)
    except yt_dlp.utils.DownloadError as hata:
        raise MuzikHatasi(f"YouTube “{sarki}” için ses vermedi.") from hata
    return Indirme(_yedekli(bilgi["url"]), bilgi["http_headers"])


def pcm(indirme, bas=0):
    """`bas` saniyesinden başlayarak 20 ms'lik, 48 kHz stereo s16 kareler üretir."""
    cevirici = av.AudioResampler(format="s16", layout="stereo", rate=ORNEKLEME, frame_size=KARE)
    boy = KARE * 4
    indirme.seek(0)  # sarınca aynı veri baştan açılıyor
    with av.open(indirme) as kap:
        if bas:
            kap.seek(int(bas * av.time_base))
        for kare in kap.decode(audio=0):
            # Sarma en yakın önceki pakete gider; aradaki fark sözleri kaydırmasın.
            if bas and kare.time is not None and kare.time + kare.samples / kare.sample_rate <= bas:
                continue
            for parca in cevirici.resample(kare):
                yield bytes(parca.planes[0])[:boy]
