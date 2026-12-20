"""Eğlencelik kahve falı, tarot ve yazı tura."""

import random

KAHVE = {
    "Kuş": "Beklediğin haber yolda. Telefonunu sessizde unutma.",
    "Yol": "Önünde yeni bir yol açılıyor. Bir gezi de olabilir, yeni bir başlangıç da.",
    "Balık": "Kısmetin bol görünüyor. Küçük bir kazanç yüzünü güldürecek.",
    "Kalp": "Gönül işlerinde hareket var. Biri seni sandığından çok düşünüyor.",
    "Yılan": "Yüzüne gülüp arkandan konuşan biri var. Sırrını herkese açma.",
    "Anahtar": "Uzun zamandır kapalı duran bir kapının anahtarı eline geçiyor.",
    "Dağ": "Gözünde büyüttüğün bir iş var. Başlayınca o kadar yüksek olmadığını göreceksin.",
    "Ağaç": "Köklerin sağlam. Ailenden biri sana arka çıkacak.",
    "Göz": "Üzerinde biraz göz var. Bu aralar güzel haberini hemen yayma.",
    "At": "Muradın hızlı geliyor. Fırsat kapıya gelince düşünmeye çok vakit harcama.",
    "Köprü": "Küs kaldığın biriyle arana köprü kuruluyor. İlk adım küçük bir mesaj.",
    "Yıldız": "Dileğin parlak çıktı. Vazgeçmek üzere olduğun şeye bir şans daha ver.",
    "Kapı": "Evine ya da odana beklenmedik bir misafir geliyor.",
    "Gemi": "Uzaktan gelecek bir kişi ya da paket var.",
    "Çiçek": "Yakında seni sevindirecek bir iltifat ya da hediye alacaksın.",
    "Bulut": "Kafan biraz karışık. İki gün sonra her şey daha açık görünecek.",
    "Kedi": "Nazlı biri aklını kurcalıyor. Üstüne gitme, kendisi gelecek.",
    "Yüzük": "Verilen bir söz var. Ya sen tutacaksın ya sana tutulacak.",
    "Aslan": "Güçlü bir dostun var. Lafı geçen biri senin için konuşacak.",
    "Merdiven": "Basamak basamak yükseliyorsun. Acele eden değil, sabreden kazanıyor.",
}
_KAPANIS = (
    "Fincanın dibi temiz, için rahat olsun.", "Üç vakte kadar belli olur: üç gün, üç hafta ya da üç ay.",
    "Tabağa bir damla düştü, dileğin kabul.", "Neyse halin çıksın falin.", "Fincan tabağa yapıştı; bu fal çıkar.",
)

# kart: (düz, ters)
TAROT = {
    "Deli": ("Yeni bir maceraya hazırsın, adımı at.", "Biraz düşünmeden atlıyorsun, önce yere bak."),
    "Büyücü": ("Elindekiler yeter, başla.", "Yeteneğini boşa harcıyorsun."),
    "Azize": ("Sezgin doğru söylüyor, dinle.", "Senden saklanan bir şey var."),
    "İmparatoriçe": ("Bereketli, keyifli bir dönem.", "Herkese yetişirken kendini unuttun."),
    "İmparator": ("Düzeni sen kuruyorsun, sözün geçiyor.", "İnadı bırak, kontrol elinden kaçmaz."),
    "Aziz": ("Tecrübeli birinin öğüdü işe yarar.", "Kuralı sorgulamanın zamanı."),
    "Aşıklar": ("Gönlün ve aklın aynı yerde.", "Kararsızlık ikinizi de yoruyor."),
    "Savaş Arabası": ("Hedefe kilitlen, kazanıyorsun.", "İki yöne birden çekiyorsun."),
    "Güç": ("Sakin kalan sen olursan kazanan da sen olursun.", "Kendine haksızlık ediyorsun."),
    "Ermiş": ("Biraz yalnız kalmak iyi gelecek.", "Kabuğuna fazla çekildin, birini ara."),
    "Kader Çarkı": ("Şans senden yana dönüyor.", "Aynı hatanın etrafında dönüyorsun."),
    "Adalet": ("Hak ettiğin karşına çıkıyor.", "Bir konuda dürüst olma sırası sende."),
    "Asılan Adam": ("Bekle ve başka açıdan bak.", "Boşuna bekliyorsun, harekete geç."),
    "Ölüm": ("Korkma: eski bir şey bitiyor, yenisi başlıyor.", "Bitmiş bir şeyi bırakamıyorsun."),
    "Denge": ("Orta yolu buldun, bozma.", "Bir şeyin dozunu kaçırdın."),
    "Şeytan": ("Canının çektiği şey seni yönetiyor.", "Bir alışkanlığın zincirini kırıyorsun."),
    "Yıkılan Kule": ("Ani bir değişiklik ortalığı temizleyecek.", "Küçük çatlağı büyümeden onar."),
    "Yıldız": ("Umut var, dileğin duyuldu.", "Umudunu biraz dinlendir, yeniden parlar."),
    "Ay": ("Her şey göründüğü gibi değil.", "Sis dağılıyor, gerçek ortaya çıkıyor."),
    "Güneş": ("Güzel haber, bol kahkaha.", "Keyif var ama sen görmüyorsun."),
    "Mahkeme": ("Eski bir konu güzelce kapanıyor.", "Geçmişi kendine ceza yapma."),
    "Dünya": ("Başladığını tamamlıyorsun.", "Son bir adım kaldı, yarıda bırakma."),
}
_NOT = "-# Eğlencelik, ciddiye alma 🙂"


def bak(ad, tur="kahve", zar=random):
    if tur == "tarot":
        satirlar = []
        for zaman, kart in zip(("Geçmiş", "Şimdi", "Gelecek"), zar.sample(list(TAROT), 3)):
            ters = zar.random() < 0.35
            satirlar.append(f"**{zaman}: {kart}{' (ters)' if ters else ''}**\n{TAROT[kart][ters]}")
        return f"🃏 **{ad} için tarot**\n\n" + "\n\n".join(satirlar) + f"\n\n{_NOT}"
    satirlar = [
        f"**{yer} {sekil.lower().replace('i̇', 'i')} var.** {KAHVE[sekil]}"
        for yer, sekil in zip(("Fincanın ağzında", "Ortasında", "Dibinde"), zar.sample(list(KAHVE), 3))
    ]
    return f"☕ **{ad} için kahve falı**\n\n" + "\n".join(satirlar) + f"\n\n{zar.choice(_KAPANIS)}\n{_NOT}"


def yazi_tura(zar=random):
    return f"🪙 Para havada… **{zar.choice(('Yazı', 'Tura'))}!**"
