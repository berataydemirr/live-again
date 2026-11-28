# Mimari

```
Yerel geliştirme:
apps/web (Next.js)  ──HTTP──►  apps/api (FastAPI)  ──►  fal.ai, Wikipedia
                                  │
                                  └── apps/api/data/  (kişiler, anılar, medya; yerel)

Deploy (demo):
Netlify (apps/web)  ──HTTP──►  FastAPI Cloud (apps/api, Hobby)  ──►  fal.ai, Wikipedia
     ▲                              │                    │
     │                              │                    └── Cloudflare R2: üretilen medya,
     └── medya CDN'den çekilir ─────┘                        temiz_* dosyaları, film
                                └── replika diski: kayıtlar (ephemeral)
```

## Deploy topolojisi

- **Web:** Netlify (`netlify.toml` kökünde). Build monorepo kökünden koşar (`npm ci && npx turbo build --filter=web`), `NEXT_PUBLIC_API_URL` build-time inline edilir. PR'lar preview alır.
- **API:** FastAPI Cloud Hobby (Nano, kart yok). Root Directory `apps/api`, `max replicas = 1`. Deploy FastAPI Cloud'un GitHub entegrasyonuyla main'e push'ta yapılır; web'i Netlify'ın GitHub entegrasyonu derler. GitHub Actions yalnızca kontrolleri çalıştırır.
- **Medya:** `objectstore.py` R2 değişkenleri doluysa üretilen medyayı Cloudflare R2'ye yükler (anahtar `media/<memory_id>/<ad>`, egress kaydı yazılır). Kapalıysa her şey yerelde `/media` altında kalır — yerel davranış değişmez.
- Detaylı veri akışı: [`kvkk.md`](kvkk.md).

## Kabul edilen kısıtlar (demo deploy)

1. Kayıtlar (kişi/anı JSON) replika restart'ında silinir; medya R2'de kalır (yetim medya birikir, temizlik kapsam dışı).
2. Film birleştirme (ffmpeg) Nano'da yavaş; OOM riski var. Kaçış yolu: Railway'e taşıma (uygulanmadı).
3. Uzun işler in-process (`pipeline/jobs.py`) → scale-to-zero/deploy sırasında ölür, durum "running"de takılır; iş yeniden tetiklenir.
4. Cold start: Hobby'de min replica 0. Opsiyonel keep-warm cron var (`.github/workflows/keep-warm.yml`, repo değişkeniyle açılır).
5. `max replicas = 1` sabit: çoklu replika = tutarsız yerel scratch; tek replika öngörülebilir. Replika restart'ından sonra kayıtlar gider; `objectstore.ensure_local` restart öncesi R2 adresli kayıtları scratch'e yeniden indirir.

## Akış ve işler

Uzun adımlar arka planda koşar (`pipeline/jobs.py`). Durum `memory.jobs[ad]` alanında tutulur, arayüz çalışan bir iş varken 2 saniyede bir yeniler.

| İş | Endpoint | Ne yapar |
|---|---|---|
| `girdi` | `POST /memories/{id}/inputs/file` | Dosyayı temizler, okur, yazıya döker |
| `kart` | `POST /memories/{id}/card` | Anı kartı ve Wikipedia araştırması |
| `taslak` | `POST /memories/{id}/drafts` | 4 taslak (+ aile fotoğrafı varsa referanslı 1 taslak) ve rüya filtresi |
| `duzeltme` | `POST /memories/{id}/refine` | Sözlü geri bildirimle düzeltme |
| `video` | `POST /memories/{id}/animate` | Canlandırma ve ortam sesi |
| `film` | `POST /memories/{id}/film` | Anlatım, müzik ve yerel montaj |

Metin girdisi (`inputs/text`) senkron çalışır; sadece maskeleme yapar, dış çağrı yoktur.

## Kayıt

`store.mutate` her yazımda dosyayı kilit altında taze okur. Uzun fal çağrıları ve R2 yüklemeleri kilidin dışında yapılır, böylece paralel işler birbirinin sonucunu ezmez.

## Hata durumları

- Bir iş hata verirse mesaj `jobs[ad].error` alanına yazılır ve arayüzde görünür. Aynı iş yeniden başlatılabilir.
- Maskelenmemiş veri bulunursa (`assert_clean`) çağrı hiç yapılmaz.
- R2'ye ulaşılamazsa yükleme başarısız olur ve iş hata olarak görünür; yerel kopya diskte durur.
- Müzik modeli kesintisinde yedek model denenir.
- Wikipedia'ya ulaşılamazsa kart yine oluşur, dönem notu genel bilgiyle yazılır.
