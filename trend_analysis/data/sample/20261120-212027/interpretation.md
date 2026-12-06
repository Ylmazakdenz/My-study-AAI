# Trend yorumu

- Model: `llama3.1:8b` (Ollama), sıcaklık 0.2 — 2026-12-06T11:03:11+00:00 — 79.71 sn, 1 deneme (kullanılan: 1)
- Çalıştırma: `20261120-212027` — yakın dönem 2026-10-22 → 2026-11-18, geçen yılın aynı dönemi 2025-10-23 → 2025-11-19
- Tutarlılık kontrolü: ✅ Yanıt hesaplanan sonuçlarla tutarlı.

## Özet

Palto ve Kazak trend olarak yükseliyor, Bot / Çizme ilgi izlenmeli, Trençkot ise düşüşe devam ediyor.

## 1. Öne çıkan terimler

- **Palto** (Google Trends) — *artış, geçen yıldan yüksek*: Yakın dönemde önceki döneme göre arttı ve geçen yılın aynı döneminden yüksek.
- **Kazak** (Google Trends) — *artış, geçen yıldan yüksek*: Yakın dönemde önceki döneme göre arttı ve geçen yılın aynı döneminden yüksek.
- **Bot / Çizme** (Google Trends) — *geçen yıla göre yüksek (son dönemde sabit)*: İlgi geçen yılın aynı döneminden yüksek, yakın dönemde belirgin artış yok.
- **Trençkot** (Google Trends) — *düşüş, geçen yılla benzer düzey*: Yakın dönemde azaldı, geçen yılın aynı dönemiyle benzer düzeyde.

## 2. Destekleyen ölçüm ve dönem

- **Palto** (Google Trends): Google Trends, yakın dönem: %72,1, yıllık: %33,1
  - *Python hesabı:* **Palto — Google Trends**: artış, geçen yıldan yüksek. Dönemsel (göreli ilgi, 0-100): günlük ortalama 35,4 (24.09.2026–21.10.2026) → 61,0 (22.10.2026–18.11.2026), %+72,1. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (23.10.2025–19.11.2025) 53,3 → bu yıl 71,0, %+33,1 (haftalık veri).
- **Kazak** (Google Trends): Google Trends, yakın dönem: %28,6, yıllık: %15,7
  - *Python hesabı:* **Kazak — Google Trends**: artış, geçen yıldan yüksek. Dönemsel (göreli ilgi, 0-100): günlük ortalama 49,0 (24.09.2026–21.10.2026) → 63,1 (22.10.2026–18.11.2026), %+28,6. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (23.10.2025–19.11.2025) 68,0 → bu yıl 78,7, %+15,7 (haftalık veri).
- **Bot / Çizme** (Google Trends): Google Trends, yakın dönem: %15,7, yıllık: %65,3
  - *Python hesabı:* **Bot / Çizme — Google Trends**: geçen yıla göre yüksek (son dönemde sabit). Dönemsel (göreli ilgi, 0-100): günlük ortalama 54,0 (24.09.2026–21.10.2026) → 62,5 (22.10.2026–18.11.2026), %+15,7. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (23.10.2025–19.11.2025) 39,3 → bu yıl 65,0, %+65,3 (haftalık veri).
- **Trençkot** (Google Trends): Google Trends, yakın dönem: -40,4, yıllık: -1,4
  - *Python hesabı:* **Trençkot — Google Trends**: düşüş, geçen yılla benzer düzey. Dönemsel (göreli ilgi, 0-100): günlük ortalama 70,9 (24.09.2026–21.10.2026) → 42,2 (22.10.2026–18.11.2026), %-40,4. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (23.10.2025–19.11.2025) 49,0 → bu yıl 48,3, %-1,4 (haftalık veri).

## 3. Ürün seçimine olası katkı

- **Palto**: İlgi geçen yılın aynı döneminin de üzerinde, öne çıkarmayı destekleyebilir.
- **Kazak**: İlgi geçen yılın aynı döneminin de üzerinde, öne çıkarmayı destekleyebilir.
- **Bot / Çizme**: İlgi izlenmeli, yakın dönemde belirgin artış yok ama ilgi geçen yılın aynı döneminden yüksek.
- **Trençkot**: İlgi azalıyor, geçen yılın aynı dönemiyle benzer düzeyde, öne çıkarmak için erken.

## 4. Bu veriyle söyleyemediklerimiz

- Hırka
- Kot pantolon
- Trençkot
- Palto
- Kazak
- Bot / Çizme

**Sistem notları (Python):**

- Türkçe Vikipedi: Trençkot, Palto, Hırka, Kazak, Kot pantolon, Bot / Çizme için hacim çok düşük (günlük ortalama 1,4–7,7 görüntüleme); değişimler güvenilir değil.
- Google Trends değerleri her terim için kendi zirvesine göre 0-100 arasında ölçeklenir; yalnızca aynı terimin dönemleri karşılaştırılabilir. Google aramaların bir örneklemini kullandığı için aynı sorgu tekrarlandığında değerler biraz değişebilir.
- İngilizce Vikipedi dünya geneli ilgiyi gösterir; Türkiye'ye özgü değildir.
- Veriler arama ilgisi ve bilgi merakını ölçer; satış, stok, fiyat veya tüketici talebi hakkında bilgi içermez.
- Yıllık karşılaştırma tek bir önceki yıla dayanır; uzun vadeli eğilim için daha fazla yıl gerekir.

---

## Ek: Python'un hesapladığı tüm sonuçlar (modelden bağımsız)

| Terim | Kaynak | Birim | Dönemsel değişim | Yıllık değişim | Etiket |
|---|---|---|---:|---:|---|
| Kazak | Google Trends | göreli ilgi, 0-100 | 49,0 → 63,1 (%+28,6) | 68,0 → 78,7 (%+15,7) | artış, geçen yıldan yüksek |
| Palto | Google Trends | göreli ilgi, 0-100 | 35,4 → 61,0 (%+72,1) | 53,3 → 71,0 (%+33,1) | artış, geçen yıldan yüksek |
| Hırka | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 1,03 → 1,35 (%+30,5) | 1,20 → 1,35 (%+12,4) | artış, geçen yılla benzer düzey |
| Kazak | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,86 → 1,07 (%+24,3) | 1,20 → 1,07 (%-10,9) | artış, geçen yılla benzer düzey |
| Palto | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,65 → 0,76 (%+16,7) | 0,88 → 0,76 (%-14,4) | artış, geçen yılla benzer düzey |
| Trençkot | Google Trends | göreli ilgi, 0-100 | 70,9 → 42,2 (%-40,4) | 49,0 → 48,3 (%-1,4) | düşüş, geçen yılla benzer düzey |
| Bot / Çizme | Google Trends | göreli ilgi, 0-100 | 54,0 → 62,5 (%+15,7) | 39,3 → 65,0 (%+65,3) | geçen yıla göre yüksek (son dönemde sabit) |
| Bot / Çizme | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,67 → 0,71 (%+6,8) | 1,31 → 0,71 (%-45,7) | geçen yıla göre düşük (son dönemde sabit) |
| Kot pantolon | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 2,53 → 2,59 (%+2,5) | 5,77 → 2,59 (%-55,1) | geçen yıla göre düşük (son dönemde sabit) |
| Hırka | Google Trends | göreli ilgi, 0-100 | 79,9 → 71,9 (%-9,9) | 79,3 → 89,7 (%+13,0) | belirgin değişim yok |
| Kot pantolon | Google Trends | göreli ilgi, 0-100 | 28,9 → 31,7 (%+9,8) | 62,3 → 69,3 (%+11,2) | belirgin değişim yok |
| Trençkot | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 1,84 → 2,07 (%+12,7) | 2,35 → 2,07 (%-11,8) | belirgin değişim yok |
| Bot / Çizme | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,59 → 0,66 (%+12,2) | 0,65 → 0,66 (%+0,7) | düşük hacim — güvenilir değil |
| Hırka | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,85 → 0,67 (%-21,3) | 0,69 → 0,67 (%-3,6) | düşük hacim — güvenilir değil |
| Kazak | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,54 → 0,82 (%+51,8) | 0,97 → 0,82 (%-15,2) | düşük hacim — güvenilir değil |
| Kot pantolon | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 2,76 → 2,83 (%+2,8) | 3,25 → 2,83 (%-12,9) | düşük hacim — güvenilir değil |
| Palto | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 1,67 → 1,49 (%-10,5) | 1,61 → 1,49 (%-7,3) | düşük hacim — güvenilir değil |
| Trençkot | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 1,09 → 0,98 (%-10,7) | 0,61 → 0,98 (%+61,2) | düşük hacim — güvenilir değil |
