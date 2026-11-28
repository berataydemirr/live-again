# KVKK ve veri akışı

İlke: hasta verisi bu makinede kalır. Dışarıya, yani fal.ai'a ve Wikipedia'ya maskelenmiş metin, temizlenmiş görsel ve açık ses gönderim onayıyla temizlenmiş ses gider.

## Kişi kasası

Kişi kartı (`apps/api/data/persons/*.json`) şunları tutar:

- ad soyad
- yakınların isimleri ve rolleri
- her zaman gizlenecek kelimeler
- onaylar

Bu dosya hiçbir zaman gönderilmez; maskeleme sözlüğü olarak kullanılır.

## Metin (`app/privacy/text.py`)

| Tür | Örnek | Dışarı giden |
|---|---|---|
| Kasadaki isim | Hüseyin, Mehmet'le | `[KİŞİ]`, `[BABASI]'le` |
| Hitapla geçen isim | Ayşe Teyze | `[İSİM-1] Teyze` |
| TC kimlik / 11 hane | 10000000146 | `[NUMARA]` |
| Telefon, e-posta, IBAN | 0532 123 45 67 | `[TELEFON]` ... |
| Adres | Bahariye Caddesi No: 12 | `[ADRES] [ADRES]` |
| Plaka | 34 ABC 123 | `[PLAKA]` |
| Tam tarih | 03.04.1948 | `1948 yılı` |
| Doğum yılı | 1948 | 5 yıla yuvarlanır: `1945 civarı` |

Jetonlar `memory.tokens` içinde yerelde saklanır. Arayüz gerçek isimleri sadece ekranda geri açar.

Gönderimden hemen önce `assert_clean` metni yeniden tarar. Bir isim ya da kalıp kaçmışsa çağrı yapılmaz ve hata verilir.

Görsel modeline giden İngilizce tariflerde jetonlar da kalmaz; "the main person", "an older woman" gibi nötr ifadelere çevrilir.

## Dosyalar (`app/privacy/media.py`)

- **Fotoğraf:** yeniden kodlanır, böylece EXIF (GPS, cihaz, tarih) gider. Kenar uzunluğu en fazla 1280 piksele indirilir. Yüzler OpenCV ile yerelde bulunup bulanıklaştırılır. Görsel modeline yalnızca dönem ipuçlarını (giyim, mekân, renk) okuması söylenir.
- **Video:** yüklenmez. Üç kare ve ses izi yerelde ayrılır (paketli ffmpeg). Kareler fotoğraf gibi, ses de ses kaydı gibi işlenir.
- **Ses:** Kayıt başlatılıp durdurulur veya bir ses dosyası seçilir. “Yazıya dök” seçildiğinde ffmpeg meta verisini siler, gürültüyü azaltır ve seviyeyi dengeler. Çıktı mono 16 kHz PCM sestir. Yerel Whisper seçilirse ses cihazda kalır. Bulut seçeneği temizlenmiş sesi fal’a yüklemeden önce kayıtlı ses gönderim onayını kontrol eder. Her iki yolda da döküm yerelde maskelenir. Kolaylaştırıcının soru kaydı anı kartına dahil edilmez.

## Dışarı giden her şey

Her çağrı `memory.egress` listesine yazılır: zaman, endpoint, amaç, gönderilen içeriğin özeti, dosya adları ve maliyet. Arayüzdeki **Dışarı giden veri** paneli bu listeyi gösterir.

## Bilinen boşluklar

- Kasaya girilmemiş ve hitapsız geçen bir isim ("Selim geldi") yakalanmaz. Yerel bir NER modeli eklenmeli.
- Temizleme, sesteki kimlik bilgilerini veya ses izini anonimleştirmez. Bulut dökümüne izin verildiğinde sağlayıcı konuşmayı duyabilir.
- Haar cascade küçük ya da profil yüzleri kaçırabilir.
- Yerel kayıtlar şifresiz durur. Disk şifrelemesi ya da dosya düzeyinde şifreleme eklenmeli.
- fal tarafında saklama süresi hesabın varsayılanına bağlıdır. Üretim ortamında saklama ayarı ve veri işleme sözleşmesi gerekir.
