"""RAG / ürün eşleştirme aşamasına devir dosyası (handoff.json) — devir listesi madde 5.

Ürün eşleştirme bu dosyayı okur; modelin serbest metnini (interpretation.*) sayısal girdi olarak OKUMAZ. Dosya tek
başına okunduğunda her terimin hangi kaynak, pazar ve gerçek sorguya dayandığı ve hangi kayıtların kullanılabileceği
anlaşılır. Alanlar ve türleri: docs/ciktilar.md → "handoff.json".

Şema sürümü yalnızca uyumsuz değişiklikte (alan silme, ad ya da tür değişikliği) artırılır; yeni alan eklemek
sürümü değiştirmez. Okuyan taraf bilmediği alanları yok saymalıdır.
"""

from __future__ import annotations

from . import __version__
from .analysis import DOWN_TRENDS, UP_TRENDS, Decision, Trend
from .prompts import TREND_TR

SCHEMA_VERSION = "trend-handoff/1"
_FLAT_RECENT = {Trend.YEARLY_UP, Trend.YEARLY_DOWN}   # son dönemde sabit; yalnız geçen yıla göre fark var


def _num(v):
    return None if v is None else round(float(v), 2)


def _term(dec: dict, row: dict | None, names: dict, audience: str | None = None) -> dict:
    caveats = list(dec.get("reasons") or [])
    if dec.get("query") and dec["query"].lower() != dec["label"].lower():
        caveats.append(f"Kanıt yalnızca '{dec['query']}' sorgusuna dayanır; bütün {dec['label']} çeşitlerine "
                       "genellenmemeli.")
    if row:
        if row.get("low_volume") or row.get("yoy_low_volume"):
            caveats.append("Düşük hacim: değişim güvenilir değil.")
        if row.get("yoy_pct_change") is None:
            caveats.append("Geçen yılla karşılaştırılamadı.")
        caveats += [n for n in (row.get("notes") or []) if n not in caveats]
    return {
        "term_id": dec["term_id"],
        "label": dec["label"],
        "query": dec.get("query"),
        "source": dec.get("decision_source"),
        "source_name": names.get(dec.get("decision_source") or "", dec.get("decision_source")),
        "market": dec.get("market_scope"),
        "decision_status": dec["decision_status"],
        "usable": bool(dec["usable"]),
        "weakened": bool(dec["weakened"]),
        # Sorgunun hedef kitlesi (ör. "kadın bot" → "Kadın"); null: sorgu kitle belirtmez (karar 6).
        "audience": audience,
        "trend_label": dec.get("trend_label"),
        "trend_label_text": TREND_TR.get(dec.get("trend_label")) if dec.get("trend_label") else None,
        # Yön: up = ilgi artıyor, down = azalıyor, flat = belirgin değişim yok / son dönemde sabit; None = karar yok.
        # usable=true bir terim "down" da olabilir: kullanılabilir kanıttır, öne çıkarma önerisi değildir.
        "direction": ("up" if dec.get("trend_label") in UP_TRENDS and dec.get("trend_label") not in _FLAT_RECENT
                      else "down" if dec.get("trend_label") in DOWN_TRENDS
                      and dec.get("trend_label") not in _FLAT_RECENT
                      else "flat" if dec["decision_status"] in (Decision.SIGNAL, Decision.NO_CHANGE) else None),
        "pop_change_pct": _num(row.get("pct_change")) if row else None,
        "yoy_change_pct": _num(row.get("yoy_pct_change")) if row else None,
        "data_quality": {
            "fetch_status": row.get("fetch_status") if row else "missing",
            "baseline_coverage": _num(row.get("baseline_coverage")) if row else None,
            "recent_coverage": _num(row.get("recent_coverage")) if row else None,
            "low_volume": bool(row.get("low_volume")) if row else None,
            "yoy_available": (row.get("yoy_pct_change") is not None) if row else False,
        },
        "caveats": caveats,
        "context": dec.get("context") or [],
    }


def build_handoff(manifest: dict, analysis: dict, names: dict | None = None) -> dict:
    """analysis.json içeriğinden (decisions + rows) devir dosyasını kurar. Yeni hesap yapmaz."""
    names = names or {k: k for k in (manifest.get("sources") or {})}
    primary = analysis.get("primary_source")
    rows = {(r["source"], r["term_id"]): r for r in analysis.get("rows", [])}
    w = manifest.get("window") or {}
    aud = {r["term_id"]: r.get("audience") for r in analysis.get("rows", []) if r.get("audience")}
    terms = [_term(d, rows.get((d.get("decision_source"), d["term_id"])), names, aud.get(d["term_id"]))
             for d in analysis.get("decisions", [])]
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": manifest.get("run_id"),
        "fetched_at": manifest.get("created_at"),
        "analyzed_at": analysis.get("created_at"),
        "fetch_tool_version": manifest.get("tool_version"),
        "analysis_tool_version": __version__,
        "market": next((t["market"] for t in terms if t["source"] == primary and t["market"]), None),
        "decision_source": primary,
        "status": analysis.get("status"),
        "status_reasons": analysis.get("status_reasons") or [],
        "periods": {
            "baseline": [w.get("baseline_start"), w.get("baseline_end")],
            "recent": [w.get("recent_start"), w.get("recent_end")],
            "last_year": [w.get("ly_start"), w.get("ly_end")] if w.get("ly_start") else None,
        },
        "usage": ("Ürün kararında yalnızca usable=true terimleri kullanın. status='failed' ise dosyayı kullanmayın. "
                  "Model yorumu (interpretation.*) sayısal girdi değildir."),
        "usable_terms": [t["term_id"] for t in terms if t["usable"]],
        "terms": terms,
    }


def handoff_ok(h: dict) -> bool:
    """Okuyan tarafın kullanabileceği hızlı denetim: şema sürümü tanınıyor ve çalıştırma başarısız değil."""
    return h.get("schema_version") == SCHEMA_VERSION and h.get("status") in ("ready", "degraded") and all(
        t["decision_status"] in (Decision.SIGNAL, Decision.NO_CHANGE, Decision.PRIMARY_INSUFFICIENT,
                                 Decision.PRIMARY_MISSING) for t in h.get("terms", []))
