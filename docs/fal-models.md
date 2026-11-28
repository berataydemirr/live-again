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

## Optimizasyon kararları

- **Keşif ucuz, karar pahalı.** Taslaklar en ucuz modelle üretilir. Pahalı edit modeli sadece seçilen kareye, video da sadece onaylanan kareye çalışır.
- **Rüya filtresi yerelde.** Modeller "soft focus" isteğini yarım uyguluyor. Estetik, ücretsiz bir yerel filtreyle garanti edilir (`pipeline/dream.py`).
- **Montaj yerelde.** fal compose'da ses seviyesi ayarı yok. Film paketli ffmpeg ile yerelde birleştirilir: çözülerek geçiş, kısık müzik, önde anlatım. Ücretsizdir ve film dışarı çıkmaz.
- **Zincir kırılmaz.** Müzik modeli düşerse yedek denenir, o da düşerse film müziksiz çıkar.

## Text-to-image kıyası (#8)

Senaryo: `istanbul-1962-taksim` ("Altmışların başı, annem beni Taksim'e götürürdü, meydanda tramvay vardı"). Aynı prompt, model başına 1 görsel, rüyamsı stil. Yeniden üretmek için: `npm run compare-models -- --scenario taksim --audit`.

| Model | Süre | ~Maliyet | Yer doğruluğu | Yüz (ham → filtreli) | Gözlem |
|---|---|---|---|---|---|
| `google/nano-banana-2.1` | 49 sn | $0.04 | **En iyi**: Cumhuriyet Anıtı ve meydan doğru | 13 → 52 | Kalabalık uzakta, dönem arabaları ve tramvay doğru. Ana görsel için önerilen. |
| `fal-ai/nano-banana-pro` | 66 sn | $0.15 | İyi | yüz yok | 2.1'den belirgin üstün değil, 4 kat pahalı. |
| `krea/v2/large/text-to-image` | 35 sn | ~$0.03 | Orta (genel cadde) | 7 → 10 | En rüyamsı doku: parlama, yumuşak renk. Yüzler merkezde, görece görünür. |
| `fal-ai/krea-2/turbo` | 37 sn | $0.008 | Orta (İstiklal'e benziyor) | 2 → yüz yok | Sığ alan derinliği yüzleri doğal olarak bulanıklaştırıyor; gizlilik açısından iyi. |
| `fal-ai/flux-2/flash` | **2 sn** | $0.005 | Zayıf (genel Avrupa meydanı) | 11 → 6 | Çok hızlı ve ucuz, ama figürler önde ve yüzler kameraya dönük. |
| `bytedance/seedream/v5/flash/text-to-image` | 21 sn | $0.027 | Zayıf | **274** → 94 | Yüzler net ve portre gibi. Bu kullanım için uygun değil. |

**Fal Agent'ın önerisi** (aynı soruya, üretim yapmadan): ana görsel Nano Banana 2.1, sanatsal ton Krea 2 Large, dönem doğruluğu yedeği `openai/gpt-image-2`; düzeltme için Nano Banana 2.1 Edit; video için H3 Max (768P, 6 sn); STT için ElevenLabs Scribe v2 (yedek Wizper). Kıyas sonuçları ilk ikisini doğruluyor.

**Öneri** (karar #6'da):

| Rol | Seçim | Yedek | Neden |
|---|---|---|---|
| Taslak (4 adet) | `fal-ai/krea-2/turbo` | `fal-ai/flux-2/flash` | Krea Turbo yüzleri doğal olarak bulanık tutuyor ve neredeyse aynı fiyatta. Flash hız gerektiğinde. |
| Ana görsel / referanslı | `google/nano-banana-2.1` | `krea/v2/large/text-to-image` | Yer ve dönem doğruluğu en yüksek. Krea daha rüyamsı ama daha genel. |
| Düzeltme | `google/nano-banana-2.1/edit` | — | Değişmedi. |
| Kullanılmayacak | Seedream 5 Flash | — | Net portre yüzler. |

**Ölçümden çıkan notlar**
- Neredeyse tüm modeller görsele tabela ya da yazı koyuyor ("No text" talimatına rağmen). #4 ve #5 için yazıların yerelde bulanıklaştırılması gerekebilir.
- Görüntü denetimi (`--audit`) her modele 5/5 dönem puanı verdi, yani ayırt edici değil. Tekil puan yerine görselleri yan yana sıralatan bir denetim gerekiyor.
- Rüya filtresi bazı görsellerde yüz netliği ölçüsünü düşürmek yerine artırabiliyor (Nano Banana 2.1: 13 → 52), çünkü film greni ve kontrast ekliyor. #5'te yüz bölgesine ayrıca yumuşatma lazım.
- Fal Agent H3 Max için $0.08/sn dedi, fiyat listesi $0.0375/sn gösteriyor. Videoya geçmeden önce doğrulanmalı.

## Örnek maliyet (test anısı)

Kart ve araştırma ($0.03), 4 taslak ($0.02), 1 düzeltme ($0.04), 1 video ve ortam sesi ($0.13), anlatım ve müzik ($0.16): toplam yaklaşık **$0.55** (bir yeniden deneme dahil).
