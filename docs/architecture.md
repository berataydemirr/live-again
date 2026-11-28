# Mimari

```
apps/web (Next.js)  ──HTTP──►  apps/api (FastAPI)  ──►  fal.ai, Wikipedia
                                   │
                                   └── apps/api/data/  (kişiler, anılar, medya; yerel)
```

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

`store.mutate` her yazımda dosyayı kilit altında taze okur. Uzun fal çağrıları kilidin dışında yapılır, böylece paralel işler birbirinin sonucunu ezmez.

## Hata durumları

- Bir iş hata verirse mesaj `jobs[ad].error` alanına yazılır ve arayüzde görünür. Aynı iş yeniden başlatılabilir.
- Maskelenmemiş veri bulunursa (`assert_clean`) çağrı hiç yapılmaz.
- Müzik modeli kesintisinde yedek model denenir.
- Wikipedia'ya ulaşılamazsa kart yine oluşur, dönem notu genel bilgiyle yazılır.
