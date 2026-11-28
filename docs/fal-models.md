# fal modelleri

Tek kaynak: `apps/api/app/integrations/fal/registry.py`. Fiyatlar fal fiyat listesinden (Kasım 2026).

| Rol | Endpoint | Neden | Fiyat |
|---|---|---|---|
| Anı kartı, araştırma özeti, anlatım | `openrouter/router` (gemini-2.5-flash) | Ucuz, Türkçesi iyi, JSON döndürüyor | ~$0.01 / çağrı |
| Fotoğraf / kare okuma | `openrouter/router/vision` | Temizlenmiş görselden dönem ipuçları | ~$0.01 / çağrı |
| Ses → yazı | `fal-ai/wizper` | Whisper v3, Türkçe | $0.00111 / sn |
| Taslak | `fal-ai/flux-2/flash` | 4 taslak ≈ $0.02; yön bulmak için | $0.005 / MP |
| Düzeltme, referanslı taslak | `google/nano-banana-2.1/edit` | Kompozisyonu koruyarak sözlü düzeltme | ~$0.04 / görsel |
| Canlandırma | `minimax/h3-max-turbo/image-to-video` | Yavaş, tutarlı hareket; H3 Max'in yarı fiyatı | $0.01875 / sn |
| Ortam sesi | `fal-ai/mmaudio-v2` | Videoya senkron dalga, martı, kalabalık sesi | $0.001 / sn |
| Dönem müziği | `fal-ai/minimax-music/v2.6` | Enstrümantal | $0.15 / parça |
| Müzik yedeği | `fal-ai/stable-audio-25/text-to-audio` | MiniMax kesintisinde | $0.20 / parça |
| Anlatıcı | `fal-ai/minimax/speech-2.8-turbo` | Sakin Türkçe ses | $0.06 / 1000 karakter |

## Görüşme için model kararı (#6)

Dört taslak için FLUX.2 Flash kullanılır. Rüya, analog ve suluboya stilleri aynı taslak modelini kullanır. Dönem ayrıntıları anı kartından gelir, görünüm prompt ve yerel filtreyle değişir. Bu seçim dört taslağın maliyetini öngörülebilir tutar. [#8](https://github.com/berataydemirr/live-again/issues/8) aynı anıda sahneye sadakati ve stil farkını karşılaştıracak.

28 Kasım 2026 tarihinde fal kataloğunda doğrulanan karşılaştırma adayları:

| Aday | Aynı anıda sınanacak özellik |
|---|---|
| [Nano Banana Pro](https://fal.ai/models/fal-ai/nano-banana-pro) | Dönem fotoğrafında tarif edilen nesneleri ve yerleşimi koruma |
| [Nano Banana 2.1](https://fal.ai/models/google/nano-banana-2.1) | Taslak maliyeti ve seçilen kompozisyonla uyum |
| [Krea 2 Large](https://fal.ai/models/krea/v2/large/text-to-image) | Rüyamsı stilde yumuşak odak ve sahneye sadakat |

## Türkçe konuşma

Onaylı bulut dökümünde Wizper kullanılır. Scribe v2 ayrıca kelime zamanları ve isteğe bağlı konuşmacı kimlikleri sunar. Bir kimliğin anlatıcıya mı kolaylaştırıcıya mı ait olduğunu kişi belirler. Uygulamada her konuşma sırası ayrı kaydedilir ve etiketlenir. [Wizper](https://fal.ai/models/fal-ai/wizper/api) · [Scribe v2](https://fal.ai/models/fal-ai/elevenlabs/speech-to-text/scribe-v2/api)

Aynı sentetik Türkçe kayıtla iki uç nokta denendi. Yelda sesi dakikada 125 kelime ayarında “Eskiden köyümüzde akşamları sobanın yanında otururduk.” cümlesini okudu. Yerel temizlemeden sonra her iki modele aynı MP3 verildi. Noktalama hariç her ikisinde de altı kelimede sıfır hata vardı. Yaşlı konuşması ve şive doğruluğu için gerçek konuşmacı örnekleriyle ölçüm bekliyor. Karşılaştırmada aynı izinli kayıt ve insan dökümü kullanılmalı, kelime ekleme, silme ve değiştirme sayılarının toplamı referanstaki kelime sayısına bölünmeli. Şive ve yaş grubu sonuçları ayrı raporlanmalı.

## Optimizasyon kararları

- **Keşif ucuz, karar pahalı.** Taslaklar en ucuz modelle üretilir. Pahalı edit modeli sadece seçilen kareye, video da sadece onaylanan kareye çalışır.
- **Rüya filtresi yerelde.** Modeller "soft focus" isteğini yarım uyguluyor. Estetik, ücretsiz bir yerel filtreyle garanti edilir (`pipeline/dream.py`).
- **Montaj yerelde.** fal compose'da ses seviyesi ayarı yok. Film paketli ffmpeg ile yerelde birleştirilir: çözülerek geçiş, kısık müzik, önde anlatım. Ücretsizdir ve film dışarı çıkmaz.
- **Zincir kırılmaz.** Müzik modeli düşerse yedek denenir, o da düşerse film müziksiz çıkar.

## Örnek maliyet (test anısı)

Kart ve araştırma ($0.03), 4 taslak ($0.02), 1 düzeltme ($0.04), 1 video ve ortam sesi ($0.13), anlatım ve müzik ($0.16): toplam yaklaşık **$0.55** (bir yeniden deneme dahil).
