# Trend yorumu

- Model: `llama3.1:8b` (Ollama), sıcaklık 0.2 — 2026-12-06T11:01:16+00:00 — 116.44 sn, 2 deneme (kullanılan: 1)
- Çalıştırma: `20261206-135539` — yakın dönem 2026-11-07 → 2026-12-04, geçen yılın aynı dönemi 2025-11-08 → 2025-12-05
- Tutarlılık kontrolü: ⚠️ Yanıtta hesaplanan sonuçlarla uyuşmayan ifadeler var; aşağıdaki uyarılara bakın.
  - 'Kazak' için 'geçen yıldan yüksek' iddiası var ama hesaplanan yıllık yön farklı (down, flat).

## Özet

Palto, Bot / Çizme ve Kazak trend olarak yükseliyor. Palto, Bot / Çizme ve Kazak ilgi geçen yılın aynı döneminin de üzerinde.

## 1. Öne çıkan terimler

- **Palto** (Google Trends) — *artış, geçen yıldan yüksek*: Yakın dönemde önceki döneme göre arttı ve geçen yılın aynı döneminden yüksek.
- **Bot / Çizme** (Google Trends) — *artış, geçen yıldan yüksek*: Yakın dönemde önceki döneme göre arttı ve geçen yılın aynı döneminden yüksek.
- **Kazak** (Google Trends) — *artış, geçen yılla benzer düzey*: Yakın dönemde arttı ve geçen yılın aynı dönemiyle benzer düzeyde.

## 2. Destekleyen ölçüm ve dönem

- **Palto** (Google Trends): Google Trends, yakın dönemde önceki döneme göre +%85,9, yıllık +%27,7
  - *Python hesabı:* **Palto — Google Trends**: artış, geçen yıldan yüksek. Dönemsel (göreli ilgi, 0-100): günlük ortalama 43,8 (10.10.2026–06.11.2026) → 81,4 (07.11.2026–04.12.2026), %+85,9. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (08.11.2025–05.12.2025) 65,0 → bu yıl 83,0, %+27,7 (haftalık veri).
- **Bot / Çizme** (Google Trends): Google Trends, yakın dönemde önceki döneme göre +%24,4, yıllık +%35,6
  - *Python hesabı:* **Bot / Çizme — Google Trends**: artış, geçen yıldan yüksek. Dönemsel (göreli ilgi, 0-100): günlük ortalama 41,9 (10.10.2026–06.11.2026) → 52,1 (07.11.2026–04.12.2026), %+24,4. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (08.11.2025–05.12.2025) 48,7 → bu yıl 66,0, %+35,6 (haftalık veri).
- **Kazak** (Google Trends): Google Trends, yakın dönemde +%31,5, yıllık +%6,4
  - *Python hesabı:* **Kazak — Google Trends**: artış, geçen yılla benzer düzey. Dönemsel (göreli ilgi, 0-100): günlük ortalama 54,4 (10.10.2026–06.11.2026) → 71,5 (07.11.2026–04.12.2026), %+31,5. Yıllık (göreli ilgi, 0-100): geçen yıl aynı dönem (08.11.2025–05.12.2025) 72,7 → bu yıl 77,3, %+6,4 (haftalık veri).

## 3. Ürün seçimine olası katkı

- **Palto**: Palto, ilgi geçen yılın aynı döneminin de üzerinde.
- **Bot / Çizme**: Bot / Çizme, ilgi geçen yılın aynı döneminin de üzerinde.
- **Kazak**: Kazak, ilgi geçen yılın aynı dönemiyle benzer düzeyde.

## 4. Bu veriyle söyleyemediklerimiz

- Hırka
- Kot pantolon
- Trençkot

**Sistem notları (Python):**

- Türkçe Vikipedi: Trençkot, Palto, Hırka, Kazak, Kot pantolon, Bot / Çizme için hacim çok düşük (günlük ortalama 1,6–7,2 görüntüleme); değişimler güvenilir değil.
- Google Trends değerleri her terim için kendi zirvesine göre 0-100 arasında ölçeklenir; yalnızca aynı terimin dönemleri karşılaştırılabilir. Google aramaların bir örneklemini kullandığı için aynı sorgu tekrarlandığında değerler biraz değişebilir.
- İngilizce Vikipedi dünya geneli ilgiyi gösterir; Türkiye'ye özgü değildir.
- Veriler arama ilgisi ve bilgi merakını ölçer; satış, stok, fiyat veya tüketici talebi hakkında bilgi içermez.
- Yıllık karşılaştırma tek bir önceki yıla dayanır; uzun vadeli eğilim için daha fazla yıl gerekir.

---

## Ek: Python'un hesapladığı tüm sonuçlar (modelden bağımsız)

| Terim | Kaynak | Birim | Dönemsel değişim | Yıllık değişim | Etiket |
|---|---|---|---:|---:|---|
| Bot / Çizme | Google Trends | göreli ilgi, 0-100 | 41,9 → 52,1 (%+24,4) | 48,7 → 66,0 (%+35,6) | artış, geçen yıldan yüksek |
| Palto | Google Trends | göreli ilgi, 0-100 | 43,8 → 81,4 (%+85,9) | 65,0 → 83,0 (%+27,7) | artış, geçen yıldan yüksek |
| Hırka | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 1,08 → 1,65 (%+52,4) | 1,26 → 1,65 (%+30,6) | artış, geçen yıldan yüksek |
| Kazak | Google Trends | göreli ilgi, 0-100 | 54,4 → 71,5 (%+31,5) | 72,7 → 77,3 (%+6,4) | artış, geçen yılla benzer düzey |
| Kazak | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,95 → 1,17 (%+23,3) | 1,38 → 1,17 (%-15,5) | artış, geçen yıldan düşük |
| Palto | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,69 → 0,81 (%+17,6) | 1,00 → 0,81 (%-18,4) | artış, geçen yıldan düşük |
| Trençkot | Google Trends | göreli ilgi, 0-100 | 72,5 → 44,4 (%-38,7) | 42,0 → 37,0 (%-11,9) | düşüş, geçen yılla benzer düzey |
| Bot / Çizme | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 0,70 → 0,73 (%+4,4) | 1,38 → 0,73 (%-47,1) | geçen yıla göre düşük (son dönemde sabit) |
| Kot pantolon | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 2,61 → 2,64 (%+1,1) | 6,85 → 2,64 (%-61,4) | geçen yıla göre düşük (son dönemde sabit) |
| Trençkot | İngilizce Vikipedi | kaynak toplamındaki pay, milyonda | 2,01 → 2,04 (%+1,2) | 2,42 → 2,04 (%-15,7) | geçen yıla göre düşük (son dönemde sabit) |
| Hırka | Google Trends | göreli ilgi, 0-100 | 73,2 → 72,8 (%-0,6) | 81,7 → 87,7 (%+7,3) | belirgin değişim yok |
| Kot pantolon | Google Trends | göreli ilgi, 0-100 | 29,6 → 32,8 (%+10,6) | 65,7 → 74,0 (%+12,7) | belirgin değişim yok |
| Bot / Çizme | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,60 → 0,63 (%+4,4) | 0,64 → 0,63 (%-2,0) | düşük hacim — güvenilir değil |
| Hırka | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,68 → 0,67 (%-1,7) | 0,67 → 0,67 (%-0,2) | düşük hacim — güvenilir değil |
| Kazak | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 0,71 → 0,75 (%+4,8) | 0,96 → 0,75 (%-22,0) | düşük hacim — güvenilir değil |
| Kot pantolon | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 2,78 → 2,48 (%-10,8) | 2,82 → 2,48 (%-12,2) | düşük hacim — güvenilir değil |
| Palto | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 1,83 → 1,48 (%-19,0) | 1,54 → 1,48 (%-3,5) | düşük hacim — güvenilir değil |
| Trençkot | Türkçe Vikipedi | kaynak toplamındaki pay, milyonda | 1,04 → 0,87 (%-16,7) | 0,57 → 0,87 (%+51,8) | düşük hacim — güvenilir değil |
