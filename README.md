# Live Again

Aileler için **anı hatırlama** uygulaması. Anneanne, dede ya da annenizin anlattığı bir anıyı metin, fotoğraf, ses kaydı ya da video olarak girersiniz; uygulama onu rüyamsı görsellere ve kısa bir anı filmine çevirir. Birlikte bakıp konuşmak, hatırlamak ve aile hafızasını saklamak için.

Fotoğrafı hiç çekilmemiş anılar da görünür hale gelir. Görseller bilerek yumuşak, puslu ve belirsiz yüzlü tutulur, çünkü amaç hatırayı tetiklemek, onun yerine geçmek değil. Yaklaşım, Domestic Data Streamers ve Google Arts & Culture'ın [Synthetic Memories](https://www.syntheticmemories.net/) çalışmasından esinlenir.

fal.ai Generative Media Hackathon, Dev track.

## Nasıl çalışır

```
Sohbet  ──► KVKK katmanı (yerelde) ──► Anı kartı ──► Web araştırması
(metin, foto,  isim → jeton, TC/tel/adres     sahne, dönem,    Wikipedia: yer + dönem
 ses, video)   maskelenir, yüz bulanık,       duyular, sorular
               EXIF silinir
                    │
                    ▼
4 ucuz taslak ──► seçim ──► sözlü düzeltme ──► canlandırma ──► anı filmi
FLUX.2 Flash      aile      Nano Banana 2.1     H3 Max Turbo     anlatıcı + dönem müziği
+ rüya filtresi   seçer     "ceketi deriydi"    + MMAudio sesi   yerelde birleştirilir
```

1. **Sohbet:** Aile üyesi anıyı dinler ve girer. Kart, bir sonraki sohbette sorulacak duyusal soruları önerir ("O gün hava nasıldı?").
2. **Anı kartı:** Parçalar tek sahnede birleşir: yer, yıl, kişiler, ışık, sesler, kokular, 1-3 an. Film hazırlanmadan önce anlatımı ve her takip sorusunu Türkçe dinleyebilirsiniz. Oluşturulan ses anıyla birlikte yerelde saklanır ve tekrar dinlendiğinde yeniden üretilmez.
3. **Araştırma:** Yer ve dönem Wikipedia'dan araştırılır. Giyim, araç, mimari gibi dönem detayları görsele girer.
4. **Taslak → düzeltme:** Önce 4 ucuz taslak üretilir. Aile büyüğü birini seçer ve "babamın ceketi lacivertti" gibi düzeltmeler ister. Düzeltme aynı kompozisyon üzerinde yapılır.
5. **Film:** Seçilen kareler yavaş hareketle canlanır, ortam sesi eklenir. Sakin bir anlatıcı ve döneme uygun müzikle kısa bir film çıkar.

## KVKK

Aile kayıtları bu cihazdan çıkmaz; dışarıya sadece maskelenmiş içerik gider.

| Veri | Ne olur |
|---|---|
| İsimler (kişi ve yakınlar) | Geri açılabilir jetonlara çevrilir: `[KİŞİ]`, `[BABASI]`. Gerçek isim sadece yerel ekranda görünür. |
| TC kimlik, pasaport, telefon, e-posta, IBAN, adres, plaka | Maskelenir. Tam tarih yalnızca yıla indirilir. |
| Fotoğraf | EXIF (konum, cihaz) silinir, yüzler bulanıklaştırılır. Model sadece dönem ipuçlarını okur. |
| Video | Dışarı gönderilmez. Kareler ve ses yerelde ayrılır. |
| Ses kaydı | Yerel Whisper ile cihazda yazıya dökülür. Bulut dökümü için kişi kartında ses gönderimine onay gerekir. |
| Kayıtlar | Geliştirmede yerel `apps/api/data/` klasöründe durur. Demo deploy'unda replika diskinde durur, restart'ta silinir. |
| Üretilen medya | Sentetik çıktılar ve temizlenmiş dosyalar R2 değişkenleri doluysa Cloudflare R2'ye arşivlenir; R2 kapalıysa yerelde kalır. |

Her gönderimden önce son bir tarama yapılır ve bir isim kaçmışsa gönderim durur. Gönderilen her şey arayüzdeki **Dışarı giden veri** panelinde görünür. Ayrıntılar için [`docs/kvkk.md`](docs/kvkk.md).

## Kurulum

Gerekenler: Node 22, [`uv`](https://docs.astral.sh/uv/), bir fal.ai anahtarı.

```powershell
npm ci
uv sync --project apps/api
uv run --project apps/api python apps/api/scripts/setup_privacy_models.py
Copy-Item apps/api/.env.example apps/api/.env      # FAL_KEY yaz
Copy-Item apps/web/.env.example apps/web/.env.local
npm run dev
```

Web arayüzü http://localhost:3000, API http://localhost:8000 adresinde açılır.

> Windows'ta repoyu kısa bir yola klonla (ör. `C:\code\live-again`). Çok uzun yollarda Next.js ve Python paketleri 260 karakter sınırına takılabilir.

### Yerel ses dökümünü kurma

1. API makinesinde [whisper.cpp](https://github.com/ggml-org/whisper.cpp) içindeki `whisper-cli` aracını kurun. Çok dilli [GGML base modelini](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base.bin) aynı makineye indirin.
2. `apps/api/.env` içinde `WHISPER_MODEL` değerini model dosyasının tam yoluna ayarlayın. Araç PATH içinde değilse `WHISPER_CLI` değerine çalıştırılabilir dosyanın yolunu yazın. API'yi yeniden başlatın.
3. HTTPS veya localhost üzerinden görüşmeyi açın. Her konuşma sırası için anlatan aile büyüğünü veya soruyu soran aile üyesini seçin, kaydı başlatıp durdurun ve **Yazıya dök** düğmesine basın. Ses gönderim onayı kapalıyken tarayıcı yerel döküm ister. Kurulum eksikse uygulama hatayı gösterir ve ses cihazda kalır.

## Deploy

Demo deploy üç servis kullanır; hepsi ücretsiz katmanlarda, kart gerekmez:

```
Netlify (web) ──► FastAPI Cloud (API, Hobby) ──► fal.ai
     ▲                     │
     └── Cloudflare R2 ◄───┘  üretilen medya + temizlenmiş dosyalar (sentetik only)
```

| Parça | Servis | Kurulum |
|---|---|---|
| Web | Netlify (`netlify.toml` hazır) | Netlify UI'da GitHub reposunu bağla; env: `NEXT_PUBLIC_API_URL=https://<app>.fastapicloud.dev` |
| API | FastAPI Cloud Hobby | `apps/api` içinde `uv run fastapi deploy`; Root Directory `apps/api`, max replicas `1`; env: `FAL_KEY`, `CORS_ORIGINS=<netlify adresi>`, `R2_*`, `LOG_LEVEL=INFO` |
| Medya arşivi | Cloudflare R2 | Private bucket + public (`r2.dev`) erişim; API token değerleri FastAPI Cloud env'ine girilir (`R2_*`) |

CI/CD: Deploy'u platformlar kendisi yapar: FastAPI Cloud ve Netlify repoya doğrudan bağlıdır, main'e push'ta yayınlar. GitHub Actions yalnızca kontrolleri çalıştırır (`ci.yml` PR'larda, `deploy.yml` main'de). Netlify kredi tasarrufu için yalnızca commit mesajında `[deploy]` geçen push'ları derler (ör. `git commit -m "feat: ... [deploy]"`); ücretsiz plan sadece site sahibinin commit'lerini derler.

Ekip linkleri:

- Web: https://live-again.netlify.app
- API docs: https://live-again-main.fastapicloud.dev/docs

Kayıtlar R2'de şifreli yedeklenir ve sunucu yeniden başlayınca geri yüklenir; `keep-warm` iş akışı açık (API uyumasın diye 5 dakikada bir ping). bilinen kısıtlar için [`docs/architecture.md`](docs/architecture.md), veri akışı için [`docs/kvkk.md`](docs/kvkk.md). Uzun işler için `.github/workflows/keep-warm.yml` opsiyoneldir (repo değişkenleriyle açılır).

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

- Bir aile uygulamasıdır; sağlık ürünü değildir, tanı ya da tedavi iddiası taşımaz. Konumlandırma kararı ve gerekçesi: [`docs/mevzuat.md`](docs/mevzuat.md).
- Üretilen görseller **sentetik anı**dır, gerçek fotoğraf değildir. Arayüzde her görselde ve filmde "Sentetik anı" etiketi görünür.
- Yerel Türkçe model kurulduğunda kasaya girilmemiş adlar da taranır. Küçük harfle yazılmış veya başka bir anlamı olan adlar kaçabilir. [Maskeleme testleri](docs/maskeleme-testleri.md)
