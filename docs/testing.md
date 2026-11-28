# Test

Senaryolar `apps/api/tests/scenarios/*.yaml` içinde. Hepsi kurgusaldır; gerçek hasta verisi kullanılmaz.

## Senaryo dosyası

```yaml
id: istanbul-1962-taksim
title: Taksim'de tramvay
person:            # kişi kartı (isimler maskeleme sözlüğü olur)
  display_name: Test Kişi 2
  birth_year: 1948
  relatives: [{name: Nermin, role: annesi}]
inputs:
  - text: "Altmışların başı, annem Nermin Hanım beni Taksim'e götürürdü..."
expect:            # kart kontrolleri
  decade: 1960
  place_any: [Taksim, Beyoğlu, İstanbul]
  objects_any: [tramvay, pasta]
must_not_leak:     # dışarı giden hiçbir veride geçmemeli
  - Nermin
  - 0212 244 55 66
```

## Koşucu

`apps/api` içinde:

| Komut | Ne yapar | Maliyet |
|---|---|---|
| `npm run scenarios` | Sadece maskeleme | Ücretsiz |
| `npm run scenarios -- --mode card` | Anı kartı ve araştırma; dönem, yer ve nesne kontrolü | ~$0.03 / senaryo |
| `npm run scenarios -- --mode drafts` | 2 taslak ve yüz netliği | ~$0.05 / senaryo |
| `npm run scenarios -- --mode drafts --audit` | Görüntü modeliyle dönem, rüya hissi ve tanınabilir yüz denetimi | +$0.02 / senaryo |

Seçenekler: `--only taksim` ile id'ye göre filtrelenir, `--max-usd 1` ile bütçe sınırı konur, `--out <klasör>` ile çıktı yeri seçilir.

Her koşu kendi klasörüne yazar (`data/runs/<zaman>/`) ve gerçek kayıtlara dokunmaz. Rapor `report.html`, ham sonuçlar `results.json` dosyasındadır.

## Kontroller

| Kontrol | Nasıl |
|---|---|
| maskeleme | Maskelenmiş girdide `must_not_leak` kelimeleri geçiyor mu |
| dışa giden veri | Asıl KVKK kontrolü: fal'a ve Wikipedia'ya giden tüm kayıtlarda (`egress`) sızıntı var mı |
| dönem | Kartın yılı beklenen on yılın içinde mi |
| yer, nesneler | Kartta beklenen yer ve nesnelerden en az biri var mı |
| yüz netliği | Yüz bölgesinin Laplacian varyansı `FACE_SHARP_MAX` (60) altında mı. Yerel ve ücretsiz |
| tanınabilir yüz (denetim) | Görüntü modeli bir yüzü portre gibi net buluyor mu |

CI'da her PR'da `tests/test_scenarios_privacy.py` ile 20 senaryonun maskeleme kontrolü ücretsiz olarak çalışır.

## Model kıyası

```powershell
npm run compare-models -- --list
npm run compare-models -- --scenario taksim --audit
npm run compare-models -- --scenario ankara --models flux-2,krea --n 2
```

Aynı anı kartından aynı prompt'la `registry.IMAGE_CANDIDATES` modelleri çalışır. Rapor her model için ham ve filtreli görseli, süreyi, maliyeti, yüz netliğini ve denetim puanlarını yan yana gösterir.

Görsel dışı roller ve yeniden sıralama:

```powershell
npm run compare-media -- edit  --scenario taksim     # sözlü düzeltme modelleri
npm run compare-media -- video --scenario vapur      # canlandırma modelleri
npm run compare-media -- audio --scenario vapur      # ortam sesi, müzik, TTS, STT
npm run compare-media -- rank  --from <önceki kıyas>/results.json
```

| Tür | Ölçüler |
|---|---|
| edit | Yan yana sıralama (isteğe uyma ve gerisini koruma), girdiye benzerlik, yüz netliği |
| video | Titreşim (ardışık kare farkı), hareket miktarı, son karenin girdiden sapması, yüz netliği, orta karelerin sıralaması |
| audio | Ortam sesi ve müzik rapora gömülür (dinlenerek değerlendirilir); anlatıcı sesi iki STT modeliyle geri yazılıp kelime hata oranı ölçülür |
| rank | Önceki görseller tek çağrıda yan yana sıralanır (~$0.01); tekil puanlardan daha ayırt edici |

## Girdi fuzz

`scripts/fuzz_inputs.py` metin, fotoğraf, ses ve videoyu uç durumlarla API'den geçirir (boş, tek harf, yazım
hatası, görünmez karakter, NFD, aralıklı TC, bozuk/kesik dosya, yanlış uzantı, sessiz ses, tek kare video...).
fal sahtedir; dışarı giden her argüman kaydedilir. Sonuç: `OK`, `WARN` (teknik hata mesajı), `CRASH` (5xx,
beklenmeyen istisna, takılan iş), `LEAK` (gizli değer fal'a/Wikipedia'ya gitti ya da EXIF kaldı).

```
uv run python -m scripts.fuzz_inputs --card --rounds 3 --seed 7
uv run python -m scripts.fuzz_inputs --only text_tc     # tek vaka ailesi
```

`--rounds` her vakadan rastgele bozulmuş türev üretir; aynı `--seed` aynı vakaları verir. İlk koşuda 7 sızıntı
ve 1 çökme bulundu (görünmez karakter, NFD, harf takası, sevgi eki, noktalı/aralıklı TC, büyük harfli adres,
bozuk PNG'de 500); hepsi `tests/test_privacy.py` içinde regresyon testi oldu.

## Bilinen notlar

- Haar yüz dedektörü martı ve doku gibi şeyleri de yüz sanabilir. Küçük tespitler elenir, ölçümden önce film greni bastırılır.
- Windows'ta çok uzun klasör yollarında koşu klasörü 260 karakter sınırına takılabilir; repoyu kısa bir yola klonlayın.

## İlk koşu (28 Kasım)

| Mod | Sonuç | Maliyet |
|---|---|---|
| Maskeleme (20 senaryo) | 20/20 | $0 |
| Kart (20 senaryo) | 20/20, düzeltmelerden sonra | ~$0.40 |
| Taslak + denetim (20 senaryo) | 14/20 | ~$1.07 |

Taslak modunda kalan 6 başarısızlığın hepsi yüz netliği: 2 senaryoda yerel ölçü eşiği aştı, 6 senaryoda jüri en az bir yüzü "tanınabilir" buldu (Taksim, köy, Almanya, okul, mutfak, pazar). Bu #5'in konusu; ölçüm doğru çalışıyor.

Test hattının yakaladığı ve düzeltilen hatalar:
- Pasaport numarası maskelenmiyordu.
- Adında "Kişi" geçen birinin adı `[KİŞİ]` jetonuyla çakışıyor ve gönderim durduruluyordu.
- İsimdeki sayılar ("Test Kişi 19") isim sayılıyor, "1987" yılı bozuluyordu.
- Wikipedia metninde yakınlarla aynı adı taşıyan kişiler ("Hüsnü", "Elif") gönderimi durduruyordu. Artık kaynak metin de maskeleniyor.
- Kamuya açık sokak adları ("İstiklal Caddesi") adres sanılıyordu.
- Model bazı kart alanlarını `null` döndürünce şema hatası oluşuyordu.
- LLM'in yazdığı dönem notunda yakınla aynı adlı bir şey geçebiliyordu ("Murat 124" araba, arkadaşın adı Murat). Koruma gönderimi durduruyordu; artık dönem notu da maskeleniyor.
- Sızıntı kontrolü alt metin arıyordu: "Emine" ismi "dönemine" içinde bulunuyordu. Artık kelime sınırına bakıyor.
