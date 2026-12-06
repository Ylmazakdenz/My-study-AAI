# trendpipe — Giyim Trend Veri Hattı

SENG360 Agentic AI projesinin (otonom dijital prodüksiyon ve pazarlama ajansı) **Trend Analizi** katmanı. Takım
reposunda `trend_analysis/` klasöründe durur; aşağıdaki tüm komutlar bu klasörün içinden çalıştırılır.
Bir giyim markası için güncel trend verisini gerçek kaynaklardan çeker, değişimi Python ile hesaplar, yakın
dönemdeki değişimi geçen yılın aynı dönemiyle karşılaştırır ve sonuçları yerel bir LLM'e (Ollama) yorumlatır.

```
config/config.yaml ─► Google Trends (TR) + Vikipedi ─► ham + düzenlenmiş kayıt
   ─► dönemsel ve yıllık karşılaştırma (Python) ─► etiket: artış, geçen yıldan yüksek / benzer düzey …
   ─► Ollama (JSON şeması) ─► tutarlılık denetimi + öz-düzeltme ─► rapor
```

Bu aşamada ürün eşleştirme, görsel üretimi ve yayınlama **yok**.

## Kurulum

Gereksinimler: **Python 3.10+**, model adımı için **[Ollama](https://ollama.com/download)**, takım reposuna erişim
(özel repo; `git` şifre yerine `repo` izinli bir GitHub token'ı ister).

**Hangi dal?** Trend modülünün güncel hâli, pull request'ler `main`'e birleşene kadar ayrı dalda durur:
`trend-duzeltmeler` (Hilal'in düzeltme listesi). Varsayılan `git clone` `main`'i indirir; aşağıdaki `-b` bu yüzden
gerekli. Birleştikten sonra `-b trend-duzeltmeler` kısmı silinebilir.

macOS / Linux:

```bash
git clone -b trend-duzeltmeler https://github.com/HilalBzmyr/Algorithmic-Marketing-Agency-AI-Project.git
cd Algorithmic-Marketing-Agency-AI-Project/trend_analysis
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt    # projeyi, `trendpipe` komutunu ve test araçlarını kurar
cp .env.example .env                   # Windows: copy .env.example .env

ollama pull llama3.1:8b                # model (~5 GB); .env'deki OLLAMA_MODEL ile aynı olmalı
trendpipe doctor                       # kurulum kontrolü: Python, paketler, ayarlar, Ollama ve model, klasörler
python -m pytest -q                    # testler (ağ ve model gerekmez)
```

Windows (PowerShell) — kurulum, örnek veriyi kopyalama ve çalıştırma tek yerde:

```powershell
git clone -b trend-duzeltmeler https://github.com/HilalBzmyr/Algorithmic-Marketing-Agency-AI-Project.git
cd Algorithmic-Marketing-Agency-AI-Project\trend_analysis
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1          # "running scripts is disabled" derse bir kez:
                                       # Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements-dev.txt
Copy-Item .env.example .env
ollama pull llama3.1:8b
trendpipe doctor
python -m pytest -q

# Kayıtlı örnekten (ağ gerekmez; örnek klasör bozulmasın diye kopyalanır)
New-Item -ItemType Directory -Force data\runs | Out-Null
Copy-Item -Recurse data\sample\20261120-212027 data\runs\
trendpipe analyze   --out-dir data\runs --run 20261120-212027
trendpipe interpret --out-dir data\runs --run 20261120-212027
```

Zaten klonlanmış bir repoda dala geçmek için: `git fetch origin` ve `git checkout trend-duzeltmeler`.

PyCharm'da: proje açıkken *Settings → Python Interpreter* ile `.venv`'i seçin, komutları alttaki Terminal'de
çalıştırın.

## Kullanım

İki çalıştırma yolu vardır; sonuçta hangisinin kullanıldığı her zaman bellidir:

| Yol | Ne yapar | Ne zaman |
|---|---|---|
| **Canlı** (`trendpipe all` / `fetch`) | Google Trends ve Vikipedi'den bugünkü veriyi çeker; `data/runs/<zaman>/` altına yeni kayıt | Güncel sonuç gerektiğinde. Google Trends hız sınırına (429) takılabilir; sınırlı tekrar, sonra durur |
| **Kayıtlı** (`analyze` / `interpret` + `--run`) | Daha önce çekilmiş bir kaydı (ör. `data/sample/…`) yeniden hesaplar ve yorumlatır; ağa gitmez | Hız sınırında, ağsız ortamda, sonucu tekrar üretmek için |

Canlı çalıştırmanın kaydında `manifest.json` → `created_at` (çekilme anı) ve her isteğin durumu bulunur; önbellekten
gelen istekler `from_cache: true` ile işaretlidir. Kayıtlı çalıştırmada bu değerler değişmez, yalnızca
`analysis.json` → `created_at` yenilenir.

Canlı:

```bash
trendpipe all                          # veri çek → hesapla → yorumlat (ilk çalıştırma ≈5-6 dk)
trendpipe all --skip-llm               # modelsiz
trendpipe fetch                        # yalnızca veri çek        -> data/runs/<zaman>/
trendpipe analyze   --run latest       # yalnızca hesapla (ağ gerekmez)
trendpipe interpret --run latest       # analizi güncel kodla yeniler ve yorumlatır
trendpipe -v fetch                     # ayrıntılı log
trendpipe all --refresh                # önbelleği yok say, her şeyi kaynaktan yeniden çek
trendpipe clean --keep 10              # eski çalıştırmaları temizle (önce planı gösterir; silmek için --yes)
trendpipe mcp --root .                 # ajan araçlarını MCP sunucusu olarak sun (stdio; docs/ajan_araclari.md)
trendpipe eval checks                  # denetimin ölçümü: hata yakalama ve yanlış red oranı (ağ/model gerekmez)
trendpipe eval model --lessons both    # model güvenilirliği; ders hafızası açık/kapalı karşılaştırması (Ollama)
trendpipe lessons list                 # ders hafızası (öğrenme): listele / learn --run <klasör> / clear --yes
```

Aynı veri (kaynak + ayarlar + sorgu + dönem) **24 saat** içinde kaynaktan tekrar çekilmez; önbellekten gelir ve
terminalde `[ÖNB]` ile, kayıtta ilk çekilme zamanıyla işaretlenir. Yalnızca eksiksiz başarılı yanıtlar saklanır;
süresi dolan kayıtlar her çalıştırmanın başında diskten silinir.

Kayıtlı örnekten (bağlantı olmadan; örnek klasör bozulmasın diye önce `data/runs/`'a kopyalanır):

```bash
mkdir -p data/runs && cp -r data/sample/20261120-212027 data/runs/
trendpipe analyze   --out-dir data/runs --run 20261120-212027
trendpipe interpret --out-dir data/runs --run 20261120-212027
```

**Örnek sonuç:** [data/sample/20261120-212027/interpretation.md](data/sample/20261120-212027/interpretation.md)
(20.11.2026, 36/36 istek başarılı, `llama3.1:8b` yorumu, tutarlılık kontrolü ✅).

`trendpipe` yerine `python -m trendpipe` da kullanılabilir.

### Terim ve kaynak seçimi (kod değişmeden)

- `config/config.yaml` → `terms:` listesi. Her terim her kaynakta ayrı sorgulanır (Google Trends Türkçe arama,
  Vikipedi makale başlığı). Ayar dosyası çalıştırmadan önce doğrulanır; yazım hataları açıkça bildirilir.
- Komuttan: `--terms trenckot,hirka`, `--term "Yelek"`, `--sources google_trends`, `--end 2026-11-15`,
  başka marka için `--config config/marka_b.yaml`.

### Çalıştırma durumları ve çıkış kodları

Her aşama sonucunun sonraki aşamaya uygun olup olmadığını dosyaya yazar ve çıkış koduyla bildirir. Komutun bitmesi
tek başına başarı demek değildir.

| Durum | Nerede | Anlamı | Çıkış kodu |
|---|---|---|---|
| `ready` / `accepted` | `manifest.json`, `analysis.json` / `interpretation.json` → `status` | Tüm istekler başarılı, tüm terimler için karar var / model yanıtı tüm denetimlerden geçti | `0` |
| `degraded` | `manifest.json`, `analysis.json` | Kullanılabilir sonuç var ama bazı istekler veri döndürmedi ya da bazı terimler için Türkiye kararı yok; nedenleri `status_reasons` içinde | `3` |
| `failed` | `manifest.json`, `analysis.json` | Kullanılabilir sonuç yok: hiç veri yok ya da ana kaynak (Google Trends) hiç veri vermedi. `all` analiz ve yoruma geçmez | `4` |
| `rejected` / `skipped` | `interpretation.json` → `status` | Model yanıtı bir düzeltme denemesinden sonra da denetimden geçmedi / analiz `failed` olduğu için model çağrılmadı. Bu yorum sonraki aşamada kullanılmaz | `4` |

Diğer kodlar: `1` ayar ya da dosya hatası (ör. eksik `processed/timeseries.csv`), `2` modele bağlanılamadı. Çıkış kodları
`fetch`, `interpret` ve `all` içindir; `analyze` kayıtlı veriyi çevrimdışı yeniden hesaplar, `0` ile biter ve durumu
`analysis.json`'a yazar.

**Kısmi başarı politikası:** Bir isteğin başarısız olması çalıştırmayı durdurmaz; sonuç `degraded` olur ve eksikler
listelenir. Terim başına karar `analysis.json` → `decisions[].decision_status` alanındadır: `no_change` (veri var,
değişim yok), `primary_insufficient` (veri yetersiz), `primary_missing` (veri yok). Bu üçü birbirine karıştırılmaz.

**Tekrar deneme sınırları** (`config.yaml` → `sources`): Google Trends en fazla 2 tekrar (60 ve 120 sn bekleyerek);
art arda 2 terimde hız sınırına (429) takılırsa kalan terimleri denemez. Vikipedi en fazla 3 tekrar (20 sn'den
başlayarak). Hız sınırında sonsuz deneme yapılmaz; başarılı yanıtlar 24 saat önbellekte tutulur.

## Model bağlantısı

**Hocanın kodu** (`SENG360_Agentic_AI_Search_LLMs_V1`) Ollama'yı Google Colab'a kurar, sunucuyu Colab makinesinin
**içinde** `localhost:11434`'te başlatır, `llama3.2` modelini indirir ve `ollama` Python paketiyle
`ollama.chat(...)` çağırır. Yani bağlantı uzak bir sunucuya değil, aynı makinedeki **yerel Ollama**'yadır.

**Bu projede** aynı yöntem kullanılır (`ollama` paketi + Ollama sunucusu); Ollama bilgisayara kurulur
(Mac/Windows uygulaması), adres ve model `.env`'den okunur. Anahtar ya da şifre gerekmez; `.env` repoya girmez.

| `.env` değişkeni | Değer | Not |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Yerel kurulumda ve hocanın Colab kurulumunda aynı |
| `OLLAMA_MODEL` | `llama3.1:8b` | Hocanın notebook'u T4 için `llama3.2` (3B) ve `llama3.1` (8B) önerir; 3B Türkçe yorumda hata yaptığı için 8B ([kararlar K2](docs/kararlar.md)) |
| `OLLAMA_TEMPERATURE`, `OLLAMA_TIMEOUT` | `0.2`, `300` | |

Hocanın Colab kurulumuyla çalıştırmak için: [notebooks/colab_run.ipynb](notebooks/colab_run.ipynb) (güncel Ollama
kurulumu için `zstd` paketi eklendi).

## Veri kaynakları (kısa karşılaştırma)

Aday kaynaklar güncel resmi belgelerden kontrol edildi (kontrol tarihi: **19.11.2026**). Seçilenler gerçek istekle
denendi. Ayrıntı ve gerçek deneme sonuçları: [docs/kaynaklar.md](docs/kaynaklar.md).

| Kaynak | Verinin anlamı | Otomatik erişim | Gereksinimler | Kapsam (Türkiye / tarih aralığı) | Projeye katkı | Kanıt (resmi belge, 19.11.2026) | Durum |
|---|---|---|---|---|---|---|---|
| Google Trends | Arama ilgisi (0-100, göreli) | Resmi API kapalı alfa; `pytrends` (resmi değil) | Alfa için başvuru; pytrends anahtarsız ama hız sınırlı | TR var; geçmiş dönem sorgulanabilir | Ürün/stil arama ilgisi — en güçlü sinyal | [Trends API alfa](https://developers.google.com/search/apis/trends) | **Ana kaynak** — gerçek istekle 6/6 |
| Wikimedia | Vikipedi sayfa görüntüleme (bilgi merakı) | Resmi REST API | Anahtar yok; User-Agent zorunlu | tr + en Vikipedi; 2015'ten bugüne günlük | Ürün tipine merak; Türkçe hacim çok düşük, İngilizce dünya geneli | [Analytics API](https://doc.wikimedia.org/analytics-api/) | **Yedek** — gerçek istekle 12/12 |
| GDELT | Haber görünürlüğü (haber sayısı) | Resmi uç nokta | Anahtar yok; sık istek engellenir | TR kaynaklı Türkçe haberler; son ~1 yıl | Moda gündemi | [DOC 2.0 API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) | **Kapalı** — 4 denemede karşılaştırılabilir veri yok |
| Pinterest Trends | Pinterest arama hacmi | Resmi API | İşletme hesabı + uygulama onayı | TR doğrulanamadı; yalnız bugünün verisi | Stil keşfi; ama terim sorgulanamıyor | [Trends API](https://developers.pinterest.com/docs/analytics-and-reports/trends/) | Seçilmedi (onay) |
| YouTube Data API | Video izlenme/beğeni toplamları | Resmi API | Ücretsiz anahtar; günlük kota | `regionCode=TR`; geçmiş seri yok | Video ilgisi; zaman serisi yok | [videos.list](https://developers.google.com/youtube/v3/docs/videos/list) | Seçilmedi (tek seferlik toplam) |
| Reddit | Gönderi ve yorumlar | Resmi API (OAuth) | Ön onay; ticari kullanım sözleşmeli | TR kapsamı zayıf | Düşük | [Data API Terms](https://www.redditinc.com/policies/data-api-terms) | Seçilmedi (onay) |

Neden Google Trends ana kaynak: Türkiye'deki aramaları doğrudan ölçen tek kaynak; ilk çalışan kaynak Wikimedia idi
ama Türkçe Vikipedi'nin hacmi anlamlı sonuç için çok düşük, İngilizce Vikipedi ise Türkiye'yi temsil etmiyor.

## Karşılaşılan engeller

| Denenen işlem | Alınan hata | Çözüm |
|---|---|---|
| Hocanın Colab kodu: `curl -fsSL https://ollama.com/install.sh \| sh` | `ERROR: This version requires zstd for extraction` | Kuruluma `zstd` paketi eklendi (`notebooks/colab_run.ipynb`) |
| GDELT'ten veri çekme (Colab ve ev interneti) | `ReadTimeout`, `HTTP 429: Please limit requests to one every 5 seconds`; gelen veride 17 gün eksik | Zaman aşımı, bekleme ve tekrar deneme eklendi; eksik günler GDELT'in kendi kesintisi olduğu için sıfır sayılmadı; 4 denemede de karşılaştırılabilir veri alınamayınca kapatıldı |
| GDELT ham haber sayısıyla karşılaştırma | Tüm terimler %35–75 "düşüyordu" | GDELT'in izlediği toplam haber sayısı yarıya inmişti; değerler toplam habere oranlandı |
| Google Trends, aynı gün art arda çalıştırma | `TooManyRequestsError ... code 429` | İstekler arası 15 sn, 429'da 60/120 sn bekleyip tekrar; aynı veri 24 saat önbellekten; art arda 429'da kalan terimler denenmez |
| Google Trends "kaşe kaban" | Bazı günler `0` | Google'a göre 0 = "yeterli veri yok"; sıfır değil eksik sayıldı |
| Vikipedi geçen yılla karşılaştırma | Tüm makaleler geçen yıla göre %27–62 düşük | Vikipedi'nin genel trafiği düşmüş; değerler projenin toplam trafiğine oranlandı |
| Model yorumu (`llama3.2`, sonra `llama3.1:8b`) | Belirgin değişimi olmayan terime "artıyor", veride olmayan "satış artışı", Türkçe-İngilizce karışık, geçen yıldan düşük ürüne "öne çıkar" | `llama3.1:8b`; model JSON şemasıyla yanıt veriyor, yanıt hesaplanan sonuçlarla otomatik denetleniyor, sorun varsa model bir kez daha yanıtlıyor; ayrıntı: [docs/kararlar.md](docs/kararlar.md) |
| Model yorumu, 3 kaynak birlikte (20.11) | Aynı terim iki kaynaktan öne çıkarıldı, öneriler tekrarlandı; "geçen yıldan yüksek" terime "sezon üstü", sezon üstü terime "mevsimsel artış" dendi | Terim başına tek aday (öncelik Google Trends); ürün önerisi tonu etikete göre Python'da; etiket ifadeleri denetleniyor ([K17](docs/kararlar.md)) |

## Ortak kararlardan farklı yapılanlar (onayın gerekiyor)

| Ortak karar | Yapılan | Gerekçe |
|---|---|---|
| Hocanın Ollama kurulum kodu ve bağlantı yöntemi | Bağlantı yöntemi aynı (`ollama` paketi). Kurulum Colab yerine yerel Ollama uygulaması; hocanın Colab kurulumu `notebooks/colab_run.ipynb`'de çalışır halde duruyor | Google Trends yalnızca yerel bağlantıdan çalıştı; Colab oturumu her seferinde sıfırlanıyor |
| Model (hocanın kodunda `llama3.2`) | `llama3.1:8b` | 3B model yorumda hata yaptı; hocanın notebook'u 8B'yi de öneriyor. `.env`'de tek satırla değiştirilebilir |
| Güçlü yerel GPU varsaymıyoruz | GPU şart değil: 8B model GPU'suz bilgisayarda da çalışır ama yavaştır; zayıf bilgisayarda `OLLAMA_MODEL=llama3.2` ya da Colab | — |
| Aday kaynaklar | Ana kaynak resmi olmayan `pytrends` ile Google Trends; GDELT kapalı | Yukarıdaki tablo; kalıcı çözüm için resmi Google Trends API alfa başvurusu önerilir |

## Çıktılar

```
data/runs/<YYYYMMDD-HHMMSS>/
├── manifest.json            # her istek: kaynak, terim, sorgu, dönem, çekilme zamanı, durum, deneme sayısı
├── run.log                  # istek / tekrar deneme / bekleme kaydı
├── raw/                     # kaynakların ham yanıtları (…__yoy.json = yıllık seri)
├── processed/timeseries.csv # düzenlenmiş seriler
├── analysis.json / .csv     # dönemsel + yıllık değişim, etiket, notlar
└── interpretation.json/.md  # model yanıtı, denetim sonucu, rapor
```

Model yorumu görev belgesindeki dört soruyu yanıtlar: 1. öne çıkan terim/konu · 2. destekleyen ölçüm ve dönem ·
3. giyim mağazasının ürün seçimine katkısı · 4. bu veriyle söyleyemediklerimiz (+ kısa özet). Hesaplamaları Python
yapar; modelin yanıtındaki terim, yüzde ve tarihler hesaplanan sonuçlarla otomatik denetlenir. Raporda 2. sorunun
yanına Python'un hesabı, sonuna tüm sonuçların tablosu eklenir.

## Belgeler

| Belge | İçerik |
|---|---|
| [docs/kaynaklar.md](docs/kaynaklar.md) | 6 aday kaynağın resmi belgelerle karşılaştırması ve gerçek denemelere göre seçim |
| [docs/yontem.md](docs/yontem.md) | Eksik veri kuralları, dönemsel/yıllık karşılaştırma, etiketler, model denetimi |
| [docs/kararlar.md](docs/kararlar.md) | Alınan kararlar ve onları doğuran gerçek çalıştırma bulguları |
| [docs/ciktilar.md](docs/ciktilar.md) | Çıktı dosyalarının alan alan açıklaması (sonraki ajanların girdisi) |
| [docs/ajan_araclari.md](docs/ajan_araclari.md) | Ajan araçları ve MCP sunucusu: araçlar, kurallar, istemciye ekleme |
| [docs/olcum_ve_ogrenme.md](docs/olcum_ve_ogrenme.md) | Denetim ölçümü (sonuçlar ve bulunan açıklar), ders hafızası, model güvenilirliği ölçümü |
| [data/sample/README.md](data/sample/README.md) | Repodaki gerçek örnek çalıştırmalar |
| [notebooks/colab_run.ipynb](notebooks/colab_run.ipynb) | Hocanın Colab + Ollama kurulumuyla alternatif çalıştırma |

## Proje yapısı

Giriş noktası: `trendpipe` komutu (`trendpipe/cli.py` → `main`); `python -m trendpipe` ile aynı.

| Dosya / klasör | Ne işe yarar |
|---|---|
| `trendpipe/cli.py` | Komut satırı: `fetch`, `analyze`, `interpret`, `all`, `doctor`, `clean`, `mcp`, `eval`, `lessons`; çıkış kodları |
| `trendpipe/pipeline.py` | Adımlar: veri çekme (`fetch_run`) ve analiz (`analyze_dir`); `analysis.json` ve `handoff.json` yazar |
| `trendpipe/sources/` | Kaynak adaptörleri: `google_trends.py` (ana, Türkiye), `wikimedia.py` (Türkçe + İngilizce), `gdelt.py` (kapalı) |
| `trendpipe/analysis.py` | Dönemsel ve yıllık karşılaştırma, etiketler, terim başına Türkiye kararı (`decisions`), çalıştırma durumları |
| `trendpipe/handoff.py` | Ürün eşleştirmeye devir dosyası (`handoff.json`, şema `trend-handoff/1`) |
| `trendpipe/tools.py` | Ajan araçları (MCP'den bağımsız): çalıştırmaları listele, `handoff` + tazelik, terim kanıtı, onaylı veri yenileme |
| `trendpipe/mcp_server.py` | Aynı araçları MCP sunucusu olarak sunar (`trendpipe mcp`) |
| `trendpipe/evaluation.py` | Ölçüm: denetimin mutasyon testi (`eval checks`), modelin güvenilirliği ve dersin etkisi (`eval model`) |
| `trendpipe/lessons.py` | Ders hafızası: reddedilen yanıtların hata türleri sonraki istemlere güncel veriyle eklenir |
| `trendpipe/prompts.py` | Model istemi: aday listesi, kanıt satırları, etiketlerin görünen adları, JSON şeması |
| `trendpipe/llm.py` | Ollama bağlantısı, bir kez düzeltme denemesi, Markdown rapor |
| `trendpipe/checks.py` | Model yanıtı denetimi: şema, adaylar, yüzdelerin kaydı/dönemi/yönü, tarihler, ifadeler |
| `trendpipe/storage.py` | Çalıştırma klasörü, JSON/CSV okuma-yazma, eksik dosya denetimi |
| `trendpipe/cache.py` | İstek önbelleği (24 saat, yalnızca başarılı yanıtlar) |
| `trendpipe/schema.py`, `config.py` | Ayar dosyasının doğrulaması ve okunması, dönem hesabı |
| `trendpipe/doctor.py`, `provenance.py`, `logs.py`, `models.py` | Kurulum kontrolü, çalıştırma ortamı kaydı, log, ortak veri tipleri |
| `config/config.yaml` | Marka, dönemler, kaynaklar, terimler, ana kaynak ve pazar kapsamları (gizli bilgi yok) |
| `.env.example` | Model adresi ve adı; gerçek değerler `.env`'de, repoya girmez |
| `data/sample/` | Repoya giren gerçek örnek çalıştırmalar; `data/runs/` ve `data/cache/` girmez |
| `tests/` | Testler; Hilal'in listesine ait olanlar `test_devir_gorevleri.py` (madde numarasıyla) |
| `docs/` | `yontem.md` (hesap), `ciktilar.md` (dosya ve alanlar), `kaynaklar.md`, `kararlar.md` |

Çıktı dosyaları (`data/runs/<zaman>/`): `manifest.json` (ne, ne zaman çekildi, durum), `raw/` (ham yanıtlar),
`processed/timeseries.csv`, `analysis.json` / `.csv` (sonuçlar ve kararlar), `handoff.json` (ürün eşleştirme için),
`interpretation.json` / `.md` (model yorumu ve denetim), `run.log`.

## Geliştirme

```bash
python -m pytest -q          # 100+ test; ağ ve model gerekmez (sahte oturum / sahte Ollama)
ruff check trendpipe tests   # kod denetimi
```

- Her `push`'ta GitHub Actions testleri ve lint'i Python 3.10 / 3.12 / 3.13'te çalıştırır.
- Veri işleme (kaynak ayrıştırma, oranlama, analiz) değişirse `trendpipe/__init__.py`'deki sürümü artırın: önbellek
  anahtarı sürümü içerir, böylece eski biçimde işlenmiş veri kullanılmaz.
- Gerçek çalıştırmada bulunan her hata için önce o durumu yeniden üreten bir test yazılır
  (`tests/test_checks.py`, `tests/test_robustness.py` örnekleri).
- Kararlar gerekçe ve kanıtıyla `docs/kararlar.md`'ye eklenir.
