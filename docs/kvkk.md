# KVKK ve veri akışı

İlke: aile kayıtları bu cihazda kalır. Dışarıya, yani fal.ai'a ve Wikipedia'ya maskelenmiş metin, temizlenmiş görsel ve açık ses gönderim onayıyla temizlenmiş ses gider.

> **Deploy senaryosu:** Yerelde/geliştirmede her şey yerel diskte durur. Demo deploy'unda (FastAPI Cloud) API makinesi geçicidir; kişi ve anı kayıtları replika restart'ında silinir, üretilen medya ise aşağıdaki R2 bölümünde anlatıldığı gibi Cloudflare R2'ye arşivlenir. Deploy'a yalnızca **sentetik/uydurma** veri girilir; gerçek kişi verisi girilmez.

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
| Pasaport / belge no | U1234567 | `[BELGE]` |
| Tam tarih | 03.04.1948 | `1948 yılı` |
| Doğum yılı | 1948 | 5 yıla yuvarlanır: `1945 civarı` |
| Sağlık bilgisi | Alzheimer, demans, kanser, "teşhis kondu" | `[SAĞLIK]` |

Jetonlar `memory.tokens` içinde yerelde saklanır. Arayüz gerçek isimleri sadece ekranda geri açar.

Gönderimden hemen önce `assert_clean` metni yeniden tarar. Bir isim ya da kalıp kaçmışsa çağrı yapılmaz ve hata verilir.

Görsel modeline giden İngilizce tariflerde jetonlar da kalmaz; "the main person", "an older woman" gibi nötr ifadelere çevrilir.

## Dosyalar (`app/privacy/media.py`)

Yerel YuNet modeli küçük, profilden ve kısmen örtülü yüzler için kullanılır. Modeller kurulmamışsa Haar çalışır. İki yöntem de bazı yüzleri kaçırabilir.

- **Fotoğraf:** yeniden kodlanır, böylece EXIF (GPS, cihaz, tarih) gider. Kenar uzunluğu en fazla 1280 piksele indirilir. Yüzler OpenCV ile yerelde bulunup bulanıklaştırılır. Görsel modeline yalnızca dönem ipuçlarını (giyim, mekân, renk) okuması söylenir.
- **Video:** yüklenmez. Üç kare ve ses izi yerelde ayrılır (paketli ffmpeg). Kareler fotoğraf gibi, ses de ses kaydı gibi işlenir.
- **Ses:** Kayıt başlatılıp durdurulur veya bir ses dosyası seçilir. “Yazıya dök” seçildiğinde ffmpeg meta verisini siler, gürültüyü azaltır ve seviyeyi dengeler. Çıktı mono 16 kHz PCM sestir. Yerel Whisper seçilirse ses cihazda kalır. Bulut seçeneği temizlenmiş sesi fal’a yüklemeden önce kayıtlı ses gönderim onayını kontrol eder. Her iki yolda da döküm yerelde maskelenir. Soruyu soran aile üyesinin kaydı anı kartına dahil edilmez.

## Dışarı giden her şey

Her çağrı `memory.egress` listesine yazılır: zaman, endpoint, amaç, gönderilen içeriğin özeti, dosya adları ve maliyet. Arayüzdeki **Dışarı giden veri** paneli bu listeyi gösterir.

## Medya arşivi (`app/core/objectstore.py`)

R2 değişkenleri (`R2_*`) doluysa üretilen medya Cloudflare R2'ye (S3 uyumlu) yüklenir; kayıtlardaki adres bucket'ın public CDN adresi olur. R2 kapalıysa hiçbir şey yüklenmez, her şey yerelde `/media` altında kalır.

**R2'ye gidenler** (yalnızca sentetik ya da temizlenmiş dosyalar):

- fal'ın ürettiği ham çıktılar (`*_ham`) ve rüya filtresi görselleri
- canlandırma videoları ve birleşik anı filmi
- anlatım sesi ve müzik
- `temiz_*` dosyaları: EXIF'i silinmiş, yüzü bulanıklaştırılmış fotoğraf/video kareleri ve ses kopyası

**R2'ye gitmeyenler:**

- ham `girdi_*` dosyaları (kişinin yüklediği orijinal foto/ses/video) — yerel scratch'te kalır
- kişi ve anı kayıtları (`persons/*.json`, `memories/*.json`) — maske jetonları da dahil
- `FAL_KEY` ve R2 anahtarları — sadece platform secrets'larında

Anahtar şeması `media/<memory_id>/<dosya adı>`dır. Her yükleme kural #2 gereği `memory.egress`'e yazılır (`endpoint=r2://<bucket>`, örn. amaç "medya arşivi", "Temizlenmiş fotoğraf arşivi") ve arayüz panelinde görünür. Bucket erişimi private'dır; public taraf yalnızca CDN okuma adresidir.

## Kayıt yedeği (`app/core/backup.py`)

Şifreleme anahtarı `BACKUP_KEY` (R2 anahtarından ayrı). Ayarlanmamışsa eski davranış sürer ve açılışta uyarı yazılır.


Deploy'da sunucu diski geçicidir. R2 açıksa kişi ve anı kayıtları her kayıtta **AES-GCM ile şifrelenip** `records/` altına yazılır; sunucu yeniden başlayınca geri yüklenir. Anahtar sunucudaki gizli R2 anahtarından türetilir ve hiçbir yere yazılmaz. Kova herkese açık olsa da bu dosyalar anahtarsız okunamaz. Yarım kalan işler açılışta "tekrar deneyin" hatasına çevrilir.

Tarayıcılar medyayı `*.r2.dev` yerine API üzerinden (`/api/r2/...`) alır, çünkü bazı ağlar (Türkiye'deki internet sağlayıcıları) `r2.dev`'i engelliyor.

## Erişim ve kötüye kullanım (`app/core/security.py`)

- Tüm `/api/*` uçları `X-Access-Key` ister. Anahtar sunucuda `ACCESS_KEY`; boşsa API 503 döner (açık kalmaz).
- `<img>`/`<audio>` başlık gönderemediği için medya (`/media/*`, `/api/r2/*`) `?k=` ile medya jetonu kabul eder.
  Jeton anahtardan HMAC ile türetilir; yalnız medya okur, API'yi açmaz.
- IP başına dakikalık sınır: genel `RATE_LIMIT_PER_MIN`, üretim uçları `EXPENSIVE_PER_MIN`, hatalı anahtar 10.
- `DAILY_BUDGET_USD`: bugün kaydedilen fal harcaması tavanı aşacaksa çağrı yapılmaz. Harcama anı kayıtlarındaki
  dışa veri kaydından hesaplanır; yeniden başlatma sıfırlamaz.
- Yükleme sınırları: fotoğraf 15 MB, ses 128 MB, video `MAX_VIDEO_MB`.
- Kayıt kimlikleri yalnız `[A-Za-z0-9_-]`; yazımlar geçici dosya + taşıma ile atomik.
- Her yanıtta `X-Request-ID`; erişim kaydı tek satır (yöntem, yol, durum, süre, ip, kimlik). Hata mesajındaki
  kimlikle sunucu kaydında aranır.
- Fotoğraflarda yüz bulanıklığı varsayılan açık (`likeness=False`); kişi kartında onay verilirse kapanır.

## Bilinen boşluklar

- **Canlıda yerel isim modeli (NER) kurulu değil.** FastAPI Cloud Hobby makinesinin belleği modele yetmiyor; canlıda yalnız kural tabanlı maskeleme çalışır. Kasaya girilmemiş adlar (komşu, öğretmen) yakalanmayabilir; aile, anlatıda geçen kişileri kasaya eklemeli.
- Erişim tek ortak anahtarla korunur; kişi bazlı hesap ve yetki yok. Anahtar sızarsa `ACCESS_KEY` değiştirilir.
- Yerel Türkçe kişi adı modeli kasada bulunmayan adları da tarar. Küçük harfle yazılmış, sıradan sözcük olarak da kullanılan adları kaçırabilir. Model kurulmamışsa kural tabanlı maskeleme çalışır. [Test sonuçları ve kurulum](maskeleme-testleri.md)
- Temizleme, sesteki kimlik bilgilerini veya ses izini anonimleştirmez. Bulut dökümüne izin verildiğinde sağlayıcı konuşmayı duyabilir.
- Haar cascade küçük ya da profil yüzleri kaçırabilir.
- R2'de silme politikası yok: silinen kayıtların medyası ve yedekleri birikir (temizlik kapsam dışı).
- Yerel kayıtlar şifresiz durur. Disk şifrelemesi ya da dosya düzeyinde şifreleme eklenmeli.
- fal tarafında saklama süresi hesabın varsayılanına bağlıdır. Üretim ortamında saklama ayarı ve veri işleme sözleşmesi gerekir.
