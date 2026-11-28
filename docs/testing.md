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

## Bilinen notlar

- Haar yüz dedektörü martı ve doku gibi şeyleri de yüz sanabilir. Küçük tespitler elenir, ölçümden önce film greni bastırılır.
- Windows'ta çok uzun klasör yollarında koşu klasörü 260 karakter sınırına takılabilir; repoyu kısa bir yola klonlayın.

## İlk koşu (28 Kasım)

| Mod | Sonuç | Maliyet |
|---|---|---|
| Maskeleme (20 senaryo) | 20/20 | $0 |
| Kart (20 senaryo) | 20/20, düzeltmelerden sonra | ~$0.40 |
| Taslak + denetim (1 senaryo) | 1/1 | $0.05 |

Test hattının yakaladığı ve düzeltilen hatalar:
- Pasaport numarası maskelenmiyordu.
- Adında "Kişi" geçen birinin adı `[KİŞİ]` jetonuyla çakışıyor ve gönderim durduruluyordu.
- İsimdeki sayılar ("Test Kişi 19") isim sayılıyor, "1987" yılı bozuluyordu.
- Wikipedia metninde yakınlarla aynı adı taşıyan kişiler ("Hüsnü", "Elif") gönderimi durduruyordu. Artık kaynak metin de maskeleniyor.
- Kamuya açık sokak adları ("İstiklal Caddesi") adres sanılıyordu.
- Model bazı kart alanlarını `null` döndürünce şema hatası oluşuyordu.
