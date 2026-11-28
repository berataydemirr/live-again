# Live Again

fal.ai hackathon projesi (Dev track). Aileler için anı hatırlama uygulaması: bir aile büyüğünün anlattığı anıyı rüyamsı görsellere ve kısa bir filme çevirir. Aile kayıtları yerelde kalır, dışarıya sadece maskelenmiş içerik gider. Genel bakış için [`README.md`](README.md).

Stack: Next.js 16 (React 19, Tailwind 4, shadcn), FastAPI (Python 3.11+, `uv`) ve fal.ai. Veritabanı yok: kayıtlar `apps/api/data/` altında JSON olarak tutulur.

## Repo haritası

| Yol | Ne |
|---|---|
| `apps/web` | Next.js arayüzü. Tek sayfa: açılış bulutu + pie menü, bulut gökyüzü (anı kümeleri, ışık ipleri, ufuk), sis panelleri (yeni anı, çalışma alanı, dışa veri). |
| `apps/api/app/privacy/` | KVKK katmanı. `text.py` metin maskeleme, `media.py` EXIF, yüz bulanıklaştırma, kare ve ses ayırma. |
| `apps/api/app/integrations/fal/` | fal'ın tek kapısı. `registry.py` model listesi, `client.py` çağrı, dışa veri kaydı, indirme. |
| `apps/api/app/integrations/web/` | Wikipedia araştırması. |
| `apps/api/app/pipeline/` | Zincir: `ingest`, `memory` (kart ve araştırma), `prompts` (görsel dili), `dream` (rüya filtresi), `visuals`, `film`, `jobs`. |
| `apps/api/app/schemas/` | Pydantic sözleşmesi. |
| `packages/ui` | shadcn bileşenleri (`@workspace/ui`). |
| `docs/` | Mimari, KVKK, model seçimleri. |

## Komutlar

Repo kökünden çalıştırılır. PowerShell'de ve CI'da (bash) çalışmalıdır.

| Komut | Ne |
|---|---|
| `npm ci` | JS bağımlılıklarını kurar. |
| `uv sync --project apps/api` | Python ortamını kurar. |
| `npm run dev` | Web ve API'yi birlikte başlatır. |
| `npm run check` | lint, typecheck ve test. PR'dan önce yeşil olmalı. |
| `npm run contract` | API değişince `apps/api/openapi.json` ve `apps/web/lib/api/schema.d.ts` dosyalarını yeniden üretir. |

## Kesin kurallar

1. **Kişisel veri dışarı çıkmaz.** fal'a ya da web'e giden her metin `privacy.text.redact` ile maskelenir. `client.call`, `assert_clean` ile son kez tarar; bu kontrol kaldırılmaz ya da atlanmaz. Dışarı yalnızca `privacy.media` ile temizlenmiş dosya yüklenir. Video asla yüklenmez.
2. **Her dış çağrı kayıt altındadır.** Yeni bir dış servis eklenirse çağrı `memory.egress` listesine yazılır ve arayüzde görünür.
3. **Onay.** Ses yalnızca `consent.audio` açıksa fal’a gönderilir. Açıkça seçilen yerel Whisper dökümü cihazda çalışır. Yüzler yalnızca `consent.likeness` açıksa bulanıklaştırılmaz. Web araştırması `consent.research` ile kapatılabilir.
4. **Anahtarlar.** `FAL_KEY` yalnızca `apps/api/.env` içinde durur. `NEXT_PUBLIC_*` değişkenlerine, web uygulamasına ya da commit'e girmez.
5. **Model ID'leri** sadece `integrations/fal/registry.py` içinde yazılır. Uydurma ID kullanılmaz; fal kataloğundan doğrulanır.
6. **fal çıktıları hemen indirilir** (`client.persist`). fal adresleri kalıcı değildir.
7. **Görsel dili.** Görseller rüyamsı kalır: yumuşak odak, belirsiz yüz. Fotoğraf gerçekliği hedeflenmez. Üretilen her görsel ve film arayüzde "Sentetik anı" etiketiyle gösterilir.
8. **Pydantic sözleşmedir.** Route ya da şema değişince `npm run contract` çalıştırılır ve üretilen dosyalar aynı commit'e girer.
9. **Windows önce.** PowerShell uyumlu komutlar, LF satır sonu, symlink yok.
10. **Git düzeni.** `.env*` (`.env.example` hariç) ve `apps/api/data/` commit edilmez. Force-push yok, küçük PR'lar, conventional commit (`feat:`, `fix:`, `chore:`, `docs:`).
11. **Sağlık ürünü değiliz.** Kodda, arayüzde ve metinlerde tanı, hastalık, terapi ya da tedavi iddiası olmaz. Kullanıcıdan sağlık bilgisi (tanı, ilaç, evre) istenmez ve saklanmaz. Gerekçe: [`docs/mevzuat.md`](docs/mevzuat.md).

## Docs

- [`docs/architecture.md`](docs/architecture.md): akış, işler, hata durumları.
- [`docs/kvkk.md`](docs/kvkk.md): neyin maskelendiği, neyin dışarı gittiği, bilinen boşluklar.
- [`docs/fal-models.md`](docs/fal-models.md): rol başına model, fiyat, neden.
- [`docs/mevzuat.md`](docs/mevzuat.md): aile pivotu kararı; KVKK, tıbbi cihaz ve kurumsal satışın neden kapsam dışı bırakıldığı.
- [`docs/aydinlatma-ve-riza.md`](docs/aydinlatma-ve-riza.md): aydınlatma metni ve açık rıza formu taslağı.
