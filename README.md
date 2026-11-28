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
2. **Anı kartı:** Parçalar tek sahnede birleşir: yer, yıl, kişiler, ışık, sesler, kokular, 1-3 an.
3. **Araştırma:** Yer ve dönem Wikipedia'dan araştırılır. Giyim, araç, mimari gibi dönem detayları görsele girer.
4. **Taslak → düzeltme:** Önce 4 ucuz taslak üretilir. Aile büyüğü birini seçer ve "babamın ceketi lacivertti" gibi düzeltmeler ister. Düzeltme aynı kompozisyon üzerinde yapılır.
5. **Film:** Seçilen kareler yavaş hareketle canlanır, ortam sesi eklenir. Sakin bir anlatıcı ve döneme uygun müzikle kısa bir film çıkar.

## KVKK

Aile kayıtları bu cihazdan çıkmaz; dışarıya sadece maskelenmiş içerik gider.

| Veri | Ne olur |
|---|---|
| İsimler (kişi ve yakınlar) | Geri açılabilir jetonlara çevrilir: `[KİŞİ]`, `[BABASI]`. Gerçek isim sadece yerel ekranda görünür. |
| TC kimlik, telefon, e-posta, IBAN, adres, plaka | Maskelenir. Tam tarih yalnızca yıla indirilir. |
| Fotoğraf | EXIF (konum, cihaz) silinir, yüzler bulanıklaştırılır. Model sadece dönem ipuçlarını okur. |
| Video | Dışarı gönderilmez. Kareler ve ses yerelde ayrılır. |
| Ses kaydı | Sadece kişi kartında ses onayı varsa yazıya dökülür. |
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
- İsim maskeleme kişi kartındaki isimlere ve kalıplara dayanır. Karta girilmemiş bir isim yalnızca "Ayşe Teyze" gibi hitapla geçiyorsa yakalanır.
