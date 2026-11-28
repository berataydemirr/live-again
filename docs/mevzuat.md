# Mevzuat ve konumlandırma

> Bu belge ekip içi bir ön değerlendirmedir, hukuki görüş değildir. Gerçek kullanıcı verisi işlemeden önce KVKK alanında çalışan bir avukata kontrol ettirilmelidir. Ceza tutarları her yıl yeniden değerlenir; resmi duyurudan teyit edilmelidir.

## Karar (28 Kasım 2026): aileler için anı hatırlama uygulaması

Aşağıdaki analizden sonra ürünü **aileye doğrudan satılan bir anı hatırlama uygulaması** olarak konumlandırdık. Hastane, bakımevi ve kurum satışı şimdilik kapsam dışı; tanı, hastalık ya da terapi iddiası yok.

| Sorun (analizdeki) | Pivottan sonra |
|---|---|
| Sağlık verisi (m.6) | **Büyük ölçüde kalkar.** Uygulama demans ya da hastalık ürünü değil, tanı/evre/ilaç sorulmaz ve saklanmaz. Bir aile büyüğünün anıları kişisel veridir, özel nitelikli veri değildir. Kullanıcı kendisi sağlık bilgisi yazarsa (ör. "babam Alzheimer'dı") maskeleme katmanı bunu `[SAĞLIK]` olarak gizler ve dışarı göndermez. |
| Tıbbi cihaz | **Kalkar.** Tedavi, hafifletme, izleme iddiası yok. Pazarlama ve arayüz metinlerinde de olmamalı (AGENTS.md kural 11). |
| Kamu ve özel hastane, bilgi güvenliği denetimi, 2019/12 genelgesi | **Kapsam dışı.** Kurum satışı yapmıyoruz. |
| Rıza ehliyeti, vasi | **Küçülür ama kalkmaz.** Anıların sahibi aile büyüğüdür; kendi rızası gerekir. Uygulama sağlıklı yaşlılar için tasarlanır; karar veremeyecek durumdaki biri için kullanılması önerilmez. |
| Yurt dışına aktarım (m.9) | **Kalır.** Anılar kişisel veri, fal ABD'de. Açık rıza ve fal ile standart sözleşme gerekir. Yurt içi model seçeneği uzun vadede çözüm. |
| VERBİS | Ana faaliyet artık özel nitelikli veri işlemek değil; genel eşik (50 çalışan, 100 milyon TL) geçerli. |
| Sahte anı riski | **Kalır.** Etik bir risk; "Sentetik anı" etiketi, belirsiz yüzler ve birlikte üretim ile yönetilir. |

**Neyi kaybettik:** "Demans" kelimesini ana mesaj yapamayız ve klinik pazarı şimdilik bıraktık. **Ne kazandık:** Karar veren ve ödeyen aynı kişi, satış döngüsü kısa, regülasyon yükü genel KVKK seviyesine indi.

Aşağıdaki bölümler, kararın dayandığı analizdir. Kurum satışına ileride dönülürse yeniden geçerli olur.

## Analiz: kurumsal "demans terapisi" konumlandırmasının sorunları

### Kısa cevap

Ürünü bugünkü haliyle bir hastaneye "demans terapisi" olarak satmaya çalışırsak, birden çok yerden duvara çarparız:

1. **Sağlık verisi işliyoruz.** Bir kişinin demans tanısı aldığını bilmek bile sağlık verisidir, yani özel nitelikli kişisel veri (KVKK m.6). Her girdiyi maskelesek de bu gerçek değişmez.
2. **Veriyi yurt dışına gönderiyoruz.** fal.ai ABD'de. Maskelenmiş içerik de çoğu durumda hâlâ kişisel veri sayılır, dolayısıyla KVKK m.9 uygulanır. Kamu hastaneleri için 2019/12 sayılı genelge sağlık verisinin yurt içinde tutulmasını istiyor.
3. **Rızayı kimin vereceği belirsiz.** Orta ve ileri evre demansta kişi geçerli açık rıza veremeyebilir. Mahkemece atanmış bir vasi yoksa aile üyelerinin onun adına rıza verme yetkisi yoktur.
4. **"Terapi" dersek tıbbi cihaz oluruz.** Hastalığı hafifletme ya da tedavi amacı taşıyan yazılım tıbbi cihaz sayılır. Bu durumda Tıbbi Cihaz Yönetmeliği, teknik dosya ve ÜTS kaydı gerekir.
5. **Klinik kanıtımız yok, üstelik bilinen bir riskimiz var.** Yapay zekâ ile üretilmiş görsel ve videoların sahte anı oluşturabildiği gösterildi. Klinisyenlerin ilk itirazı bu olacak.

**Öneri:** Ürünü ilk aşamada tıbbi bir ürün olarak değil, **"yaşam öyküsü ve anı atölyesi"** olarak konumlandıralım. İlk hedef aileler, belediyelerin yaşlı merkezleri, dernekler ve kültür kurumları olsun. Hastane ancak klinik pilot, yurt içi barındırma ve hukuki altyapı hazır olduktan sonra gelmeli. Ayrıntılar aşağıda.

## 1. KVKK: sağlık verisi (m.6)

**Durum:** 7499 sayılı Kanun (Resmî Gazete 12.03.2024, yürürlük 01.06.2024) m.6'yı yeniden düzenledi. Özel nitelikli verinin işlenmesi kural olarak yasaktır; ancak sayılan şartlardan biri varsa işlenebilir. Bu şartlar arasında açık rıza da, sağlık verisi için sır saklama yükümlülüğü altındaki kişiler ya da yetkili kurumlarca teşhis, tedavi ve bakım hizmetleri amacıyla işlenmesi de yer alır.

**Bizim için anlamı:**
- Biz ne sağlık kuruluşuyuz ne de sır saklama yükümlülüğü altında bir sağlık meslek mensubu. Kendi başımıza işlediğimiz her veri için tek sağlam dayanak **açık rıza**.
- Bir hastane ya da bakımevi bizi kullanırsa, veri sorumlusu kurum olur, biz **veri işleyen** oluruz. Kurum kendi işleme şartına (bakım hizmeti gibi) dayanabilir. Bizimle bir **veri işleme sözleşmesi** imzalamak zorunda olur ve güvenlik denetimi ister.
- "Demans" kelimesi ürünün her yerinde geçiyor. Yalnızca o kişinin bu üründe kayıtlı olması bile sağlık durumunu ifşa eder.
- **Ses kaydı ve yüz** kimlik doğrulama amacıyla işlenmedikçe biyometrik veri sayılmaz; ama yine kişisel veridir. Yüz bulanıklaştırma ve ses onayı doğru bir yaklaşım, yeterli değil.

**Maskeleme anonimleştirme değildir.** Sistemimiz isimleri `[KİŞİ]` gibi jetonlara çeviriyor ve bunları yerelde geri açabiliyor. Bu, KVKK açısından takma adlandırmadır. Ayrıca anlatılan anının kendisi ("1967 yazı, Kadıköy, babası gri fötr şapkalı, Adalar vapuru") başka bilgilerle birleşince kişiyi tanımlatabilir. Dolayısıyla fal'a giden içerik çoğu durumda hâlâ kişisel veri sayılır. Sunumda "anonim veri gönderiyoruz" dememeliyiz. Doğru ifade: "kimliği doğrudan belirleyen veriler gönderilmiyor".

## 2. Açık rızayı kim verir?

KVKK'da açık rıza belirli bir konuya ilişkin, bilgilendirilmeye dayanan ve özgür iradeyle açıklanan rızadır. Rızanın geçerli olması için kişinin **ayırt etme gücü** olmalı (TMK m.13).

| Durum | Kim rıza verir | Pratikte |
|---|---|---|
| Erken evre, ayırt etme gücü var | Kişinin kendisi | Rıza alınabilir. Yanında bir yakın ve kolaylaştırıcı olmalı, süreç belgelenmeli. |
| Orta/ileri evre, vasi atanmış (TMK m.405 kısıtlılık) | Vasi (kanuni temsilci) | Vasilik kararının bir kopyası istenmeli. |
| Orta/ileri evre, vasi yok | **Kimse geçerli rıza veremez** | Eş ya da çocuğun "babam adına onaylıyorum" demesi hukuken yeterli değil. Bu, bakımevlerinde en sık karşılaşılacak durum. |

**Sonuç:** Ürün kapsamını açıkça **erken evre** ile sınırlayalım. Synthetic Memories projesi de erken evre katılımcılarla çalıştı. Kurumda kullanımda rıza ehliyetini değerlendirme sorumluluğu kurumun hekimine ya da psikoloğuna bırakılmalı ve sözleşmeye yazılmalı. Aile tarafından girilen anılar (çocukların anlattıkları) aynı zamanda aile üyelerinin kişisel verisidir; onların rızası ayrıca alınmalı.

## 3. Yurt dışına aktarım (m.9) ve yurt içinde saklama

**Durum:** 2024 değişikliğiyle yurt dışına aktarım üç yola bağlandı:
- **Yeterlilik kararı:** ABD için böyle bir karar yok.
- **Uygun güvenceler:** Bunlardan en uygulanabiliri Kurul'un yayımladığı **standart sözleşme**. Standart sözleşmenin imza tamamlandıktan sonra **5 iş günü içinde** Kurum'a bildirilmesi gerekir. Bildirmemenin cezası ikinci el kaynaklara göre 2026 için yaklaşık 90 bin–1,8 milyon TL.
- **Arızi aktarım istisnaları:** Bunlar sürekli bir hizmet akışı için değil, tek seferlik durumlar için. Ürünümüzün temeline konamaz.

**Bizim için anlamı:**
- fal.ai ile Kurul'un standart sözleşmesini imzalamamız gerekir. fal'ın Türkçe standart sözleşmeyi imzalayıp imzalamayacağı **belirsiz**; bu, ürünün en büyük operasyonel riski.
- OpenRouter üzerinden Gemini'ye giden metin de aktarım zincirine girer. fal'ın alt işleyenleri de ayrıca incelenmeli.
- **Kamu hastaneleri:** 2019/12 sayılı Bilgi ve İletişim Güvenliği Tedbirleri Genelgesi, sağlık kayıt bilgileri gibi kritik verilerin yurt içinde depolanmasını istiyor. Uygulama rehberi (güncel sürüm 1.1, Siber Güvenlik Başkanlığı) kamu kurumlarında yurt dışı bulutu fiilen kapatıyor. Mevcut mimariyle kamu hastanesine girmek **mümkün değil**.

**Teknik karşılığı:**
- Kurumsal sürüm için **yurt içinde çalışan model seçeneği** gerekli: açık ağırlıklı görsel ve video modelleri kurumun kendi sunucusunda ya da Türkiye'deki bir bulutta çalışmalı. fal yalnızca aile sürümünde ve açık rızayla kullanılmalı.
- Kayıtlar şu an yerelde ama şifresiz. Kurumsal satıştan önce disk ya da dosya düzeyinde şifreleme şart.

## 4. VERBİS

Kurul'un 04.09.2025 tarihli ve 2025/1572 sayılı kararı (Resmî Gazete 01.10.2025) ile ana faaliyeti özel nitelikli kişisel veri işlemek olan veri sorumlularının VERBİS kayıt muafiyeti daraltıldı. Yıllık çalışan sayısı 10'dan ve yıllık mali bilanço 10 milyon TL'den az olanlar muaf kalıyor. Diğerleri için genel eşik 50 çalışan ve 100 milyon TL olarak sürüyor.

- Biz şirketleşirsek ana faaliyetimiz özel nitelikli veri işlemek sayılabilir. 10 kişinin altında muafız, ama büyüyünce kayıt zorunlu olur.
- Muafiyet sadece kayıt yükümlülüğünü kaldırır. Aydınlatma, veri güvenliği, başvurulara cevap verme ve veri ihlali bildirimi yükümlülükleri yine geçerlidir.

## 5. Tıbbi cihaz mı, değil mi?

Türkiye'nin Tıbbi Cihaz Yönetmeliği (2021) AB'nin MDR'ı ile uyumludur. Bir yazılımın tıbbi cihaz olup olmadığını, ne yaptığı değil **ne iddia ettiği** belirler (MDCG 2019-11). Teşhis, önleme, izleme, tedavi ya da hastalığı hafifletme amacı varsa yazılım tıbbi cihazdır. Tıbbi iddiası olmayan genel sağlıklı yaşam ürünleri ise kapsam dışıdır.

| Söylersek | Sonuç |
|---|---|
| "Demans tedavisi", "bilişsel gerilemeyi yavaşlatır", "terapötik etkinlik" | Tıbbi cihaz. Sınıflandırma, teknik dosya, klinik değerlendirme, ÜTS kaydı; gerekirse onaylanmış kuruluş. Aylar sürer, ciddi maliyetlidir. |
| "Anı paylaşımı ve sohbet aracı", "yaşam öyküsü atölyesi", "aile hafızası" | Tıbbi cihaz değil. Google Arts & Culture'ın Synthetic Memories'i de "arts & health" etkinliği olarak konumlanıyor. |

Bu ayrım sadece pazarlamaya değil arayüze de yansımalı. README'deki "terapinin tamamlanması" gibi ifadeler gözden geçirilmeli; reklam ve sunumlarda sağlık beyanından kaçınılmalı.

## 6. Etik ve klinik risk: sahte anı

Bu bölüm hukuktan daha önemli olabilir, çünkü klinisyenlerin ilk sorusu bu olacak.

- MIT Media Lab'in CHI 2025'te yayımlanan çalışmasında (Pataranutaporn, Loftus ve diğerleri, 200 katılımcı) yapay zekâ ile düzenlenmiş görseller ve özellikle bu görsellerden üretilen videolar **sahte anıları 2 kata kadar artırdı** ve bu sahte anılara duyulan güveni de yükseltti. Bu çalışma sağlıklı yetişkinlerle yapıldı. Demans yaşayan kişiler büyük olasılıkla daha savunmasız.
- Bizim ürünümüz tam olarak görsel üretip videoya çeviriyor. Riskin en yüksek olduğu yerdeyiz.
- Bakımevinde kafa karışıklığı, sanrı ya da ajitasyon yaşayan biri için "babanın vapurdaki görüntüsü" sakinleştirici değil, tetikleyici olabilir.

**Hafifletici önlemler** (bazıları zaten var):
- **Belirsiz estetik:** Rüyamsı görünüm ve net olmayan yüzler. Var, ama #5'teki ölçümlere göre yüzler hâlâ fazla net çıkabiliyor.
- **Birlikte üretim:** Görseli kişi seçer ve düzeltir. Var.
- **"Sentetik anı" etiketi:** Her görselde ve filmde görünmeli. Henüz yok (#5, #10).
- **Kolaylaştırıcı şartı:** Ürün kişi tek başına kullanmak için değil, eğitimli biri eşliğinde kullanılmak için tasarlanmalı.
- **Kullanılmaması gereken durumlar:** Sanrısı olan, ajite ya da ileri evrede olan kişilerle kullanılmamalı. Sıkıntı belirtisinde oturumu durdurma kuralı olmalı.
- **Anlatılmayanı ekleme kuralı:** Modelin anlatılmayan olay ya da kişi eklememesi. Var (kart prompt'u), test edilmeli.

## 7. Kliniklerde sorun çıkar mı?

Evet, büyük olasılıkla çıkar. Beklenen itirazlar ve gerçekçi cevapları:

| İtiraz | Kimden | Bugün cevabımız | Ne gerekiyor |
|---|---|---|---|
| "Klinik kanıt var mı?" | Hekim, psikolog | Yok. Synthetic Memories'in vaka çalışmaları var, randomize çalışma yok. | Üniversite iş birliğiyle küçük bir pilot ve etik kurul onayı (girişimsel olmayan klinik araştırmalar etik kurulu) |
| "Veri yurt dışına mı gidiyor?" | Bilgi işlem, KVKK sorumlusu | Evet, maskelenmiş ama gidiyor. | Yurt içi model seçeneği; fal ile standart sözleşme |
| "Sahte anı oluşturmaz mı?" | Psikiyatrist, nöropsikolog | Rüyamsı estetik ve birlikte üretim var, ölçülmedi. | Etiket, kolaylaştırıcı protokolü, kullanılmaması gereken durumlar listesi |
| "Rızayı kim veriyor?" | Hukuk birimi | Belirsiz. | Erken evre sınırı, rıza akışı, vasi belgesi |
| "Hangi standarda uygun?" | Satın alma | Hiçbiri yok. | ISO 27001 yolu, sızma testi, veri işleme sözleşmesi şablonu |
| "Personel kullanabilir mi?" | Hemşire, bakım personeli | Arayüz MVP düzeyinde. | Sade arayüz, eğitim, 10 dakikalık oturum akışı (#10) |
| "Ne kadar, kim ödüyor?" | Yönetim | Anı başına ~$0.55 fal maliyeti biliniyor, fiyatlandırma yok. | Kurum başı aylık abonelik modeli |

**Kamu hastaneleri:** Yurt dışı veri, kamu ihale süreci ve bilgi güvenliği denetimleri nedeniyle kısa ve orta vadede gerçekçi değil.

**Özel hastaneler:** KVKK ekipleri güçlüdür, sözleşme ve denetim ister. Kanıt ve yurt içi barındırma olmadan alım yapmazlar. Orta-uzun vadeli hedef.

**Özel bakımevleri ve huzurevleri:** Karar hızlıdır, bütçe küçüktür, personelin dijital yetkinliği düşüktür. Vasisi olmayan orta-ileri evre sakin sayısı yüksektir. Rıza sorunu en çok burada yaşanır.

## 8. Kime satmalıyız?

**Aşama 1 (şimdi – 6 ay): tıbbi olmayan konum, düşük regülasyon**

| Müşteri | Neden | Dikkat |
|---|---|---|
| **Aileler** (yaşlı ebeveyni olan yetişkin çocuklar) | Karar verici ve ödeyici aynı kişi. Ürün "aile hafızası" olarak demans dışı yaşlılara da açılabilir; böylece sağlık verisi zorunlu olarak işlenmez. | Ebeveynin kendi rızası; aile üyelerinin verisi |
| **Belediyelerin yaşlı ve Alzheimer gündüz merkezleri** | Etkinlik ve sosyal programları var, yenilikçi projelere açıklar, sosyal sorumluluk görünürlüğü sağlar. | Kamu kurumu: veri yurt içinde istenebilir. Pilot ve hibe yoluyla, etkinlik aracı olarak. |
| **Alzheimer dernekleri ve hasta-yakını grupları** | Güven, kullanıcıya erişim, geri bildirim | Gelir değil kanal |
| **Müzeler ve kültür kurumları** | Synthetic Memories'in yolu bu oldu (müzeler, kültür kurumları, okullar). Atölye formatı tıbbi değil. | Etkinlik başına ücret |

**Aşama 2 (6–18 ay): kanıt ve kurumsal altyapı**
- Bir üniversitenin geriatri, nöroloji ya da psikiyatri bölümüyle etik kurul onaylı küçük bir pilot. Ölçüt: oturum içi duygu durumu, katılım, aile memnuniyeti. "Tedavi eder" değil, "katılımı artırır" gibi dikkatli sonuçlar.
- Özel bakımevi zincirleri: yurt içi barındırma ve veri işleme sözleşmesiyle, rıza ehliyeti değerlendirmesi kurumda.

**Aşama 3 (18 ay+): sağlık kurumları**
- Özel hastanelerin psikiyatri, nöroloji ve ergoterapi birimleri. Kanıt ve yurt içi modellerle.
- Tıbbi iddia gerekirse tıbbi cihaz yolu (sınıflandırma ve teknik dosya). Gerekmezse etkinlik aracı olarak kalmak daha hızlı.
- Kamu hastaneleri ancak tamamen yurt içinde çalışan bir sürümle ve ihale süreciyle.

**Satmamamız gerekenler (şimdilik):**
- "Demans tedavisi" iddiasıyla herhangi bir kurum
- Vasisi olmayan orta-ileri evre hastalar için bakımevi kullanımı
- Kamu hastaneleri

## 9. Yapılacaklar listesi

**Hukuk ve süreç**
- [ ] KVKK alanında çalışan bir avukatla bu belgenin gözden geçirilmesi
- [ ] fal.ai'a veri işleme sözleşmesi ve KVKK standart sözleşmesi talebi; alt işleyen listesi, saklama süresi ve bölge bilgisi
- [ ] Aydınlatma metni ve açık rıza formunun avukat kontrolü (taslaklar: [`aydinlatma-ve-riza.md`](aydinlatma-ve-riza.md))
- [ ] Kurumlar için veri işleme sözleşmesi şablonu
- [ ] Veri ihlali müdahale planı (72 saat içinde Kurul'a bildirim)
- [ ] Şirketleşme durumunda VERBİS değerlendirmesi

**Ürün ve teknik**
- [ ] Konumlandırma: README ve arayüzde tıbbi iddia içeren ifadelerin temizlenmesi
- [ ] Arayüzde rıza akışı: kim rıza veriyor (kişi/vasi), ehliyet beyanı, vasilik belgesi alanı, aile üyesinin rızası
- [ ] Her görsel ve filmde görünür "sentetik anı" etiketi
- [ ] Yerel kayıtların şifrelenmesi; silme talebinde tüm kayıt ve medyanın silinmesi
- [ ] Kurumsal sürüm için yurt içi model seçeneği (açık ağırlıklı görsel ve video modelleri)
- [ ] fal tarafında saklama süresini en aza indiren ayar
- [ ] Kolaylaştırıcı protokolü: oturum akışı, durdurma kuralları, kullanılmaması gereken durumlar

**Kanıt**
- [ ] Üniversite iş birliği ve etik kurul başvurusu için kısa bir araştırma önerisi
- [ ] Sahte anı riskinin ölçülmesi için pilot tasarımı (oturum sonrası takip)

## Kaynaklar

- [KVKK: Özel Nitelikli Kişisel Verilerin İşlenme Şartları](https://www.kvkk.gov.tr/Icerik/8364/Ozel-Nitelikli-Kisisel-Verilerin-Islenme-Sartlari)
- [KVKK: Standart Sözleşmeler](https://www.kvkk.gov.tr/Icerik/7929/Standart-Sozlesmeler)
- [KVKK Kamuoyu Duyurusu: VERBİS istisna kriteri (2025)](https://kvkk.gov.tr/Icerik/8388/KAMUOYU-DUYURUSU)
- [7499 sayılı Kanun ile m.6 ve m.9 değişikliklerine ilişkin değerlendirme (Hukuki Haber)](https://www.hukukihaber.net/kvk-kanununda-ozel-nitelikli-kisisel-verilerin-islenmesi-ve-yurt-disina-veri-aktarimi-kapsaminda-yapilan-degisikliklere-iliskin-degerlendirmeler)
- [Standart sözleşme bildirim yükümlülüğü ve yaptırımları (Cott Group)](https://cottgroup.com/tr/blog/kvkk-gdpr/item/standart-sozlesme-bildirim-yukumlulugu-ve-yaptirimlari)
- [KVKK 2026 değerlendirmesi (Gün + Partners)](https://gun.av.tr/media/uirdjt3w/fikir-liderligi-kvkk-2026.pdf)
- [Kişisel Sağlık Verileri Hakkında Yönetmelik değişikliği, 03.12.2025](https://www.alomaliye.com/2025/12/03/kisisel-saglik-verileri-hakkinda-yonetmelikte-degisiklik-03-12-2025/)
- [2019/12 sayılı Bilgi ve İletişim Güvenliği Tedbirleri Genelgesi](https://www.alomaliye.com/2019/07/06/bilgi-ve-iletisim-guvenligi-tedbirleri-2019-12/)
- [Bilgi ve İletişim Güvenliği Rehberi (Siber Güvenlik Başkanlığı)](https://cdn.siberguvenlik.gov.tr/public/docs/bg_rehber.pdf)
- [MDCG 2019-11: Yazılımın tıbbi cihaz olarak nitelendirilmesi ve sınıflandırılması](https://health.ec.europa.eu/document/download/b45335c5-1679-4c71-a91c-fc7a4d37f12b_en)
- [Synthetic Human Memories: AI-Edited Images and Videos Can Implant False Memories (CHI 2025)](https://arxiv.org/abs/2409.08895)
- [MIT Media Lab: AI false memories projesi](https://www.media.mit.edu/projects/ai-false-memories/overview/)
- [Synthetic Memories (Domestic Data Streamers)](https://www.syntheticmemories.net/)
