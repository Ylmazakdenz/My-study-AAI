# Ölçüm ve öğrenme

Bu belge iki şeyi anlatır: (1) model yanıtını denetleyen kodun (`checks.py`) ne kadar iyi çalıştığının ölçümü,
(2) sistemin hatalarından öğrenmesini sağlayan ders hafızası. Komutlar `trend_analysis` klasöründe çalışır.

## 1. Denetim ölçümü — `trendpipe eval checks`

Ağ ve model gerekmez. Gerçek çalıştırmalardaki doğru yanıtlardan (Python'un kurduğu kurallı yanıt + denetimden
geçmiş gerçek `llama3.1:8b` yanıtı) 13 bilinen hata türünde sistemli olarak hatalı yanıtlar üretilir (mutasyon testi)
ve denetimin her türü yüzde kaçında yakaladığı ölçülür. Ayrıca 8 türde zararsız değişiklik (sıra, eş anlamlı fiil,
farklı yüzde yazımı, doğru olumsuz ifade, ek çekince…) yapılır; denetimin bunları **kabul etmesi** beklenir. Oranlar
Wilson %95 güven aralığıyla verilir (küçük örneklemde normal yaklaşımdan güvenilir).

### Sonuç (06.12.2026; çalıştırmalar 20261120-212027 ve 20261206-135539)

| | Ölçümden önceki denetim | Düzeltilmiş denetim |
|---|---|---|
| Hata yakalama | 127/137 = %92,7 (%87,1–%96,0) | **137/137 = %100 (%97,3–%100)** |
| Yanlış red | 0/40 = %0 (%0–%8,8) | **0/40 = %0 (%0–%8,8)** |

Ölçüm ilk çalıştırıldığında üç gerçek açık buldu; üçü de düzeltildi ve regresyon testi eklendi
(`tests/test_evaluation_lessons.py`):

1. **"+%85,9" biçimi:** İşaret `%`'den önce yazılınca (06.12'de modelin kendi kullandığı biçim) sayı işaretsiz
   okunuyordu; ters işaretli değer (-%85,9) geçiyordu. Yakalanma 9/12 → 12/12.
2. **Terim adı geçmeyen yıllık iddia:** Öğenin içinde "…; ilgi geçen yılın aynı döneminden yüksek" gibi terim adı
   geçmeyen parça hiç denetlenmiyordu. 06.12 canlı çalıştırmasındaki gerçek Kazak hatasının bu biçimi kaçardı.
   Yakalanma 0/4 → 4/4.
3. **Yön başka kaynaktan kabul ediliyordu:** Palto Türkiye'de artarken Türkçe Vikipedi'deki düşüş "azaldı" iddiasını
   geçiriyordu (madde 1'in denetimdeki karşılığı eksikti). Artık öğenin yönü yalnızca kendi aday satırıyla
   karşılaştırılıyor. Yakalanma 7/10 → 10/10.

Sınırlar: Hata türleri bizim tanımladığımız türlerdir; %100 bu türler içindir, yeni bir hata biçimi yine kaçabilir.
Oranlar gerçek model hatalarının sıklığını değil, denetimin her türe duyarlılığını gösterir. Ölçüm her değişiklikte
testlerle tekrarlanır: denetim zayıflarsa test kırılır.

## 2. Ders hafızası (öğrenme mekanizması)

Denetim bir yanıtı reddettiğinde (ya da düzeltme turu gerektiğinde) hatanın **türü** kalıcı bir ders olarak
kaydedilir (`data/lessons/lessons.json`, yerel, Git dışı). Sonraki yorumlarda en sık/en yeni dersler isteme eklenir.
Ders iki parçadır: genel kural + o çalıştırmanın **güncel verisinden** somut uyarı. Örnek (06.12 Kazak hatasından):

> 'Geçen yıldan yüksek/düşük' yalnızca etiketi bunu söyleyen terim için yazılır… Bu çalıştırmada 'geçen yıldan
> yüksek' YAZILAMAZ: Kazak (yıllık %+6,4, artış, geçen yılla benzer düzey); Trençkot (yıllık %-11,9, …).

Kurallar: Dersi model değil denetim (Python) üretir; sayılar her çalıştırmada yeniden hesaplanır, eski sayı isteme
girmez; ayar dosyasından kapatılabilir (`learning.enabled: false`). `interpretation.json` her yorumda hangi derslerin
kullanıldığını (`lessons_used`) ve hangi derslerin öğrenildiğini (`lessons_learned`) kaydeder.

```bash
trendpipe lessons list                                        # hafızadaki dersler
trendpipe lessons learn --run data/sample/20261206-135539     # kayıtlı bir yorumdan öğren
trendpipe lessons clear --yes                                 # hafızayı sil
```

## 3. Model güvenilirliği ve dersin etkisi — `trendpipe eval model`

Ollama gerekir. Kayıtlı çalıştırmalarda yorum `--repeats` kez tekrarlanır; ilk denemede kabul oranı, düzeltme
turundan sonra kabul oranı, ilk denemedeki hata türleri ve süre ölçülür. `--lessons both` aynı ölçümü ders hafızası
kapalı ve açık yapar; fark, öğrenmenin etkisidir. Ders hafızası boşsa dersler bu çalıştırmaların kayıtlı
yorumlarından geçici olarak çıkarılır (hafızaya yazılmaz; deney sırasında yeni ders öğrenilmez).

```bash
trendpipe eval model --runs 20261206-135539 --repeats 5 --lessons both     # ~15-20 dk (llama3.1:8b, M4)
```

Rapor: `data/eval/model-<zaman>/report.md` ve `report.json`. Sonuçlar rapora (ve bu belgeye) eklenecek.
