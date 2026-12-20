"""“Lavuk, şarkıyı geç” gibi / istemeyen komutlar. Yazılan da söylenen de aynı yoldan geçer."""

import asyncio
import random
import re
from types import SimpleNamespace

import burc
import fal
import muzik
import oyunlar
from ekran import sure_yaz
from panel import aktif_calar, liste_metni

# "çal" sesli komutta çoğu zaman "çağır / çağılır / çağırdı" diye duyuluyor.
CAL = re.compile(r"çal|çalar|çalsana|çağır\w*|çağıl\w*|aç|açar|açsana|oynat")
LAVUK = re.compile(r"lavu[kgğq]|labuk|lavık")  # son ikisi ses tanımanın yanlış duyduğu hâller
_SESLI = ("müzik", "bot", "heybot")

# Anlamı değiştirmeyen kelimeler; "lavuk hadi şu şarkıyı geçer misin" de "geç" olsun.
_DOLGU = set("lütfen hadi haydi hemen şimdi artık bana bize bi bir şu bu şunu bunu an ya abi kanka kanki hocam kral "
             "misin mısın musun müsün bakalım da de şarkıyı müziği parçayı".split())
_SAYILAR = {"beş": 5, "on": 10, "onbeş": 15, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yüz": 100}

_KALIPLAR = [
    (re.compile(k), sonuc)
    for k, sonuc in (
        (r"(.* )?(yardım|yardim|komut\w*)( .*)?|ne(ler)? yap(abil)?\w*", ("yardım", "")),
        (r"geç|geçer|geçsene|geçelim|atla|değiştir\w*|(sonraki|sıradaki)( şarkı\w*)?( geç| çal)?", ("geç", "")),
        (r"önceki( şarkı\w*)?( (dön|geç|çal|aç))?|geri dön", ("önceki", "")),
        (r"(şarkı )?baştan( (al|çal|başlat))?|başa (al|sar|dön)", ("sar", "0")),
        (r"dur|durdur\w*|duraklat\w*|sus", ("duraklat", "")),
        (r"devam( et\w*)?|müziğe devam et|başlat", ("devam", "")),
        (r"çık|kapat|git|kanaldan çık", ("çık", "")),
        (r"ekran\w* aç", ("ekran", "aç")),
        (r"ekran\w* kapat", ("ekran", "kapat")),
        (r"(liste|kuyruk|sıra)\w*( ne(ler)?)?( var)?( göster)?", ("liste", "")),
        (r"ne çalıyor\w*|hangi şarkı( \w+)?|şarkı(nın adı)? ne\w*|çalan( şarkı)? ne\w*|kim söylüyor", ("ne çalıyor", "")),
        (r"taş kağıt makas( \w+)?|tkm", ("oyun", "tkm")),
        (r"paraşüt\w*( \w+)?", ("oyun", "parasut")),
        (r"replik\w*( \w+)?", ("oyun", "replik")),
        (r"zar(ı|lar|ları)?( at\w*)?( oyna\w*)?", ("oyun", "zar")),
        (r"yazı (mı )?tura( mı)?( at\w*)?", ("yazı tura", "")),
        (r"tarot\w*( fal\w*)?( (bak|aç)\w*)?", ("fal", "tarot")),
        (r"(kahve )?fal(ı|ım|ıma|ımı|ımıza)?( (bak|aç)\w*)?", ("fal", "kahve")),
        (r"oyun\w*( \w+)?", ("oyunlar", "")),
        (r"sıralama\w*( \w+)?|puan\w*( \w+)?", ("sıralama", "")),
        (r"selam\w*|merhaba|sa|hey|naber|nbr|nasılsın|ne haber|günaydın|iyi geceler", ("selam", "")),
        (r"teşekkür\w*( ederim)?|sağ ?ol|eyvallah|helal( olsun)?|aferin|adamsın", ("teşekkür", "")),
    )
]


def komut_ayikla(metin, sesli=False, uyandi=False):
    """("çal", "tarkan kuzu kuzu") gibi bir çift; bota seslenilmediyse None, anlaşılmadıysa ("?", "").

    Seslenme cümlenin en başında olmalı. "müzik ..." ve "bot ..." yalnız seste geçer; yazıda sıradan
    cümleler de öyle başlayabiliyor. `uyandi`: bot etiketlendi, ad aranmaz.
    """
    metin = metin.replace("İ", "i").replace("I", "ı").lower()
    metin = re.sub(r"['’](?:\w{1,4})\b", "", metin)  # Tarkan'dan -> Tarkan
    kelimeler = re.findall(r"\w+", metin)
    if not uyandi:
        if len(kelimeler) > 1 and kelimeler[0] in ("hey", "ey"):
            kelimeler = kelimeler[1:]
        if not kelimeler or not (LAVUK.fullmatch(kelimeler[0]) or sesli and kelimeler[0] in _SESLI):
            return None
        kelimeler = kelimeler[1:]
    if not kelimeler:
        return "efendim", ""

    sade = [k for k in kelimeler if k not in _DOLGU] or kelimeler
    if ozel := _sayili(sade):
        return ozel
    cumle = " ".join(sade)
    caldir = CAL.fullmatch(kelimeler[0]) or CAL.fullmatch(sade[-1])
    for kalip, sonuc in _KALIPLAR:
        # "yardım et bana çal" bir şarkı isteğidir, yardım değil.
        if kalip.fullmatch(cumle) and not (caldir and sonuc[0] == "yardım"):
            return sonuc

    burclu = any(re.fullmatch(r"burç\w*|burcu[mn]\w*|yükselen\w*", k) for k in kelimeler)
    if not caldir and (burclu or re.search(r"\b(" + "|".join(burc.kucult(b[0]) for b in burc.BURCLAR) + r") burcu", cumle)):
        return "burç", " ".join(kelimeler)

    while kelimeler and kelimeler[-1] in ("misin", "mısın", "lütfen", "bana", "bize"):
        kelimeler.pop()
    while len(kelimeler) > 1 and kelimeler[0] in ("bana", "bize", "hadi", "lütfen"):
        kelimeler = kelimeler[1:]
    if kelimeler and CAL.fullmatch(kelimeler[0]):
        sorgu = kelimeler[1:]
    elif kelimeler and CAL.fullmatch(kelimeler[-1]):
        sorgu = kelimeler[:-1]
    else:
        return "?", ""
    sorgu = [k for k in sorgu if k not in ("şarkısını", "şarkısı", "şarkıyı", "bana", "bize")]
    return ("çal", " ".join(sorgu)) if sorgu else ("devam", "")


def _sayili(kelimeler):
    """Ses seviyesi ve ileri/geri sarma: "sesi 50 yap", "10 saniye ileri al"."""
    sayi = next((int(k) if k.isdigit() else _SAYILAR[k] for k in kelimeler if k.isdigit() or k in _SAYILAR), None)
    kalan = [k for k in kelimeler if not k.isdigit() and k not in _SAYILAR]
    if kalan and re.fullmatch(r"ses(i|ini)?", kalan[0]):
        if sayi is not None and set(kalan[1:]) <= {"yap", "yüzde", "olsun", "ayarla", "getir"}:
            return "ses", str(min(100, sayi))
        if len(kalan) == 2 and re.fullmatch(r"aç|artır|arttır|yükselt", kalan[1]):
            return "ses", f"+{sayi or 15}"
        if len(kalan) == 2 and re.fullmatch(r"kıs|azalt|düşür|alçalt", kalan[1]):
            return "ses", f"-{sayi or 15}"
    yon = next((k for k in kalan if re.fullmatch(r"(ileri|geri)(ye)?", k)), None)
    if yon and set(kalan) - {yon} <= {"saniye", "sn", "al", "sar", "git", "atla"}:
        return "sar", f"{'+' if yon.startswith('ileri') else '-'}{sayi or 10}"
    return None


def yardim_metni(bot):
    seslen = "Lavuk," if bot.yazi_okur else f"@{bot.user.name if bot.user else 'bot'}"
    return f"""🎶 **Müzik**
`/çal` şarkı adı ya da link · `/geç` · `/duraklat` (tekrar yazınca devam) · `/sar` 1:30, +15, -15
`/ses` 0-100 · `/kuyruk` sıradakiler · `/otomatik` benzerlerden devam · `/ekran` şarkı ekranı · `/çık`

🎮 **Oyunlar**
`/tkm` taş kağıt makas · `/paraşüt` · `/replik` · `/zar` · `/yazıtura` · `/sıralama` puan tablosu

🔮 **Burç ve fal**
`/burç` doğum tarihinden burcun, yükselenin ve bugünün yorumu · `/fal` kahve ya da tarot

💬 **/ yazmadan**
Sohbete yaz: `{seslen} Tarkan Kuzu Kuzu çal` · `{seslen} şarkıyı geç` · `{seslen} önceki şarkı` · `{seslen} dur`
`{seslen} devam et` · `{seslen} 10 saniye ileri al` · `{seslen} sesi kıs` · `{seslen} sesi 50 yap`
`{seslen} ne çalıyor` · `{seslen} listede ne var` · `{seslen} taş kağıt makas` · `{seslen} zar at`
`{seslen} fal bak` · `{seslen} koç burcu yorumu` · `{seslen} yardım`

🎤 **Konuşarak**
`/dinle` ile aç, sonra aynılarını söyle: “Lavuk, şarkıyı geç”. Kapatmak için tekrar `/dinle`."""


_EFENDIM = ("Efendim? “Lavuk yardım” yaz, neler yapabildiğimi sayayım.", "Buyur, dinliyorum. Ne çalalım?", "Emret!")
_SELAM = ("Selam! Ne çalayım?", "İyiyim, kulağım şarkıda. Sen nasılsın?", "Merhaba! Bir şarkı söyle, açayım.")
_TESEKKUR = ("Ne demek, her zaman 🎶", "Rica ederim!", "Eyvallah ✌️")

# Seste bunlar sessizce yapılır; sonuç zaten duyuluyor ve kumandada görünüyor.
SESSIZ = {"geç", "önceki", "duraklat", "devam", "sar", "ses", "çık", "selam", "teşekkür", "efendim", "?"}


async def uygula(bot, komut, sorgu, uye, kanal, calar=None):
    """Komutu yapar, söylenecek cevabı döndürür. calar verilirse (sesli komut) kişi zaten kanaldadır."""

    def al():
        return calar or aktif_calar(SimpleNamespace(client=bot, guild_id=kanal.guild.id, user=uye))

    if komut == "efendim":
        return random.choice(_EFENDIM)
    if komut == "selam":
        return random.choice(_SELAM)
    if komut == "teşekkür":
        return random.choice(_TESEKKUR)
    if komut == "yardım":
        return yardim_metni(bot)
    if komut == "sıralama":
        return oyunlar.puan_metni(kanal.guild.id)
    if komut == "oyunlar":
        return "🎮 Şunları oynatabilirim: taş kağıt makas, paraşüt, replik, zar. “Lavuk paraşüt” gibi yaz."
    if komut == "yazı tura":
        return fal.yazi_tura()
    if komut == "fal":
        return fal.bak(oyunlar.temiz(uye.display_name) if uye else "Sen", sorgu)
    if komut == "burç":
        yorum, hesap = await burc.yorumla(sorgu)
        return yorum + (f"\n-# {hesap}" if hesap else "")
    if komut == "çal":
        hedef = calar or await bot.calar_al(uye, kanal)
        return await bot.istek(hedef, sorgu, uye.display_name if uye else "sesli komut")
    if komut == "oyun":
        if uye is None:
            raise muzik.MuzikHatasi("Seni tanıyamadım, oyunu kumandadan aç.")
        oyunlar.ac(calar or await bot.calar_al(uye, kanal), kanal, uye, sorgu)
        return None

    if komut == "geç":
        al().gec()
        return "⏭️ Geçtim."
    if komut == "önceki":
        al().onceki()
        return "⏮️ Önceki şarkıya dönüyorum."
    if komut == "duraklat":
        al().duraklat()
        return "⏸️ Durdurdum. “Lavuk devam et” deyince sürdürürüm."
    if komut == "devam":
        al().devam()
        return "▶️ Devam."
    if komut == "liste":
        return liste_metni(al())
    if komut == "ne çalıyor":
        sarki = al().simdiki
        return f"🎶 **{sarki}** çalıyor." if sarki else "Şu an bir şey çalmıyor."
    if komut == "sar":
        return _sar(al(), sorgu)
    if komut == "ses":
        c = al()
        simdi = round(c.seviye * 100)
        yeni = max(0, min(100, simdi + int(sorgu) if sorgu[0] in "+-" else int(sorgu)))
        c.seviye = yeni / 100
        return f"🔊 Ses: %{yeni}"
    if komut == "ekran":
        c = al()
        if sorgu == "aç" and not c.ses.ekran_izni:
            raise muzik.MuzikHatasi("Bu kanalda **Yayın (ekran/kamera)** iznim yok.")
        await c.ses.ekrani_ayarla(sorgu == "aç")
        return "🖥️ Ekranı açtım." if sorgu == "aç" else "🖥️ Ekranı kapattım."
    if komut == "çık":
        # Seste disconnect dinleyiciyi (yani bu görevi) iptal eder; ayrı görevde çalışsın.
        asyncio.get_running_loop().create_task(al().ses.disconnect())
        return "👋 Görüşürüz."
    return "Onu anlamadım. “Lavuk yardım” yaz, neler yapabildiğimi sayayım."


def _sar(calar, sorgu):
    if not calar.simdiki:
        raise muzik.MuzikHatasi("Şu an çalan şarkı yok.")
    hedef = muzik.sure_coz(sorgu, calar.konum)
    if calar.simdiki.sure and hedef >= calar.simdiki.sure:
        calar.gec()
        return "⏭️ Şarkı bitti, geçtim."
    calar.sar(hedef)
    return f"⏩ {sure_yaz(hedef)}"
