# Yöntem

Hesaplamaları Python yapar; model yalnızca hesaplanan sonuçları yorumlar.

## 1. Veri çekme

Her terim × kaynak için iki seri çekilir:

| Seri | Dönem | Amaç |
|---|---|---|
| `main` | önceki 28 gün + yakın 28 gün (günlük) | dönemsel karşılaştırma |
| `yoy` | geçen yılın aynı döneminden bugüne (Google Trends'te haftalık) | yıllık karşılaştırma |

Bitiş tarihi, geç yayımlanan veriyi dışlamak için bugünden 2 gün öncedir. "Bugün" pazarın saat dilimine göre
hesaplanır (`window.timezone`, varsayılan Europe/Istanbul); böylece Colab (UTC) ve yerel bilgisayar aynı dönemi
kullanır. Google Trends günleri de aynı saat dilimine göre istenir. Geçen yılın dönemi yakın dönemin
**364 gün** (52 hafta) öncesidir; böylece haftanın günleri hizalı kalır (hafta sonu etkisi karışmaz).

Her çalıştırma, üretildiği ortamı da kaydeder (git commit, Python ve paket sürümleri); ayrıntı:
[ciktilar.md](ciktilar.md). Her istek `manifest.json`'a kaynak, terim, sorgu, dönem, çekilme zamanı (UTC), HTTP kodu, deneme sayısı ve durumla
yazılır; ham yanıt `raw/` altında olduğu gibi saklanır; ayrıntılı istek kaydı `run.log`'dadır.

### İstek durumları

| Durum | Anlamı |
|---|---|
| `ok` | Veri geldi |
| `empty` | İstek başarılı, kaynak veri döndürmedi |
| `not_found` | Terim/makale kaynakta yok (ör. Vikipedi 404) |
| `error` | Bağlantı, zaman aşımı, hız sınırı (429), beklenmeyen yanıt — mesaj kaydedilir |
| `skipped` | Bu terim için o kaynağa sorgu tanımlı değil |

Geçici hatalarda (zaman aşımı, 429, 5xx) artan beklemeyle tekrar denenir; sunucu `Retry-After` verirse ona uyulur.
Bir kaynak art arda N istekte 429 alırsa kalan istekler denenmez ve "Denenmedi" olarak kaydedilir
(`stop_after_consecutive_429`).

### Önbellek

Aynı veri 24 saat içinde kaynaktan tekrar çekilmez (`cache.ttl_hours`). Anahtar: kaynak tipi + veriyi etkileyen
ayarlar (proje, bölge, dil, örnek sayısı) + sorgu + başlangıç/bitiş tarihi. Veri günlük ve dönem bitişi bugünden
2 gün önce olduğu için aynı gün içinde değişmez; ertesi gün dönem kayar ve anahtar kendiliğinden değişir.
Yalnızca eksiksiz başarılı yanıtlar saklanır; hata/429/boş yanıt ve kısmi sonuçlar (ör. Vikipedi proje toplamı
alınamadı) sonraki çalıştırmada yeniden denenir. Anahtara kod sürümü de girer; veri işleme değiştiğinde eski kayıtlar
kullanılmaz. Süresi dolan kayıtlar her çalıştırmanın başında diskten silinir (önbellek birikmez); eski çalıştırma
klasörleri `trendpipe clean --keep N --yes` ile temizlenir (`data/sample` korunur). Önbellekten gelen
sonuç `manifest.json`'da `from_cache`, ilk `fetched_at` ve `cache_origin_run` ile işaretlenir; ham yanıt yeni
çalıştırmanın klasörüne de yazılır. `--refresh` önbelleği yok sayar.

## 2. Eksik veri: asla sıfır sayılmaz

- Gelmeyen gün **eksik**tir. Bir pencerede günlerin %80'inden azı varsa değişim hesaplanmaz (`insufficient_data`).
- **Kaynak kesintisi:** bir kaynağın tüm terimlerinde aynı gün eksikse bu kaynağın kendi kesintisidir; o günler
  paydadan çıkarılır (en az 3 başarılı seri gerekir).
- **Google Trends 0 değeri:** Google'a göre "bu terim için yeterli veri yok" demektir → eksik sayılır
  (`analysis.zero_is_missing`).
- **Vikipedi:** görüntülenmesi olmayan günü hiç döndürmez → eksik sayılır (temkinli yaklaşım).
- **Kaynağın genel hacmi:** değer kaynağın o günkü toplamına oranlanır (`analysis.normalize_by_norm`):
  Vikipedi'de projenin toplam insan görüntülemesine (milyonda), GDELT'te izlenen toplam habere (10.000'de).
  Böylece kaynağın genel trafiğindeki değişim (ör. Vikipedi'nin yıllık trafik düşüşü) terim değişimi sanılmaz.
  Toplamı çok düşük günler bozuk sayılıp çıkarılır.

## 3. Karşılaştırmalar

**Dönemsel:** yakın dönem günlük ortalaması ↔ önceki dönem günlük ortalaması → `pct_change`.

**Yıllık:** yakın dönem ↔ geçen yılın aynı dönemi → `yoy_pct_change`. İki dönem **aynı seriden** alınır (Google
Trends'te ölçekleme istek başına yapıldığı için şart). Haftalık seride yalnızca 7 günü de pencereye düşen haftalar
sayılır (28 günlük pencerede 3–4 hafta).

Her iki karşılaştırmada bir değişimin "belirgin" sayılması için **iki koşul** birlikte aranır:
- yüzde değişim en az ±%15 (`analysis.flat_threshold_pct`), **ve**
- değişim günden güne olağan dalgalanmadan ayırt edilebilir: Welch t istatistiği |t| ≥ 2
  (`analysis.min_t_stat`; `pop_t_stat`, `yoy_t_stat`). Ardışık günler birbirine bağlı olduğundan test iyimserdir;
  bu yüzden tek başına değil, yüzde eşiğiyle birlikte kullanılır. Haftalık yıllık seride (3-4 nokta) test
  uygulanmaz, yalnız yüzde eşiği geçerlidir.

Bu eşikler **kullanılan filtrelerdir, güvenilirlik garantisi değildir**: %15 ve |t| ≥ 2 belirgin olmayan
değişimleri elemek için seçilmiş pratik sınırlardır; bir değişimin gerçek ya da kalıcı olduğunu kanıtlamaz.

Ayrıca:
- ortalamalar düşük hacim eşiğinin altındaysa → "düşük hacim — güvenilir değil" (`analysis.low_volume`)

## 4. Etiket (`trend_label`)

Giyimde ilgi mevsimle değişir (palto Kasım'da artabilir). Dönemsel artış tek başına trend demek değildir; yıllık
karşılaştırma, artışın geçen yılın aynı dönemine göre yüksek mi benzer mi olduğunu gösterir. **Yalnızca bir önceki
yılla karşılaştırıldığı için bu, çok yıllı mevsimsellik kanıtı değildir**; etiketler ve raporlar yalnızca ölçüleni
söyler, "mevsimsel" ya da "her yıl görülen" demez (devir listesi madde 7; denetim bu ifadeleri reddeder).

| Dönemsel | Yıllık | Etiket (görünen ad) | Kimlik (`trend_label`) |
|---|---|---|---|
| artış | artış | **artış, geçen yıldan yüksek** | `sezon_ustu_artis` |
| artış | değişim yok | artış, geçen yılla benzer düzey | `mevsimsel_artis` |
| artış | düşüş | artış, geçen yıldan düşük | `mevsimsel_artis_gecen_yildan_zayif` |
| değişim yok | artış | geçen yıla göre yüksek (son dönemde sabit) | `yillik_artis` |
| düşüş | düşüş | **düşüş, geçen yıldan düşük** | `sezon_alti_dusus` |
| düşüş | değişim yok | düşüş, geçen yılla benzer düzey | `mevsimsel_dusus` |
| düşüş | artış | düşüş, geçen yıldan yüksek | `mevsimsel_dusus_gecen_yildan_guclu` |
| değişim yok | değişim yok | belirgin değişim yok | `degisim_yok` |
| — | hesaplanamadı | artış/düşüş (geçen yılla karşılaştırılamadı) | `artis_yillik_bilinmiyor`, `dusus_yillik_bilinmiyor` |

Kimlikler, çıktıyı okuyan kodu bozmamak için eski adlarıyla kaldı; anlamları sağdaki görünen addır.

Düşük hacim, hesaplanamadı ve veri yok durumları etiket olarak aynen geçer.

## 5. Model yorumu

1. Python, **aday listesini**, kanıtları ve sınırları hazırlar. **Pazar (Türkiye) kararı yalnızca ana kaynaktan
   çıkar** (`analysis.primary_source`, şu an Google Trends TR). Aday = ana kaynağın artış ya da düşüş etiketi
   taşıyan satırı; terim başına en fazla bir aday. Ana kaynak "belirgin değişim yok" diyorsa bu bir karardır ve
   başka kaynaktaki artış onun yerine geçmez; ana kaynağın verisi yetersizse ya da hiç yoksa diğer kaynaklar
   otomatik olarak yerine konmaz, terim için karar verilmez. Diğer kaynaklar (Türkçe Vikipedi: dil temelli,
   İngilizce Vikipedi: dünya geneli) yalnızca bağlamdır; ana kaynakla ters yönde olanlar `conflict` olarak işaretlenir
   (`analysis.json` → `decisions`). Her adayın ürün önerisi tonu (`ÖNERİ`) etikete göre Python'da belirlenir.
2. Model (Ollama), bir **JSON şemasına** uyan yanıtla görev belgesindeki dört soruyu yanıtlar: öne çıkanlar + neden
   (1), destekleyen ölçüm ve dönem — `dayanak` (2), ürün seçimine katkı (3), söyleyemediklerimiz (4); ayrıca kısa özet.
3. Yanıt denetlenir (`trendpipe/checks.py`):
   - öne çıkanlar yalnızca aday listesinden mi; ürün önerileri yalnızca seçilen terimler için mi; terim tekrarı var mı
   - mevsimsellik iddiası var mı: "sezon üstü/altı", "mevsimsel artış/düşüş", "her yıl görülen" gibi ifadeler hiçbir
     etikette kabul edilmez (tek yıllık karşılaştırma mevsimsellik kanıtı değildir; devir listesi madde 7)
   - hesaplanan sonuçlarda olmayan yüzde ya da analiz dönemlerinde olmayan tarih var mı
   - her yüzde, yazıldığı öğenin kaydıyla (terim + kaynak), doğru ölçümle (dönemsel / yıllık) ve doğru yönle
     eşleşiyor mu; yer değiştirmiş, başka terime ait ya da işareti ters yüzdeler reddedilir (devir listesi
     madde 2). `%` olmadan ölçüm adının ardından yazılan değerler ("yakın dönem: -40,4") ve söyleyemediklerimiz
     bölümündeki sayılar da aynı kuralla denetlenir. İşaretsiz ve yön kelimesi olmayan bir değer yalnızca mutlak
     değeriyle karşılaştırılabilir. Raporda sayı ve tarihler ayrıca Python'un kaydından "Python hesabı" satırı
     olarak yazılır.
   - hesaplanan yönle çelişen artış/düşüş iddiası var mı; "geçen yıl" ifadeleri ayrıca yıllık yönle karşılaştırılır
   - düşüş / geçen yıldan düşük etiketli terime "öne çıkar" önerisi var mı
   - verisi olan kaynak için "veri yok" ya da verisi olmayan kaynak kanıt olarak gösterilmiş mi
   - kaynaklar sayısal olarak karşılaştırılmış mı; satış/stok/ciro gibi veride olmayan metrik var mı; İngilizce kelime
4. Sorun varsa sorunlar modele geri bildirilip **bir kez daha** yanıt istenir (öz-düzeltme). En az sorunlu yanıt
   kullanılır; kalan sorunlar raporun başında ⚠️ ile listelenir.
5. Rapor (`interpretation.md`) Python tarafından oluşturulur. 2. sorunda modelin yanıtının yanına Python'un hesabı
   eklenir; raporun sonundaki tüm sonuç tablosu modelden bağımsızdır.

## 6. Sağlamlık

- Bir kaynak beklenmeyen bir hata verse de çalıştırma yarıda kalmaz; o istek `error` olarak kaydedilir.
- Google Trends'te yalnızca geçici hatalarda (429, zaman aşımı, bağlantı, 5xx) beklenip tekrar denenir; kalıcı
  hatalarda (ör. 400) beklenmez.
- Ayar dosyasındaki kaynak ayarlarının hem adı hem türü denetlenir (ör. `samples: "iki"`, `geo: turkiye`).
- `interpret`, yorumdan önce analizi güncel kodla yeniden yapar; eski bir sürümün analizi kullanılmaz.
- Aynı saniyede başlayan iki çalıştırma birbirinin klasörünü ezmez (`-2` eki).

## 7. Bilinen sınırlar

- Göreli ilgi ve bilgi merakı ölçülür; satış, stok, fiyat veya talep verisi yoktur.
- Google Trends resmi değildir (pytrends) ve örnekleme kullanır; aynı sorgu biraz farklı değer verebilir.
- Sorgu seçimi sonucu etkiler (ör. "Palto" için `kaşe kaban`).
- Yıllık karşılaştırma tek bir önceki yıla dayanır.
- İngilizce Vikipedi dünya geneli ilgiyi gösterir; Türkiye'ye özgü değildir.
- Vikipedi görüntülemesi makale başlığına göre sayılır; başlık bir yönlendirme sayfasıysa yalnızca yönlendirmenin
  görüntülemesi gelir. `config.yaml`'daki başlıklar asıl makale başlığı olmalıdır.
