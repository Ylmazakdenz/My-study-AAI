"""Hedef kitle (audience) alanı — karar 6: sorgu kitleyi belirtiyorsa (ör. "kadın bot") devir dosyasında yazılır;
belirtmiyorsa null kalır ve ürün eşleştirme kampanyanın varsayılan kitlesini kullanır. Mevcut alanlar değişmez."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml

from trendpipe import cli
from trendpipe.config import parse_terms
from trendpipe.schema import validate_config

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/config.yaml"


def _h(run: Path) -> dict:
    return json.loads((run / "handoff.json").read_text(encoding="utf-8"))


def test_config_audience_is_optional_and_parsed():
    cfg = validate_config(yaml.safe_load(CONFIG.read_text(encoding="utf-8")))
    terms = {t.id: t for t in parse_terms(cfg)}
    assert terms["bot"].audience == "Kadın" and terms["kazak"].audience is None


def test_sample_handoff_carries_audience_without_changing_other_fields():
    for run in ("20261120-212027", "20261206-135539"):
        h = _h(ROOT / "data/sample" / run)
        aud = {t["term_id"]: t["audience"] for t in h["terms"]}
        assert aud["bot"] == "Kadın" and aud["palto"] is None
        assert h["schema_version"] == "trend-handoff/1"                       # ek alan: sürüm değişmez


def test_audience_recorded_in_run_wins_over_current_config(tmp_path):
    run = tmp_path / "20261120-212027"
    shutil.copytree(ROOT / "data/sample/20261120-212027", run)
    m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    for f in m["fetches"]:
        if f["term_id"] == "kazak":
            f["audience"] = "Erkek"                                             # çekim anındaki ayar
    (run / "manifest.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["analyze", "--config", str(CONFIG), "--run", str(run)]) == 0
    aud = {t["term_id"]: t["audience"] for t in _h(run)["terms"]}
    assert aud["kazak"] == "Erkek" and aud["bot"] == "Kadın"
