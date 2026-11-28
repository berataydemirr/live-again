# Live Again

Aileler için **anı hatırlama** uygulaması. Aile büyüğünün anlattığı bir anıyı metin, fotoğraf, ses veya video olarak girersiniz; uygulama onu **bulut gökyüzü** içinde rüyamsı görsellere ve kısa bir anı filmine dönüştürür. Birlikte bakıp konuşmak, hatırlamak ve aile hafızasını saklamak için.

Fotoğrafı hiç çekilmemiş anılar da görünür hale gelir. Görseller bilerek yumuşak odaklı ve belirsiz yüzlü tutulur; amaç gerçek bir fotoğrafın yerine geçmek değil, hatırayı tetiklemektir.

- **Canlı Site:** https://live-again.netlify.app
- **API Docs:** https://live-again-main.fastapicloud.dev/docs

## Nasıl çalışır

```
1. Ekle                  KVKK (yerelde)              2. Görsel                    3. Film
Metin, fotoğraf,   ───►  İsimler jetonlanır,   ───►  Sahneye göre rüyamsı   ───►  Canlandırma (6 sn / 28 sn)
ses veya video           yüzler yumuşatılır,         tek görsel + sözlü           + ortam sesi + anlatıcı
                         EXIF silinir                düzeltme bulutları           + dönem müziği
```

1. **1. Ekle:** Metin, referans fotoğraf, ses kaydı (yerel Whisper veya onaylı bulut dökümü) ya da video eklenir. **Sahneyi hazırla** düğmesi girdilerden dönem, mekân ve anları çıkarır.
2. **2. Görsel:** Seçilen an için rüyamsı bir görsel üretilir (`Nano Banana 2.1`). Üretilen her görsel gökyüzünde ayrı bir bulutun üzerinde açılır; bulutları sürükleyebilir, çift tıklayıp tam ekran görebilir veya *"ceketi deriydi"* gibi sözlü notlarla yeni alt bulutlar oluşturabilirsiniz.
3. **3. Film:** Seçilen görsel `H3 Max Turbo` ile canlandırılır (`6 sn` klip veya `28 sn` çok açılı hikâye), ardından anlatıcı ve dönem müziğiyle tek bir anı filminde birleşir.

## KVKK ve gizlilik

Aile kayıtları yerelde kalır; dışarıya yalnızca maskelenmiş içerik gider.

| Veri | Ne olur |
|---|---|
| İsimler (kişi ve yakınlar) | Geri açılabilir jetonlara çevrilir (`[KİŞİ]`, `[BABASI]`). Gerçek adlar sadece yerel ekranda açılır. |
| TC kimlik, telefon, e-posta, IBAN, adres, plaka | Maskelenir; tam tarih yalnızca yıla indirilir. |
| Fotoğraf | EXIF (konum, cihaz) silinir; onay yoksa yüzler yerelde bulanıklaştırılır. |
| Video | Asla dışarı gönderilmez; kareler ve ses yerelde ayrılır. |
| Ses kaydı | Varsayılan olarak cihazda yerel Whisper ile yazıya dökülür; bulut dökümü için açık onay gerekir. |
| Üretilen medya ve yedek | Sentetik çıktılar R2 açıksa Cloudflare R2'ye arşivlenir; kayıtlar R2'de şifreli yedeklenir. |

Her dış çağrı öncesi `assert_clean` son taraması çalışır ve gönderilen tüm içerik arayüzdeki **Dışarı giden veri** panelinde şeffaf biçimde listelenir. Ayrıntılar için [`docs/kvkk.md`](docs/kvkk.md).

## Kurulum (yerel)

Gerekenler: Node 22+, [`uv`](https://docs.astral.sh/uv/) ve bir `fal.ai` anahtarı. Windows'ta 260 karakter sınırına takılmamak için repoyu kısa bir yola klonlayın (ör. `C:\code\live-again`).

```powershell
npm ci
uv sync --project apps/api
Copy-Item apps/api/.env.example apps/api/.env      # FAL_KEY ekle
Copy-Item apps/web/.env.example apps/web/.env.local
npm run dev
```

Web arayüzü `http://localhost:3000`, API `http://localhost:8000` adresinde açılır.

## Mimari ve deploy

- **Web (`apps/web`):** Next.js 16, Tailwind 4, shadcn. Netlify `main`'e `[deploy]` içeren push'larda derler.
- **API (`apps/api`):** FastAPI (Python 3.11+). FastAPI Cloud `main`'e her push'ta otomatik deploy eder.
- **Erişim:** tüm `/api` uçları ortak erişim anahtarı ister (`ACCESS_KEY`); site açılışta anahtarı sorar. Günlük harcama tavanı `DAILY_BUDGET_USD`. Ayrıntı: [docs/kvkk.md](docs/kvkk.md).
- **Belgeler:** [`docs/architecture.md`](docs/architecture.md), [`docs/fal-models.md`](docs/fal-models.md), [`docs/kvkk.md`](docs/kvkk.md).

## Sınırlar

- Bu bir aile uygulamasıdır; **sağlık ürünü değildir**, tanı, terapi ya da tedavi iddiası taşımaz ([`docs/mevzuat.md`](docs/mevzuat.md)).
- Üretilen her görsel ve film **sentetik anı**dır, gerçek belge değildir; arayüzde her zaman `"Sentetik anı"` etiketiyle gösterilir.
