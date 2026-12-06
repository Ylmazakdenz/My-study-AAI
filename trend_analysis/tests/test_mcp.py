"""Ajan araçları (tools.py) ve MCP sunucusu (trendpipe mcp).

Araç işlevleri doğrudan, sunucu ise gerçek bir MCP istemcisiyle stdio üzerinden (ayrı süreç) test edilir.
Ağ ve model gerekmez: veriler repodaki örneklerden ya da sahte oturumdan gelir.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from conftest import FakeResponse, FakeSession, wiki_body

from trendpipe.config import compute_window
from trendpipe.tools import ToolContext, get_term_evidence, get_trend_handoff, list_trend_runs, refresh_trends

ROOT = Path(__file__).resolve().parents[1]
LIVE_SAMPLE = "20261206-135539"


@pytest.fixture
def project(tmp_path):
    """Örneklerin ve ayar dosyasının kopyası; canlı çalıştırma klasörü boş."""
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "data/sample", tmp_path / "data/sample")
    (tmp_path / "data/runs").mkdir(parents=True)
    return tmp_path


def _ctx(p: Path, **kw) -> ToolContext:
    return ToolContext(config=str(p / "config/config.yaml"), runs_dir=str(p / "data/runs"),
                       sample_dir=str(p / "data/sample"), **kw)


# ------------------------------------------------------------ araç işlevleri

def test_latest_falls_back_to_newest_sample_and_marks_it(project):
    out = get_trend_handoff(_ctx(project))
    assert out["ok"] and out["run_id"] == LIVE_SAMPLE
    f = out["freshness"]
    assert f["origin"] == "sample" and f["stale"] == (f["age_hours"] > f["stale_after_hours"])
    assert set(out["handoff"]["usable_terms"]) == {"trenckot", "palto", "kazak", "bot"}
    s = {t["term_id"]: t for t in out["summary"]}
    assert s["palto"]["query"] == "kaşe kaban" and s["palto"]["direction"] == "up"
    assert s["trenckot"]["direction"] == "down"
    assert "direction='down'" in out["instructions"]


def test_live_run_is_preferred_over_samples(project):
    shutil.copytree(project / "data/sample/20261120-212027", project / "data/runs/20261120-212027")
    out = get_trend_handoff(_ctx(project))
    assert out["run_id"] == "20261120-212027" and out["freshness"]["origin"] == "live"


def test_live_run_without_analysis_is_analyzed_on_demand(project):
    run = project / "data/runs/20261120-212027"
    shutil.copytree(project / "data/sample/20261120-212027", run)
    for f in ("analysis.json", "analysis.csv", "handoff.json"):
        (run / f).unlink()
    out = get_trend_handoff(_ctx(project))
    assert out["ok"] and (run / "handoff.json").exists()
    assert "palto" in out["handoff"]["usable_terms"]


def test_list_runs_reports_origin_and_statuses(project):
    out = list_trend_runs(_ctx(project))
    runs = {r["run_id"]: r for r in out["runs"]}
    assert out["latest"] == LIVE_SAMPLE
    assert runs[LIVE_SAMPLE]["interpretation_status"] == "rejected"
    assert runs["20261120-212027"]["interpretation_status"] == "accepted"
    assert all(r["origin"] == "sample" for r in out["runs"])
    assert list_trend_runs(_ctx(project), include_samples=False)["runs"] == []


def test_term_evidence_separates_decision_from_context(project):
    out = get_term_evidence(_ctx(project), "kazak")
    assert out["ok"] and out["decision"]["source"] == "google_trends"
    roles = {r["source"]: r["decision_role"] for r in out["rows"]}
    assert roles["google_trends"] == "primary" and set(roles) == {"google_trends", "wikimedia", "wikimedia_en"}
    assert out["interpretation_status"] == "rejected"


def test_unknown_term_and_run_return_errors_not_exceptions(project):
    bad = get_term_evidence(_ctx(project), "etek")
    assert bad["ok"] is False and "palto" in bad["known_terms"]
    assert get_trend_handoff(_ctx(project), run="19990101-000000")["ok"] is False
    empty = ToolContext(config=str(project / "config/config.yaml"), runs_dir=str(project / "none"),
                        sample_dir=str(project / "none2"))
    assert get_trend_handoff(empty)["ok"] is False


def test_refresh_without_confirm_does_not_touch_network(project):
    out = refresh_trends(_ctx(project))
    assert out["ok"] and out["dry_run"] is True
    assert out["plan"]["requests"] == 3 * 6 * 2           # 3 kaynak × 6 terim × (ana + yıllık seri)
    assert not any((project / "data/runs").iterdir())


def test_refresh_with_confirm_fetches_and_analyzes(cfg, tmp_path):
    w = compute_window(cfg)
    sess = FakeSession({"Yukselen": FakeResponse(200, wiki_body(w.start, [100] * 7 + [150] * 7)),
                        "Eksik": FakeResponse(200, wiki_body(w.start, [50] * 14))})
    cfg["sources"].pop("gdelt")
    cfg["analysis"]["low_volume"].pop("gdelt")
    cfg["terms"] = [{**t, "queries": {"wikimedia": t["queries"]["wikimedia"]}} for t in cfg["terms"][:2]]
    cfg_path = tmp_path / "c.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    import trendpipe.sources as srcmod
    ctx = ToolContext(config=str(cfg_path), runs_dir=str(tmp_path / "runs"), sample_dir=str(tmp_path / "s"),
                      build_sources=lambda c, only, ua: srcmod.build_sources(c, only, ua, sess))
    out = refresh_trends(ctx, confirm=True)
    assert out["ok"], out
    assert out["dry_run"] is False
    assert out["requests_ok"] == out["requests_total"] == 4      # 2 terim × (ana + yıllık seri)
    assert {s["term_id"] for s in out["summary"]} == {"a", "b"}
    assert get_trend_handoff(ctx)["freshness"]["origin"] == "live"


# ------------------------------------------------------------ MCP sunucusu (gerçek istemci, stdio)

mcp = pytest.importorskip("mcp", reason="MCP paketi yok: pip install -e '.[mcp]'")


def _call(project: Path, calls: list[tuple[str, dict]]):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "trendpipe", "mcp", "--root", str(project)],
                                   env=env)

    async def run():
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            results = []
            for name, args in calls:
                res = await s.call_tool(name, args)
                err = getattr(res, "is_error", getattr(res, "isError", False))
                results.append((err, json.loads(res.content[0].text)))
            return tools, results

    return anyio.run(run)


def _schema(tool):
    return getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)


def test_mcp_server_lists_tools_and_answers_over_stdio(project):
    tools, results = _call(project, [
        ("get_trend_handoff", {}),
        ("get_term_evidence", {"term_id": "palto"}),
        ("refresh_trends", {}),
        ("list_trend_runs", {"include_samples": True}),
    ])
    names = {t.name: t for t in tools}
    assert set(names) == {"list_trend_runs", "get_trend_handoff", "get_term_evidence", "refresh_trends"}
    assert "term_id" in _schema(names["get_term_evidence"])["required"]
    assert all(t.description for t in tools)
    (e1, handoff), (e2, palto), (e3, plan), (e4, runs) = results
    assert not any((e1, e2, e3, e4))
    assert handoff["handoff"]["schema_version"] == "trend-handoff/1"
    assert palto["decision"]["query"] == "kaşe kaban"
    assert plan["dry_run"] is True                         # onaysız çağrı ağa çıkmaz
    assert runs["latest"] == LIVE_SAMPLE
    assert not any((project / "data/runs").iterdir())
