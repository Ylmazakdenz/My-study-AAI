# Çıktı dosyaları

Her çalıştırma `data/runs/<YYYYMMDD-HHMMSS>/` altında kendi başına eksiksiz bir klasördür. Sonraki aşamadaki
ajanlar (ürün eşleştirme, içerik) bu dosyaları girdi olarak kullanır; alan adları kararlı tutulur.

## manifest.json — ne, nereden, ne zaman çekildi

| Alan | Anlamı |
|---|---|
| `run_id`, `created_at` | Çalıştırma kimliği ve oluşturma zamanı (UTC) |
| `tool_version` | trendpipe sürümü |
| `status`, `status_reasons` | Veri çekme durumu: `ready`, `degraded`, `failed` (bkz. README → "Çalıştırma durumları") |
| `environment` | `git_commit`, `git_dirty` (commit'lenmemiş değişiklik), `python`, `platform`, temel paket sürümleri |
| `brand`, `window` | Marka bilgisi; dönemler (`baseline_*`, `recent_*`, `ly_*` = geçen yılın aynı dönemi) |
| `analysis_settings` | Çalıştırma anındaki analiz ayarları |
| `cache` | Önbellek açık mıydı, süresi, `--refresh` kullanıldı mı |
| `sources` | Her kaynak: `metric`, `description` (verinin anlamı), `settings` |
| `fetches[]` | Her istek için bir kayıt (aşağıda) |

`fetches[]` kaydı:

| Alan | Anlamı |
|---|---|
| `source`, `term_id`, `label`, `category`, `query` | Kaynak ve terim |
| `series` | `main` (dönemsel) ya da `yoy` (yıllık seri) |
| `start`, `end` | İstenen dönem |
| `status` | `ok`, `empty`, `not_found`, `error`, `skipped` |
| `http_status`, `error`, `attempts` | Kaynağın yanıt kodu, hata/not, deneme sayısı (önbellekten geldiyse 0) |
| `fetched_at` | Verinin kaynaktan çekildiği zaman (UTC) |
| `from_cache`, `cache_origin_run` | Önbellekten mi geldi; geldiyse ilk hangi çalıştırmada çekildi |
| `n_points`, `raw_file`, `request_url` | Nokta sayısı, ham yanıt dosyası, istek adresi |

## processed/timeseries.csv — düzenlenmiş seriler

`source, series, metric, term_id, label, category, query, date, value, extra` — `extra` JSON'dur
(ör. `{"norm": 12345}` = kaynağın o günkü toplamı; Google Trends'te `samples`).

## analysis.json / analysis.csv — hesaplanan sonuçlar

`analysis.json` = `{run_id, created_at, status, status_reasons[], primary_source, primary_source_errors[], window,
analysis_settings, decisions[], rows[]}`. `status`: `ready` / `degraded` / `failed`; `primary_source_errors`: ana
kaynağın veri vermediği istekler (`term_id`, `series`, `status`, `error`). Sonraki aşama `failed` analizi kullanmaz.

`decisions[]` — terim başına pazar kararı (yalnızca ana kaynaktan; bkz. [yontem.md](yontem.md#5-model-yorumu)):

| Alan | Anlamı |
|---|---|
| `term_id`, `label`, `query` | Terim, görünen ad ve kararın dayandığı **gerçek sorgu** (ör. Palto → `kaşe kaban`) |
| `decision_source`, `market_scope` | Kararı veren kaynak ve kapsamı (ör. `google_trends`, `TR`) |
| `decision_status` | `signal` (artış/düşüş), `no_change` (yatay, bu da bir karar), `primary_insufficient` (ana kaynakta veri yetersiz), `primary_missing` (ana kaynak veri vermedi) |
| `trend_label` | Kararın etiketi; karar yoksa `null` |
| `usable` | Ürün kararında kullanılabilir mi (`signal` ise `true`) |
| `weakened`, `reasons[]` | Karar yok ya da kaynaklar çelişiyor; nedenleri |
| `context[]` | Diğer kaynaklar: `source`, `market_scope`, `trend_label`, `conflict` (ana kaynakla ters yönde mi) |

`rows[]` — her satır bir terim × kaynak:

| Alan | Anlamı |
|---|---|
| `fetch_status`, `result` | İstek durumu; hesap sonucu (`computed`, `insufficient_data`, `baseline_zero`, `no_data`) |
| `metric` | Değerlerin birimi: `relative_interest_0_100`, `pageviews`, oranlanmışsa `per_1000000_of_source_total` (kaynak toplamında milyonda pay) |
| `baseline_mean`, `recent_mean`, `pct_change` | Dönemsel karşılaştırma (`metric` biriminde) |
| `baseline_raw_mean`, `recent_raw_mean` | Aynı ortalamalar oranlanmadan önceki ham birimde (ör. görüntüleme); düşük hacim bunlarla değerlendirilir |
| `pop_t_stat` | Dönemsel değişimin günlük dalgalanmaya göre büyüklüğü (Welch t) |
| `direction`, `signal` | `up/down/flat`; `strong_up/strong_down/flat/weak/insufficient/no_data` |
| `baseline_coverage`, `recent_coverage`, `source_gap_days`, `low_volume` | Veri yeterliliği |
| `yoy_*` | Yıllık karşılaştırma: `yoy_ly_mean`, `yoy_recent_mean`, `yoy_pct_change`, `yoy_t_stat`, `yoy_direction`, `yoy_signal`, `yoy_granularity` |
| `trend_label` | Birleşik etiket (bkz. [yontem.md](yontem.md#4-etiket-trend_label)) |
| `market_scope`, `decision_role` | Kaynağın pazar kapsamı (`TR`, `tr-dil`, `global`) ve rolü (`primary` = karar verir, `context` = bağlam) |
| `notes[]` | İnsan okunur açıklamalar (eksik gün, oranlama, gürültü testi…) |

## interpretation.json / interpretation.md — model yorumu

`interpretation.json`: `model`, `temperature`, `status` (`accepted` = tüm denetimlerden geçti, `rejected` = geçmedi,
`skipped` = analiz `failed` olduğu için model çağrılmadı; sonraki aşama yalnızca `accepted` yorumu kullanır), `environment`, `review` (denetim sonucu ve sorunlar; `schema_ok`),
`chosen_attempt`, `response` (modelin JSON yanıtı: `ozet`, `one_cikanlar[]` = `terim`, `kaynak`, `neden_onemli`,
`dayanak`; `urun_katkisi[]`; `soyleyemediklerimiz[]`), `attempts[]` (her denemenin ham yanıtı ve denetimi), `prompt`.
`interpretation.md`: Python'un oluşturduğu rapor (özet, 4 bölüm, sistem notları, tüm sonuçlar tablosu).

## run.log

İstekler, tekrar denemeler, beklemeler, önbellek kullanımı ve yorum denemeleri; hata ayıklama içindir.
