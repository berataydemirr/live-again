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
| Görselsiz ortam sesi | `elevenlabs/sound-effects/v3` | Yalnızca anlatımdan döngüsel alan kaydı ortam sesi | $0.002 / sn |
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

**Yan yana sıralama** (`compare_media rank`, aynı 6 görsel tek çağrıda kıyaslandı): Krea 2 Turbo > Krea 2 Large > Nano Banana Pro > Nano Banana 2.1 > Seedream > FLUX.2 Flash. Jüri FLUX ve Seedream'de yüzlerin "çok net ve tanınabilir" olduğunu, neredeyse hepsinde tramvayda yazı/numara bulunduğunu not etti. Tekil puanların aksine bu sıralama ayırt edici; yer doğruluğunda ise Nano Banana 2.1 önde kalıyor.

## Düzeltme kıyası

Girdi: Nano Banana 2.1 ile üretilmiş Taksim karesi. İstek: «Annemin elinde kırmızı bir şemsiye olsun, tramvay yeşil olsun, kalabalık azalsın.» `npm run compare-media -- edit --scenario taksim`

| Model | Süre | ~Maliyet | Girdiye benzerlik | Sonuç |
|---|---|---|---|---|
| `google/nano-banana-2.1/edit` | 28 sn | $0.04 | 95 | **3/3 istek**: şemsiye elde, tramvay yeşil, kalabalık azaldı. Stil korundu. Jüri 1. |
| `bytedance/seedream/v5/flash/edit` | 87 sn | $0.027 | 96 | Tramvay yeşil, şemsiye açık (istenmemişti); kalabalık azalmadı. Jüri 2. |
| `fal-ai/flux-2/edit` | 66 sn | $0.02 | 91 | Sadece tramvay değişti. Jüri 3. |

## Video kıyası

Girdi: vapur senaryosundan rüya filtreli kare, 6 sn, aynı hareket tarifi. `npm run compare-media -- video --scenario vapur`

| Model | ~Maliyet | Titreşim | Hareket | Son karenin sapması | Gözlem |
|---|---|---|---|---|---|
| `minimax/h3-max-turbo/image-to-video` | $0.12 | 16.5 | 14.5 | 55 | Rüya dokusu ve sahne korunuyor, kamera kişileri yumuşakça takip ediyor. |
| `minimax/h3-max/image-to-video` | $0.25 | 15.0 | 13.0 | 52 | Turbo ile neredeyse aynı, 2 kat pahalı. (Yüz ölçüsündeki 120 tek karelik yanlış alarm.) |
| `fal-ai/ltx-2.3/image-to-video/fast` | $0.36 | **28.7** | 21.4 | 60 | Rüya filtresini siliyor, görüntüyü keskinleştiriyor, sahneye vinçler ekliyor. |

Jüri LTX'i birinci seçti, çünkü keskinliği "detay" olarak ödüllendirdi; ölçütlerimizin (rüyamsı yumuşaklık, kaynağa sadakat) tersine. Kareler elle incelendi, karar ölçümlere ve gözleme göre verildi. **Otomatik jüri videoda tek başına güvenilir değil.**

## Ses kıyası

`npm run compare-media -- audio --scenario vapur`. Dosyalar rapora gömülü; müzik ve ortam sesinin kalitesi **dinlenerek değerlendirilmeli**, bu koşuda ölçülmedi.

| Rol | Model | ~Maliyet | Sonuç |
|---|---|---|---|
| Ortam sesi | `fal-ai/mmaudio-v2/text-to-audio` | $0.008 | Üretildi. Videoya bakarak ses üreten sürümü (`mmaudio-v2`) zincirde zaten kullanılıyor. |
| Ortam sesi | `fal-ai/stable-audio-3/small/sfx/text-to-audio` | $0.02 | Üretildi. |
| Müzik | `fal-ai/minimax-music/v2.6` | $0.15 | **Hata: "Downstream service unavailable".** Bugün 3 denemenin 2'sinde düştü. |
| Müzik | `fal-ai/stable-audio-25/text-to-audio` | $0.20 | Üretildi. |
| Müzik | `fal-ai/elevenlabs/music` | $0.30 (30 sn) | Üretildi, en hızlısı. |

**Anlatıcı (TTS → STT geri yazma, kelime hata oranı):** aynı 30 kelimelik Türkçe anlatım.

| TTS | Wizper ile WER | Scribe v2 ile WER |
|---|---|---|
| `fal-ai/minimax/speech-2.8-turbo` ($0.01) | %4.3 | %4.3 |
| `fal-ai/minimax/speech-2.8-hd` ($0.02) | %8.7 | **%0** |

İki TTS de anlaşılır; tek hata "fötr" kelimesi. STT tarafında Scribe v2 biraz daha doğru, Wizper biraz daha hızlı (1.3-1.9 sn ve 2.5-3.0 sn).

## Karar tablosu (tüm roller)

Karar sahibi #6. Bu tablo ölçümlere dayalı öneridir.

| Rol | Seçim | Yedek | Neden |
|---|---|---|---|
| Taslak (4 adet) | `fal-ai/krea-2/turbo` | `fal-ai/flux-2/flash` | Yan yana sıralamada 1., yüzler doğal olarak bulanık, $0.008. Flash 2 sn ile hız gerektiğinde. |
| Ana görsel / referanslı | `google/nano-banana-2.1` | `krea/v2/large/text-to-image` | Yer ve dönem doğruluğunda en iyi (Cumhuriyet Anıtı). Krea daha rüyamsı ama daha genel. |
| Sözlü düzeltme | `google/nano-banana-2.1/edit` | `bytedance/seedream/v5/flash/edit` | Üç isteği de uygulayan tek model, en hızlısı. |
| Canlandırma | `minimax/h3-max-turbo/image-to-video` | `minimax/h3-max/image-to-video` | Rüya dokusunu koruyor, en ucuzu. H3 Max aynı kalitede, 2 kat fiyat. |
| Ortam sesi | `fal-ai/mmaudio-v2` (videodan) | `fal-ai/stable-audio-3/small/sfx/text-to-audio` | Videoya senkron. Değişmedi. |
| Müzik | `fal-ai/elevenlabs/music` | `fal-ai/stable-audio-25/text-to-audio` | MiniMax Music bugün tekrar tekrar düştü; güvenilirlik öncelikli. Kalite dinlenerek teyit edilmeli. |
| Anlatıcı | `fal-ai/minimax/speech-2.8-hd` | `fal-ai/minimax/speech-2.8-turbo` | HD + Scribe ile %0 WER; fark birkaç sent. |
| Ses → yazı | `fal-ai/elevenlabs/speech-to-text/scribe-v2` | `fal-ai/wizper` | Biraz daha doğru, dakikası $0.008. Fal Agent da aynısını önerdi. |
| Kullanılmayacak | Seedream 5 Flash (text-to-image), LTX 2.3 Fast (video) | — | Net portre yüzler / rüya dokusunu silme. |

**Ölçümden çıkan notlar**
- Neredeyse tüm modeller görsele tabela ya da yazı koyuyor ("No text" talimatına rağmen). #4 ve #5 için yazıların yerelde bulanıklaştırılması gerekebilir.
- Tekil görüntü denetimi (`--audit`) her modele 5/5 dönem puanı verdi; yerine yan yana sıralama (`rank`) eklendi. Sıralama görsellerde tutarlı, videoda keskinliği ödüllendirdiği için yanıltıcı.
- Rüya filtresi bazı görsellerde yüz netliği ölçüsünü artırabiliyor (Nano Banana 2.1: 13 → 52), çünkü film greni ve kontrast ekliyor. #5'te yüz bölgesine ayrıca yumuşatma lazım.
- Fal Agent H3 Max için $0.08/sn dedi, fiyat listesi $0.0375/sn gösteriyor. Fiyat listesi esas alındı.

## Örnek maliyet (test anısı)

Kart ve araştırma ($0.03), 4 taslak ($0.16), 1 düzeltme ($0.04), 1 kısa video ve ortam sesi ($0.26), anlatım ve müzik ($0.16): toplam yaklaşık **$0.65–$0.80** (yeniden deneme dahil).

### Uzun görüşmede süre ve maliyet

30 dakikalık bir kayıt yaklaşık 60 parçaya ayrılır. Yerel Whisper ile STT servis maliyeti sıfırdır. Bulut dökümünde kesin tutar sağlayıcının faturaladığı işlem süresine bağlıdır. Depodaki 30 saniyelik işlem varsayımıyla 60 bulut STT çağrısı yaklaşık 2,00 USD eder. Bu bir bütçe tahminidir. Sekizer parçalık özetler için yaklaşık sekiz, birleştirme için bir LLM çağrısı yapılır. Kayıt defterindeki çağrı başına yaklaşık 0,01 USD ile dokuz çağrı yaklaşık 0,09 USD eder. Dosya temizleme, döküm ve özetleme süresi donanıma ve sağlayıcıya bağlıdır. Her girdide ölçülen işlem süresi saklanır.
