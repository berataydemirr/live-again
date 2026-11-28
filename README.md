# Live Again

Demans yaşayan kişiler için **anı terapisi** (reminiscence therapy) aracı. Kişinin anlattığı bir anı; metin, fotoğraf, ses kaydı ya da video olarak girilir. Sistem bu anıyı rüyamsı görsellere ve kısa bir anı filmine çevirir.

Fotoğrafı hiç çekilmemiş anılar da görünür hale gelir. Görseller bilerek yumuşak, puslu ve belirsiz yüzlü tutulur, çünkü amaç hatırayı tetiklemek, onun yerine geçmek değil. Yaklaşım, Domestic Data Streamers ve Google Arts & Culture'ın [Synthetic Memories](https://www.syntheticmemories.net/) çalışmasından esinlenir.

fal.ai Generative Media Hackathon, Dev track.

## Nasıl çalışır

```
Görüşme ──► KVKK katmanı (yerelde) ──► Anı kartı ──► Web araştırması
(metin, foto,  isim → jeton, TC/tel/adres     sahne, dönem,    Wikipedia: yer + dönem
 ses, video)   maskelenir, yüz bulanık,       duyular, sorular
               EXIF silinir
                    │
                    ▼
4 ucuz taslak ──► seçim ──► sözlü düzeltme ──► canlandırma ──► anı filmi
FLUX.2 Flash      kişi      Nano Banana 2.1     H3 Max Turbo     anlatıcı + dönem müziği
+ rüya filtresi   seçer     "ceketi deriydi"    + MMAudio sesi   yerelde birleştirilir
```

1. **Görüşme:** Kolaylaştırıcı anıyı dinler, girer. Kart, bir sonraki görüşmede sorulacak duyusal soruları önerir.
2. **Anı kartı:** Parçalar tek sahnede birleşir: yer, yıl, kişiler, ışık, sesler, kokular, 1-3 an.
3. **Araştırma:** Yer ve dönem Wikipedia'dan araştırılır. Giyim, araç, mimari gibi dönem detayları görsele girer.
4. **Taslak → düzeltme:** Önce 4 ucuz taslak üretilir. Kişi birini seçer ve "babamın ceketi lacivertti" gibi düzeltmeler ister. Düzeltme aynı kompozisyon üzerinde yapılır.
5. **Film:** Seçilen kareler yavaş hareketle canlanır, ortam sesi eklenir. Sakin bir anlatıcı ve döneme uygun müzikle kısa bir film çıkar.

## KVKK

Hasta verisi bu makineden çıkmaz; dışarıya sadece maskelenmiş içerik gider.

| Veri | Ne olur |
|---|---|
| İsimler (kişi ve yakınlar) | Geri açılabilir jetonlara çevrilir: `[KİŞİ]`, `[BABASI]`. Gerçek isim sadece yerel ekranda görünür. |
| TC kimlik, telefon, e-posta, IBAN, adres, plaka | Maskelenir. Tam tarih yalnızca yıla indirilir. |
| Fotoğraf | EXIF (konum, cihaz) silinir, yüzler bulanıklaştırılır. Model sadece dönem ipuçlarını okur. |
| Video | Dışarı gönderilmez. Kareler ve ses yerelde ayrılır. |
| Ses kaydı | Yerel Whisper ile cihazda yazıya dökülür. Bulut dökümü için kişi kartında ses gönderimine onay gerekir. |
| Kayıtlar ve çıktılar | Yerel `apps/api/data/` klasöründe durur, buluta gitmez. |

Her gönderimden önce son bir tarama yapılır ve bir isim kaçmışsa gönderim durur. Gönderilen her şey arayüzdeki **Dışarı giden veri** panelinde görünür. Ayrıntılar için [`docs/kvkk.md`](docs/kvkk.md).

## Kurulum

Gerekenler: Node 22, [`uv`](https://docs.astral.sh/uv/), bir fal.ai anahtarı.

```powershell
npm ci
uv sync --project apps/api
Copy-Item apps/api/.env.example apps/api/.env      # FAL_KEY yaz
Copy-Item apps/web/.env.example apps/web/.env.local
npm run dev
```

Web arayüzü http://localhost:3000, API http://localhost:8000 adresinde açılır.

> Windows'ta repoyu kısa bir yola klonla (ör. `C:\code\live-again`). Çok uzun yollarda Next.js ve Python paketleri 260 karakter sınırına takılabilir.

### Yerel ses dökümünü kurma

1. API makinesinde [whisper.cpp](https://github.com/ggml-org/whisper.cpp) içindeki `whisper-cli` aracını kurun. Çok dilli [GGML base modelini](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base.bin) aynı makineye indirin.
2. `apps/api/.env` içinde `WHISPER_MODEL` değerini model dosyasının tam yoluna ayarlayın. Araç PATH içinde değilse `WHISPER_CLI` değerine çalıştırılabilir dosyanın yolunu yazın. API'yi yeniden başlatın.
3. HTTPS veya localhost üzerinden görüşmeyi açın. Her konuşma sırası için anlatıcıyı veya kolaylaştırıcıyı seçin, kaydı başlatıp durdurun ve **Yazıya dök** düğmesine basın. Ses gönderim onayı kapalıyken tarayıcı yerel döküm ister. Kurulum eksikse uygulama hatayı gösterir ve ses cihazda kalır.

## Maliyet

Bir anının tamamı (kart, araştırma, 4 taslak, 1 düzeltme, 1 video, film) yaklaşık **$0.55** tutar. Kullanılan modeller ve fiyatlar için [`docs/fal-models.md`](docs/fal-models.md).

## Repo

| Yol | Ne |
|---|---|
| `apps/api` | FastAPI. fal çağrıları, KVKK katmanı ve üretim zinciri burada. |
| `apps/web` | Next.js arayüzü. |
| `packages/ui` | Ortak arayüz bileşenleri. |
| `docs/` | Mimari, KVKK, model seçimleri. |

## Sınırlar

- Bu bir araştırma prototipidir, tıbbi cihaz değildir. Bir terapist ya da kolaylaştırıcı eşliğinde kullanılmak üzere tasarlanmıştır.
- Üretilen görseller **sentetik anı**dır, belge değildir. Arayüz bunu açıkça belirtmelidir.
- İsim maskeleme kişi kartındaki isimlere ve kalıplara dayanır. Karta girilmemiş bir isim yalnızca "Ayşe Teyze" gibi hitapla geçiyorsa yakalanır.
