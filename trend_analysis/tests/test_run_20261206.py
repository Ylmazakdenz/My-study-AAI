"""06.12.2026 canlı çalıştırmasından (20261206-135539) çıkan regresyon testleri (devir listesi madde 9).

Canlı Google Trends + Vikipedi çekimi 36/36 başarılı, analiz `ready`. llama3.1:8b iki denemede de Kazak için
"geçen yılın aynı döneminden yüksek" dedi; Türkiye'de (Google Trends, ana kaynak) Kazak'ın yıllık değişimi %+6,4,
yani "geçen yılla benzer düzey". Denetim bunu yakaladı ve yorum `rejected` oldu (çıkış kodu 4). Bu testler kayıtlı
yanıtla aynı sonucun her sürümde tekrar üretildiğini doğrular.
"""

from __future__ import annotations

import json
from pathlib import Path

from trendpipe.checks import review
from trendpipe.handoff import handoff_ok
from trendpipe.prompts import candidates, display_name

RUN = Path(__file__).resolve().parent.parent / "data" / "sample" / "20261206-135539"


def _load(name: str) -> dict:
    return json.loads((RUN / name).read_text(encoding="utf-8"))


MANIFEST, ANALYSIS, INTERP = _load("manifest.json"), _load("analysis.json"), _load("interpretation.json")
ROWS = ANALYSIS["rows"]
NAMES = {k: display_name(k, v) for k, v in MANIFEST["sources"].items()}


def test_live_run_statuses_recorded():
    assert MANIFEST["status"] == "ready"
    assert ANALYSIS["status"] == "ready"
    assert ANALYSIS["primary_source"] == "google_trends"
    assert INTERP["status"] == "rejected"


def test_candidates_only_primary_source():
    c = candidates(ROWS, list(NAMES))
    assert {r["source"] for r in c} == {"google_trends"}
    assert {r["term_id"] for r in c} == {"trenckot", "palto", "kazak", "bot"}


def test_recorded_answers_rejected_for_kazak_yoy_claim():
    for att in INTERP["attempts"]:
        res = review(att["data"], ROWS, NAMES, ANALYSIS["window"])
        assert res["status"] == "rejected"
        assert any("Kazak" in i and "geçen yıldan yüksek" in i for i in res["issues"])


def test_handoff_valid_and_kazak_flat_yoy():
    h = _load("handoff.json")
    assert handoff_ok(h)
    kazak = next(t for t in h["terms"] if t["term_id"] == "kazak")
    assert kazak["source"] == "google_trends"
    assert -15 < kazak["yoy_change_pct"] < 15
