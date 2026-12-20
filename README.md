# Micup Müzik Botu

[Micup](https://micup.gg) ses kanalları için Türkçe müzik ve oyun botu.

**Geliştiren:** Abdullah Emin Dikyar

- YouTube, YouTube Music ve Apple Music linkinden ya da şarkı adından çalar
- Kanalda kapak, süre ve kelime kelime yanan şarkı sözlerini gösterir
- Sohbetteki butonlarla, yazarak ("lavuk şarkıyı geç") ya da konuşarak yönetilir
- Taş kağıt makas, paraşüt, replik ve zar oyunları, puan tablosu
- Burç ve yükselen yorumu, kahve falı, tarot

## Ekran görüntüleri

Görseller botun kendi çizimidir; şarkı ve oyuncular örnektir.

![Şarkı ekranı: kapak, süre ve kelime kelime yanan sözler](ekran-goruntuleri/sarki-ekrani.png)

| Taş kağıt makas | Paraşüt | Zar |
|---|---|---|
| ![Taş kağıt makas sonucu](ekran-goruntuleri/tas-kagit-makas.png) | ![Paraşütle inen oyuncular](ekran-goruntuleri/parasut.png) | ![Zar oyunu sonucu](ekran-goruntuleri/zar.png) |

## Kurulum

Gerekenler: Windows, Python 3.11+ ve Node.js.

1. Micup'ta **Ayarlar › Uygulamalar › Uygulama oluştur**. Verilen bot tokenını kopyala (bir kez gösterilir).
2. `.env.example` dosyasını `.env` adıyla kopyala, Not Defteri'yle aç, tokenı `MICUP_TOKEN=` yazısının hemen arkasına yapıştır, kaydet.
   Tokenı kimseyle paylaşma; `.env` dosyası `.gitignore` ile depo dışında tutulur.
3. Botu sunucuna ekle. `UYGULAMA_ID` yerine uygulamanın kimliğini yaz ve tarayıcıda aç:
   `https://micup.gg/oauth2/authorize?client_id=UYGULAMA_ID&scope=bot&permissions=3165696`
   (Kanalları görüntüle, Mesaj gönder, Bağlan, Konuş, Yayın, Bağlantı yerleştir)
   Yayın izni şarkı ekranı içindir; olmazsa bot yalnız ses çalar.
4. `baslat.bat`'a çift tıkla. Pencere açık kaldığı sürece bot çalışır.

## Komutlar

| Komut | Ne yapar |
|---|---|
| `/çal` | Şarkı adı, YouTube, YouTube Music ya da Apple Music linki |
| `/geç` | Sıradaki şarkı |
| `/duraklat` | Duraklatır, tekrar yazınca devam eder |
| `/sar` | `1:30` yazınca oraya, `+15` / `-15` yazınca ileri geri gider |
| `/ekran` | Kanaldaki şarkı ve söz ekranını açar/kapatır (başta açık) |
| `/ses` | Ses seviyesi, 0-100 |
| `/kuyruk` | Çalan ve sıradaki şarkılar |
| `/otomatik` | Benzer şarkılardan devam etmeyi açar/kapatır (başta açık) |
| `/dinle` | Sesli komutları açar/kapatır (başta kapalı) |
| `/çık` | Kanaldan çıkar |
| `/yardım` | Bütün komutları listeler |

## / yazmadan

Sohbete "lavuk şarkıyı geç", "lavuk Tarkan Kuzu Kuzu çal", "lavuk sesi kıs", "lavuk ne çalıyor", "lavuk yardım" gibi yaz.
Bunun için Micup'ta **Ayarlar › Uygulamalar › uygulaman › Ayrıcalıklı ağ geçidi niyetleri › Mesaj içeriği** açık olmalı;
açtıktan sonra botu yeniden başlat. Kapalıyken botu etiketleyerek aynı komutları verebilirsin.

`/dinle` açıkken aynılarını söyleyebilirsin: "Lavuk, şarkıyı geç". "Müzik" ve "Hey bot" da olur.

`/dinle` açıkken bot kanaldaki herkesin konuşmasını botun çalıştığı bilgisayarda yazıya çevirir, kaydetmez.
Kapalıyken kanalda "sağır" görünür ve kimsenin sesini almaz.

## Sohbetteki kumanda

Şarkı başlayınca sohbette butonlu bir kumanda çıkar: önceki, duraklat/devam, geç, 5 ve 10 saniye ileri/geri,
şarkı ekle ve liste. Butonları yalnız botla aynı ses kanalındakiler kullanabilir.

## Oyunlar

Kumandadaki **🎮 Oyunlar** butonundan ya da komutla açılır. Oyun ekranda görünür, bitince sözler geri gelir.

| Komut | Oyun |
|---|---|
| `/tkm` | Taş kağıt makas. Herkes gizlice seçer, kaybeden elenir. Tek kişiysen bota karşı oynarsın |
| `/paraşüt` | Herkes süzülür, bayrağa en yakın inen kazanır |
| `/replik` | Herkes aynı repliği sırayla mikrofona söyler. Puanın yarısı doğru söyleme, yarısı odanın yıldızları |
| `/zar` | Herkes iki zar atar, yüksek atan kazanır; beraberlikte yeniden atılır |
| `/yazıtura` | Yazı mı tura mı |
| `/sıralama` | Puan tablosu: birinci 3, ikinci 2, üçüncü 1 puan. Tek kişilik oyunlar sayılmaz |

Replikler `replikler.txt` dosyasında; kendi repliklerini ekleyebilirsin. Puanlar `puanlar.json` dosyasında durur.
Replikte yalnız sırası gelenin mikrofonu dinlenir; ses botun bilgisayarında yazıya çevrilir, kaydedilmez.

## Burç ve fal

`/burç` doğum tarihinden güneş ve ay burcunu, saatle şehri de yazarsan yükseleni hesaplar ve yorumlar.
Bugünün yorumu mynet.com'dan kısa bir alıntı ve bağlantıyla gelir. Yalnız burcunu da yazabilirsin: `/burç koç`.
Doğum bilgisi kaydedilmez; komutla sorunca yalnız sana görünür. Şehri bulmak için open-meteo.com'a yalnız şehir adı gider.
Sohbete "lavuk 15.03.1998 14:30 Sivas yükselenim ne" yazarsan mesajını herkes görür; bunun yerine komutu kullan.

`/fal` kahve falına ya da tarota bakar. Rastgeledir, eğlence içindir.

## Şarkı ekranı

Bot çalarken karosunda kapak, şarkı adı, sanatçı, süre, sıradaki şarkı ve akan sözler görünür.
Söylenen kelime soldan sağa yanar. Kelime zamanı olmayan şarkılarda bu tahminidir, biraz kayabilir.
Sözler lrclib.net'ten gelir; şarkının sözü orada yoksa ekran sözsüz çalışır.
Micup, birinin kamerası açıkken kanalı 25 kişiyle sınırlayabilir; botun ekranı da kamera sayılır. Daha kalabalıksanız `/ekran` ile kapat.

## Bir şey bozulursa

- **Şarkılar açılmıyor:** Botu kapatıp aç; `baslat.bat` her açılışta yt-dlp'yi günceller.
- **Sesli komut yavaş:** `.env` dosyasına `WHISPER_MODEL=base` satırını ekle. Daha hızlıdır, daha çok yanlış anlar.
- **Kurulumu sıfırlamak:** `%USERPROFILE%\.micup-muzik` klasörünü sil, `baslat.bat`'ı yeniden çalıştır.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `bot.py` | Giriş noktası ve `/` komutları |
| `ses.py` | Ses kanalı bağlantısı, çalma döngüsü, görüntü yayını |
| `muzik.py` | Şarkı bulma ve sesi çözme |
| `sozler.py`, `ekran.py` | Eşzamanlı sözler ve şarkı ekranı |
| `panel.py` | Sohbetteki butonlu kumanda |
| `sohbet.py`, `dinle.py` | Yazılı ve sesli "lavuk ..." komutları |
| `oyunlar.py`, `oyun_ekrani.py`, `puanlar.py` | Oyunlar, görüntüleri ve puanlar |
| `burc.py`, `fal.py` | Burç yorumu, fal ve yazı tura |

## Testler

Micup'a bağlanmaz, token istemez. Önce `baslat.bat` bir kez çalışmış olmalı:

```bat
set PYTHONUTF8=1
"%USERPROFILE%\.micup-muzik\Scripts\python.exe" -m unittest testler testler_oyun testler_sohbet
```
