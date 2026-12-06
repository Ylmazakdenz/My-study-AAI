# Ajan araçları ve MCP sunucusu

Trend ajanının verisini diğer ajanların (ürün eşleştirme, içerik, değerlendirme) ve MCP istemcilerinin (ör. Claude
Desktop, ileride LangGraph akışı) çağırabileceği araçlar. İşlevler `trendpipe/tools.py` içinde, MCP'den bağımsızdır;
`trendpipe/mcp_server.py` aynı işlevleri Model Context Protocol araçları olarak sunar.

## Araçlar

| Araç | Ne yapar | Yan etki |
|---|---|---|
| `list_trend_runs(include_samples=true)` | Kayıtlı çalıştırmalar (yeniden eskiye): `run_id`, köken (`live`/`sample`), çekilme zamanı, veri/analiz/yorum durumları | Yok |
| `get_trend_handoff(run="latest")` | `handoff.json` (trend-handoff/1) + kısa özet + `freshness` (verinin yaşı, eskime) + kullanım talimatı | Yok* |
| `get_term_evidence(term_id, run="latest")` | Tek terimin Türkiye kararı, ham ortalamalar, t istatistikleri, diğer kaynak satırları (bağlam), yorum durumu | Yok |
| `refresh_trends(confirm=false, terms=null)` | `confirm=false`: yalnızca plan (dönem, kaynaklar, istek sayısı); ağa çıkmaz. `confirm=true`: veri çeker, analiz eder, yeni kayıt oluşturur | Ağ + yeni kayıt |

\* Canlı bir kayıtta analiz yapılmamışsa güncel ayarlarla analiz edilir (`analysis.*`, `handoff.json` yazılır).
Repodaki örneklere hiçbir araç yazmaz.

`latest`: en yeni canlı çalıştırma (`data/runs/`); yoksa en yeni örnek (`data/sample/`). Hangisinin kullanıldığı her
yanıtta `freshness.origin` alanında yazar, böylece ajan kayıtlı veriyi güncel veri sanmaz.

Hata durumunda araçlar istisna fırlatmaz, `{"ok": false, "error": "..."}` döndürür (bilinmeyen terimde geçerli
`term_id` listesi de gelir); ajan hatayı okuyup karar verebilir.

## Kurallar (araç açıklamalarında ve sunucu talimatında da yazılı)

- Ürün kararında yalnızca `usable=true` terimler kullanılır; `direction="down"` terim öne çıkarılmaz.
- Sayılar Python hesabıdır; model yorumu (`interpretation.*`) sayısal girdi değildir.
- Ağa çıkan araç onaysız çalışmaz: önce `confirm=false` ile plan gösterilir, kullanıcı onaylarsa `confirm=true`.
- Araçlar MCP açıklamalarıyla işaretlidir: okuma araçları `readOnlyHint`, `refresh_trends` `openWorldHint`.

## Çalıştırma

```bash
pip install -e '.[mcp]'                 # MCP paketi (geliştirme kurulumunda zaten gelir: requirements-dev.txt)
trendpipe mcp --root .                  # stdio sunucusu; normalde MCP istemcisi bu komutu kendisi başlatır
```

stdout MCP iletişimine ayrılmıştır; loglar stderr'e yazılır. `--root` verilirse göreli yollar (`config/`, `data/`,
`.env`) bu klasöre göre çözülür; istemci sunucuyu başka bir klasörden başlattığında gereklidir.

### Bir MCP istemcisine eklemek (ör. Claude Desktop `claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "trendpipe": {
      "command": "/YOL/trend_analysis/.venv/bin/trendpipe",
      "args": ["mcp", "--root", "/YOL/trend_analysis"]
    }
  }
}
```

Windows'ta `command`: `C:\\YOL\\trend_analysis\\.venv\\Scripts\\trendpipe.exe`.

## Diğer modüllerle ilişki

Her modül kendi araçlarını kendi sunucusunda sunar (ör. ürün eşleştirmenin `search_products` aracı kendi
sunucusunda); istemci ya da akış (LangGraph) birden çok sunucuya bağlanır. Böylece modüller birbirinin koduna
dokunmadan birleşir.

## Test

`tests/test_mcp.py`: araç işlevleri doğrudan; sunucu ise ayrı bir süreçte, gerçek MCP istemcisiyle stdio üzerinden
(araç listesi, şemalar, dört aracın çağrısı, onaysız `refresh_trends`'in ağa çıkmaması). MCP Python SDK 1.x (FastMCP)
ve 2.x (MCPServer) desteklenir.
