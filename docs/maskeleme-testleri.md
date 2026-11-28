# Maskeleme testleri

40 kurgusal görüşme parçasında dışarı çıkmaması gereken 79 metin aralığı işaretlendi. Aynı ad iki kez geçerse iki ayrı örnek sayılır. Kasa bilgileri her görüşmenin kendi satırında bulunur. Genel yer adları ve sıradan sözcükler arasında etiketlenmemiş kontrol örnekleri de vardır. [Görüşme verisi](../apps/api/tests/fixtures/privacy_interviews.jsonl)

| Yöntem | Yakalanan | Kaçırma oranı | Gereksiz veya fazla geniş maske |
|---|---:|---:|---:|
| Kasa, yakın yazım ve biçim kuralları | 73/79 | %7,6 | 1 |
| Aynı kurallar ve yerel Türkçe NER | 78/79 | %1,3 | 3 |

Her iki koşuda da 7 kimlik numarasının, 9 telefonun, 33 kasa adı geçişinin ve 3 hatalı yazılmış adın tamamı kapatıldı. Model, kasada olmayan 6 hitapsız adın 5'ini buldu. Küçük harfle yazılan “deniz” kişi adı olarak kaçtı. Fazla maskelemeler “Mektup Gül Sokağı” içindeki ilk sözcük, “Abonman” ve “Aliye” içindeki yönelme ekiydi. Bunlar bu veri kümesindeki sonuçlardır.

Sesli takip soruları için ayrı bir kontrolde model, “Deniz nasıldı?” cümlesindeki “Deniz” sözcüğünü kişi adı olarak maskeledi. Bağlam yokken aynı sözcük denizi de anlatabilir. Ses önbelleği testinde “Vapur nasıldı?” cümlesi bu belirsizliği giderir.

Etiketin harf ve rakamlarının tamamı kapatıldığında test bir yakalama sayar. Etiketin dışındaki harf veya rakamları da örten her maske fazla sayılır. Test kritik değerleri ayrıca gönderilecek son dizgide arar. CI tür başına recall, kaçırma oranı, gereksiz maske sayısı ve ilgili kurgusal örnekleri yazar. Kritik türlerden birinin sızması testi düşürür. [Ölçüm kodu](../apps/api/tests/test_privacy_corpus.py)

## Yerelde çalıştırma

Repo kökünde şu komutları çalıştırın.

```powershell
uv sync --locked --project apps/api
uv run --project apps/api python apps/api/scripts/setup_privacy_models.py
uv run --project apps/api pytest apps/api/tests -q
```

Kurulum yaklaşık 112 MB model ve yapılandırma indirir, sabitlenen SHA-256 özetlerini doğrular ve dosyaları `apps/api/.privacy-models/` altında tutar. Bu adımdan sonra testler ve çıkarım çevrimdışı çalışır. Başka bir dizine kurmak için betiğe `--dir` verin ve API'de `PRIVACY_MODEL_DIR` değerini aynı dizine ayarlayın. Açıkça yapılandırılan model eksikse ilgili işlem hata verir. [Kurulum betiği](../apps/api/scripts/setup_privacy_models.py)

Türkçe BERT'in nicemlenmiş ONNX sürümü yalnızca kişi etiketlerini kullanır. Kasa adlarının beş veya daha fazla harfli parçaları için Türkçe karakter farkları ve aynı baş harften sonraki tek yazım farkı da taranır. Kart üretildikten sonra tüm metin alanları, takip soruları ve sahne tarifleri dahil, yeniden kontrol edilir. Şüpheli kart kaydedilmez. Hata mesajı yalnızca alanın yolunu gösterir. [Türkçe NER modeli](https://huggingface.co/freyavoice/pii-ner-model) · [Kart ve son kontrol testleri](../apps/api/tests/test_card_privacy.py)

## Yüz bulanıklaştırma

Test görseli, Alphonse Bertillon'un 1900 tarihli kamu malı otoportresinin küçültülmüş gri tonlu bir kırpımıdır. Önden ve profilden çekilmiş iki görünümden ters profil, yaklaşık 15 piksel genişliğinde yüz, alt yüzün bir bölümü kapalı portre ve iki yüzlü sahne üretilir. Her görünümde yüz bölgesi elle işaretlenmiştir. [Otoportre ve lisans](https://commons.wikimedia.org/wiki/File:Bertillon_selfportrait.jpg) · [Görsel testleri](../apps/api/tests/test_face_privacy.py)

Özgün Haar ayarları iki profil yönünü ve küçük yüzü kaçırdı. OpenCV YuNet iki ölçekte çalıştırıldığında altı sahnenin her birinde işaretli bölgelerdeki ayrıntı azaldı. Test, yüzün dışındaki arka planı ve EXIF bilgilerinin silinmesini de kontrol eder. Buradaki ölçüm tek bir kişinin kontrollü görüntülerine dayanır. [OpenCV YuNet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet)
