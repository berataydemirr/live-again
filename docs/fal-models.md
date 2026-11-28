# fal modelleri

Tek kaynak: `apps/api/app/integrations/fal/registry.py`. Fiyatlar fal fiyat listesinden (Kasım 2026).

| Rol | Endpoint | Neden | Fiyat |
|---|---|---|---|
| Anı kartı, araştırma özeti, anlatım | `openrouter/router` (gemini-2.5-flash) | Ucuz, Türkçesi iyi, JSON döndürüyor | ~$0.01 / çağrı |
| Fotoğraf / kare okuma | `openrouter/router/vision` | Temizlenmiş görselden dönem ipuçları | ~$0.01 / çağrı |
| Ses → yazı | `fal-ai/wizper` | Whisper v3, Türkçe | $0.00111 / sn |
| Taslak (ana görsel) | `google/nano-banana-2.1` | Ekonomik ana görsel üretimi | ~$0.04 / görsel |
| Düzeltme, referanslı taslak | `google/nano-banana-2.1/edit` | Kompozisyonu koruyarak sözlü düzeltme | ~$0.04 / görsel |
| Canlandırma (isteğe bağlı) | `minimax/h3-max/image-to-video` | Yavaş, tutarlı hareketli kısa video | $0.0375 / sn |
| Ortam sesi | `fal-ai/mmaudio-v2` | Videoya senkron dalga, martı, kalabalık sesi | $0.001 / sn |
| Dönem müziği | `fal-ai/minimax-music/v2.6` | Enstrümantal | $0.15 / parça |
| Müzik yedeği | `fal-ai/stable-audio-25/text-to-audio` | MiniMax kesintisinde | $0.20 / parça |
| Anlatıcı | `fal-ai/minimax/speech-2.8-turbo` | Sakin Türkçe ses | $0.06 / 1000 karakter |

## Optimizasyon kararları

- **Keşif ucuz, karar pahalı.** Taslaklar en ucuz modelle üretilir. Pahalı edit modeli sadece seçilen kareye, video da sadece onaylanan kareye çalışır.
- **Rüya filtresi yerelde.** Modeller "soft focus" isteğini yarım uyguluyor. Estetik, ücretsiz bir yerel filtreyle garanti edilir (`pipeline/dream.py`).
- **Montaj yerelde.** fal compose'da ses seviyesi ayarı yok. Film paketli ffmpeg ile yerelde birleştirilir: çözülerek geçiş, kısık müzik, önde anlatım. Ücretsizdir ve film dışarı çıkmaz.
- **Zincir kırılmaz.** Müzik modeli düşerse yedek denenir, o da düşerse film müziksiz çıkar.

## Örnek maliyet (test anısı)

Kart ve araştırma ($0.03), 4 taslak ($0.16), 1 düzeltme ($0.04), 1 kısa video ve ortam sesi ($0.26), anlatım ve müzik ($0.16): toplam yaklaşık **$0.65–$0.80** (yeniden deneme dahil).
