"""Ajan araçları: trend verisini başka ajanların (ürün eşleştirme, içerik, değerlendirme) çağırabileceği işlevler.

Bu modül MCP'ye bağımlı değildir; aynı işlevler MCP sunucusunda (mcp_server.py) araç olarak sunulur, sonraki
aşamada bir LangGraph düğümünden de doğrudan çağrılabilir. Her işlev JSON'a çevrilebilir bir sözlük döndürür ve
hata durumunda istisna yerine {"ok": false, "error": ...} döndürür: çağıran ajan hatayı okuyup karar verebilmeli.

Kurallar (proje kararları):
- Sayısal girdi yalnızca Python'un hesabıdır (handoff.json / analysis.json); model yorumu sayısal girdi değildir.
- Türkiye kararı yalnızca ana kaynaktan; diğer kaynaklar bağlamdır (devir listesi madde 1).
- Veri çekme (ağa çıkan, yeni kayıt oluşturan) araç onaysız çalışmaz: `confirm=False` iken yalnızca planı döndürür.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .storage import read_json

LIVE, SAMPLE = "live", "sample"


@dataclass
class ToolContext:
    """Araçların çalıştığı ortam: ayar dosyası ve çalıştırma klasörleri (göreli yollar proje köküne göredir)."""
    config: str = "config/config.yaml"
    runs_dir: str = "data/runs"
    sample_dir: str = "data/sample"
    # Test ve demo için kaynak oluşturucu değiştirilebilir (varsayılan: gerçek kaynaklar).
    build_sources: object | None = field(default=None, repr=False)


def _err(msg: str, **extra) -> dict:
    return {"ok": False, "error": msg, **extra}


def _runs(base: str | Path) -> list[Path]:
    base = Path(base)
    return sorted(p for p in base.glob("*") if (p / "manifest.json").exists()) if base.exists() else []


def _resolve(ctx: ToolContext, run: str, allow_sample: bool = True) -> tuple[Path, str]:
    """latest → en yeni canlı çalıştırma; yoksa (izin verildiyse) en yeni örnek. run_id ya da yol da verilebilir."""
    if run in ("", "latest"):
        live = _runs(ctx.runs_dir)
        if live:
            return live[-1], LIVE
        samples = _runs(ctx.sample_dir) if allow_sample else []
        if samples:
            return samples[-1], SAMPLE
        raise FileNotFoundError(f"Çalıştırma yok: {ctx.runs_dir}" + (f", {ctx.sample_dir}" if allow_sample else ""))
    for base, origin in ((ctx.runs_dir, LIVE), (ctx.sample_dir, SAMPLE)):
        p = Path(base) / run
        if (p / "manifest.json").exists():
            return p, origin
    p = Path(run)
    if (p / "manifest.json").exists():
        return p, (SAMPLE if Path(ctx.sample_dir).resolve() in p.resolve().parents else LIVE)
    raise FileNotFoundError(f"Çalıştırma bulunamadı: {run}")


def _age_hours(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - t).total_seconds() / 3600, 1)


def _freshness(ctx: ToolContext, fetched_at: str | None, origin: str) -> dict:
    """Ajanın 'veriyi yenilemeli miyim?' kararı için: verinin yaşı ve önbellek süresine göre eskime durumu."""
    from .config import load_config
    try:
        ttl = float(((load_config(ctx.config).get("cache") or {}).get("ttl_hours")) or 24)
    except Exception:  # ayar okunamazsa varsayılan
        ttl = 24.0
    age = _age_hours(fetched_at)
    return {"fetched_at": fetched_at, "age_hours": age, "stale_after_hours": ttl,
            "stale": age is None or age > ttl, "origin": origin,
            "note": ("Kayıtlı örnek veri (repodaki sample); güncel değil." if origin == SAMPLE else
                     "Canlı çalıştırma kaydı.")}


def _summary(h: dict) -> list[dict]:
    return [{"term_id": t["term_id"], "label": t["label"], "query": t["query"], "usable": t["usable"],
             "direction": t["direction"], "trend": t["trend_label_text"], "pop_change_pct": t["pop_change_pct"],
             "yoy_change_pct": t["yoy_change_pct"], "audience": t.get("audience")} for t in h.get("terms", [])]


def _load_handoff(ctx: ToolContext, run_dir: Path, origin: str) -> dict:
    """handoff.json'u okur. Canlı kayıtta analiz yapılmamışsa güncel ayarlarla analiz eder (örneklere yazılmaz)."""
    path = run_dir / "handoff.json"
    if not path.exists():
        if origin == SAMPLE:
            raise FileNotFoundError(f"{run_dir.name}: örnekte handoff.json yok (eski örnek).")
        from .config import load_config
        from .pipeline import analyze_dir, term_audiences
        cfg = load_config(ctx.config)
        analyze_dir(run_dir, cfg["analysis"], term_audiences(cfg))
    return read_json(path)


# ---------------------------------------------------------------- araçlar

def list_trend_runs(ctx: ToolContext, include_samples: bool = True) -> dict:
    """Kayıtlı çalıştırmalar (yeniden eskiye): kimlik, köken (live/sample), çekilme zamanı, durumlar."""
    out = []
    bases = [(ctx.runs_dir, LIVE)] + ([(ctx.sample_dir, SAMPLE)] if include_samples else [])
    for base, origin in bases:
        for p in reversed(_runs(base)):
            m = read_json(p / "manifest.json")
            a = read_json(p / "analysis.json") if (p / "analysis.json").exists() else {}
            i = read_json(p / "interpretation.json") if (p / "interpretation.json").exists() else {}
            out.append({"run_id": p.name, "origin": origin, "fetched_at": m.get("created_at"),
                        "fetch_status": m.get("status"), "analysis_status": a.get("status"),
                        "interpretation_status": i.get("status"), "has_handoff": (p / "handoff.json").exists(),
                        "recent_period": [m.get("window", {}).get("recent_start"),
                                          m.get("window", {}).get("recent_end")]})
    return {"ok": True, "runs": out, "latest": out[0]["run_id"] if out else None}


def get_trend_handoff(ctx: ToolContext, run: str = "latest") -> dict:
    """Ürün kararının sayısal dayanağı: handoff.json (trend-handoff/1) + kısa özet + verinin tazeliği."""
    try:
        run_dir, origin = _resolve(ctx, run)
        h = _load_handoff(ctx, run_dir, origin)
    except FileNotFoundError as exc:
        return _err(str(exc))
    usable = h.get("status") in ("ready", "degraded")
    return {"ok": True, "run_id": h.get("run_id"), "usable": usable,
            "freshness": _freshness(ctx, h.get("fetched_at"), origin), "summary": _summary(h), "handoff": h,
            "instructions": ("Ürün kararında yalnızca usable=true terimleri kullanın; direction='down' olan terim "
                             "öne çıkarılmaz. Kanıt yalnızca 'query' sorgusuna dayanır." if usable else
                             "Bu çalıştırma başarısız (failed); ürün kararında kullanmayın.")}


def get_term_evidence(ctx: ToolContext, term_id: str, run: str = "latest") -> dict:
    """Tek terimin ayrıntılı kanıtı: Türkiye kararı, ham ortalamalar, diğer kaynaklar (bağlam), yorum durumu."""
    try:
        run_dir, origin = _resolve(ctx, run)
        h = _load_handoff(ctx, run_dir, origin)
        analysis = read_json(run_dir / "analysis.json")
    except FileNotFoundError as exc:
        return _err(str(exc))
    term = next((t for t in h.get("terms", []) if t["term_id"] == term_id), None)
    if term is None:
        return _err(f"Terim yok: {term_id}", known_terms=[t["term_id"] for t in h.get("terms", [])])
    keep = ("source", "market_scope", "decision_role", "trend_label", "pct_change", "yoy_pct_change",
            "baseline_mean", "recent_mean", "yoy_ly_mean", "yoy_recent_mean", "low_volume", "result",
            "pop_t_stat", "yoy_t_stat", "baseline_coverage", "recent_coverage", "notes")
    rows = [{k: r.get(k) for k in keep if k in r} for r in analysis.get("rows", []) if r["term_id"] == term_id]
    interp = read_json(run_dir / "interpretation.json") if (run_dir / "interpretation.json").exists() else {}
    return {"ok": True, "run_id": h.get("run_id"), "freshness": _freshness(ctx, h.get("fetched_at"), origin),
            "decision": term, "rows": rows,
            "interpretation_status": interp.get("status"),
            "note": "Karar yalnızca decision.source satırına dayanır; diğer satırlar bağlamdır."}


def refresh_trends(ctx: ToolContext, confirm: bool = False, terms: list[str] | None = None) -> dict:
    """Kaynaklardan yeni veri çeker ve analiz eder. confirm=False iken ağa çıkmaz, yalnızca planı döndürür.

    Model yorumu yapılmaz (dakikalar sürer); karar için handoff.json yeterlidir. Hız sınırında (HTTP 429) sınırlı
    tekrar yapılır ve durulur; önbellekteki 24 saatten yeni sonuçlar için kaynağa gidilmez.
    """
    from .cache import FetchCache
    from .config import ConfigError, compute_window, load_config, parse_terms, user_agent
    from .sources import build_sources as real_build
    try:
        cfg = load_config(ctx.config)
        tlist = parse_terms(cfg, terms or None)
        window = compute_window(cfg)
        build = ctx.build_sources or real_build
        sources = build(cfg, None, user_agent())
    except (ConfigError, ValueError) as exc:
        return _err(str(exc))
    if not sources:
        return _err("Açık kaynak yok (config → sources → enabled).")
    per_term = 2 if window.has_yoy else 1
    plan = {"window": window.as_dict(), "sources": [s.name for s in sources],
            "terms": [t.id for t in tlist], "requests": len(sources) * len(tlist) * per_term,
            "estimated_minutes": round(len(sources) * len(tlist) * per_term * 0.15, 1)}
    if not confirm:
        return {"ok": True, "dry_run": True, "plan": plan,
                "note": "Ağa çıkılmadı. Veri çekmek için confirm=true ile tekrar çağırın."}
    from .pipeline import analyze_dir, fetch_run
    cc = cfg.get("cache") or {}
    cache = FetchCache(cc.get("dir", "data/cache"), cc.get("ttl_hours", 24), cc.get("enabled", True))
    run_dir = fetch_run(cfg, tlist, window, sources, ctx.runs_dir, config_file=ctx.config, cache=cache)
    manifest = read_json(run_dir / "manifest.json")
    result = {"ok": True, "dry_run": False, "run_id": run_dir.name, "fetch_status": manifest.get("status"),
              "fetch_status_reasons": manifest.get("status_reasons"),
              "requests_ok": sum(f["status"] == "ok" for f in manifest["fetches"]),
              "requests_total": len(manifest["fetches"]),
              "from_cache": sum(bool(f.get("from_cache")) for f in manifest["fetches"])}
    if manifest.get("status") == "failed":
        return {**result, "note": "Veri çekme başarısız; analiz yapılmadı. Son kayıtlı çalıştırma kullanılabilir."}
    from .pipeline import term_audiences
    analyze_dir(run_dir, cfg["analysis"], term_audiences(cfg))
    h = read_json(run_dir / "handoff.json")
    return {**result, "analysis_status": h.get("status"), "usable_terms": h.get("usable_terms"),
            "summary": _summary(h)}


TOOLS = {
    "list_trend_runs": list_trend_runs,
    "get_trend_handoff": get_trend_handoff,
    "get_term_evidence": get_term_evidence,
    "refresh_trends": refresh_trends,
}
