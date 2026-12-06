"""Hilal'in 24.11.2026 tarihli trend düzeltme listesi (Trend_Duzeltme_ve_Devir_Gorevleri) için testler.

Her test hangi maddeye ait olduğunu adında taşır (m1, m3, m6 ...).
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from trendpipe import cli
from trendpipe.storage import RunIntegrityError, read_timeseries

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample" / "20261120-212027"


def _copy_sample(tmp_path: Path) -> Path:
    dst = tmp_path / SAMPLE.name
    shutil.copytree(SAMPLE, dst)
    return dst


# --- Madde 6: eksik dosya, kaynakta veri yokluğundan ayrılır --------------------------------------------------

def test_m6_missing_timeseries_is_integrity_error(tmp_path):
    run = _copy_sample(tmp_path)
    (run / "processed" / "timeseries.csv").unlink()          # manifest var, zaman serisi yok
    with pytest.raises(RunIntegrityError, match="Zorunlu dosya eksik"):
        read_timeseries(run)


def test_m6_cli_analyze_fails_loudly_on_missing_timeseries(tmp_path, capsys):
    run = _copy_sample(tmp_path)
    (run / "processed" / "timeseries.csv").unlink()
    before = (run / "analysis.json").read_text(encoding="utf-8")
    assert cli.main(["analyze", "--run", str(run)]) == 1
    assert "Zorunlu dosya eksik" in capsys.readouterr().err
    assert (run / "analysis.json").read_text(encoding="utf-8") == before   # eski analiz ezilmedi


def test_m6_header_only_file_means_no_data_not_error(tmp_path):
    """Kaynakların hiç veri vermediği gerçek durum: fetch başlık satırını yine de yazar -> boş sonuç, hata yok."""
    run = _copy_sample(tmp_path)
    p = run / "processed" / "timeseries.csv"
    p.write_text(p.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    assert read_timeseries(run) == {}


def test_m6_corrupt_header_is_integrity_error(tmp_path):
    run = _copy_sample(tmp_path)
    (run / "processed" / "timeseries.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(RunIntegrityError, match="eksik sütunlar"):
        read_timeseries(run)


# --- Madde 3: bozuk model yanıtı çökme yaratmaz ve kabul edilmez ----------------------------------------------

import json  # noqa: E402

from trendpipe.checks import review, structured_as_text  # noqa: E402
from trendpipe.llm import interpret, render_markdown  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
RUN = json.loads((FIX / "run_20261120_rows.json").read_text(encoding="utf-8"))
ROWS, NAMES, W = RUN["rows"], RUN["names"], RUN["window"]
GOOD = {"ozet": "Palto ilgisi geçen yılın da üzerinde.",
        "one_cikanlar": [{"terim": "Palto", "kaynak": "Google Trends", "dayanak": "Dönemsel ve yıllık karşılaştırma.",
                          "neden_onemli": "Yakın dönemde arttı ve geçen yılın aynı döneminden yüksek."}],
        "urun_katkisi": [{"terim": "Palto", "oneri": "Öne çıkarmayı destekleyebilir."}],
        "soyleyemediklerimiz": ["Veriler satın alma niyetini göstermez."]}

BROKEN = [
    pytest.param({**GOOD, "one_cikanlar": None}, id="one_cikanlar-null"),
    pytest.param({**GOOD, "urun_katkisi": None}, id="urun_katkisi-null"),
    pytest.param({**GOOD, "soyleyemediklerimiz": None}, id="soyleyemediklerimiz-null"),
    pytest.param({**GOOD, "ozet": None}, id="ozet-null"),
    pytest.param({k: v for k, v in GOOD.items() if k != "urun_katkisi"}, id="alan-eksik"),
    pytest.param({**GOOD, "one_cikanlar": "Palto"}, id="liste-yerine-metin"),
    pytest.param({**GOOD, "one_cikanlar": [None, 3, "x"]}, id="bozuk-liste-ogeleri"),
    pytest.param({**GOOD, "urun_katkisi": [{"terim": None, "oneri": 5}]}, id="oge-alan-turu-yanlis"),
    pytest.param([GOOD], id="nesne-yerine-liste"),
]


@pytest.mark.parametrize("data", BROKEN)
def test_m3_broken_response_does_not_crash_and_is_rejected(data):
    rev = review(data, ROWS, NAMES, W)                      # eskiden TypeError
    assert rev["ok"] is False and rev["status"] == "rejected" and rev["issues"]
    structured_as_text(data)                                # metne çevirme de çökmez
    md = render_markdown({"data": data, "review": rev, "attempts": [{}], "chosen_attempt": 1, "elapsed_sec": 0},
                         ROWS, NAMES, {"model": "m", "temperature": 0.2, "created_at": "t", "run_id": "r", "window": W})
    assert "⚠️" in md


def test_m3_schema_error_skips_text_checks_and_marks_report():
    rev = review({**GOOD, "one_cikanlar": None}, ROWS, NAMES, W)
    assert rev["schema_ok"] is False
    assert rev["issues"] == ["'one_cikanlar' alanı eksik ya da türü yanlış."]   # metin denetimi bozuk veriye uygulanmadı
    md = render_markdown({"data": {**GOOD, "one_cikanlar": None}, "review": rev, "attempts": [{}],
                          "chosen_attempt": 1, "elapsed_sec": 0}, ROWS, NAMES,
                         {"model": "m", "temperature": 0.2, "created_at": "t", "run_id": "r", "window": W})
    assert "KABUL EDİLMEDİ" in md


def test_m3_good_response_still_accepted():
    rev = review(GOOD, ROWS, NAMES, W)
    assert rev["ok"] and rev["status"] == "accepted" and rev["schema_ok"]


def _ctx():
    return {"brand": {}, "window": W, "flat_threshold_pct": 15,
            "sources": {k: {"display": v, "description": "x"} for k, v in NAMES.items()}}


def test_m3_correction_loop_recovers_from_broken_first_answer(monkeypatch):
    answers = iter([json.dumps({**GOOD, "urun_katkisi": None}), json.dumps(GOOD)])
    monkeypatch.setattr("trendpipe.llm.chat", lambda *a, **k: {"content": next(answers), "elapsed_sec": 1.0})
    out = interpret(ROWS, _ctx(), {"model": "m"})
    assert out["status"] == "accepted" and out["chosen_attempt"] == 2


def test_m3_uncorrectable_answer_is_saved_as_rejected(monkeypatch):
    monkeypatch.setattr("trendpipe.llm.chat",
                        lambda *a, **k: {"content": json.dumps({**GOOD, "one_cikanlar": None}), "elapsed_sec": 1.0})
    out = interpret(ROWS, _ctx(), {"model": "m"})
    assert out["status"] == "rejected" and len(out["attempts"]) == 2


# --- Madde 1: Türkiye kararı yalnızca ana kaynaktan; diğer kaynaklar bağlam --------------------------------------

from trendpipe.analysis import Decision, Trend, term_decisions  # noqa: E402
from trendpipe.prompts import candidates  # noqa: E402


def _row(src, label, role, fetch="ok", scope=None):
    return {"source": src, "term_id": "hirka", "label": "Hırka", "query": "hırka", "fetch_status": fetch,
            "trend_label": label, "decision_role": role, "market_scope": scope or ("TR" if role == "primary"
                                                                                  else "global")}


def _decide(*rows):
    (d,) = term_decisions(list(rows))
    return d, candidates(list(rows))


def test_m1_primary_flat_is_kept_and_other_rise_is_only_context():
    d, c = _decide(_row("google_trends", Trend.NO_CHANGE, "primary"),
                   _row("wikimedia_en", Trend.SEASONAL_UP, "context"))
    assert d["decision_status"] == Decision.NO_CHANGE and d["trend_label"] == Trend.NO_CHANGE
    assert d["decision_source"] == "google_trends" and d["market_scope"] == "TR"
    assert d["usable"] is False and c == []                  # dünya geneli artış Türkiye adayı yapmadı
    assert d["context"][0] == {"source": "wikimedia_en", "market_scope": "global",
                               "trend_label": Trend.SEASONAL_UP, "conflict": True}


def test_m1_primary_insufficient_is_not_replaced():
    d, c = _decide(_row("google_trends", Trend.WEAK, "primary"), _row("wikimedia_en", Trend.ABOVE_SEASON_UP, "context"))
    assert d["decision_status"] == Decision.PRIMARY_INSUFFICIENT and d["trend_label"] is None
    assert d["weakened"] and not d["usable"] and c == [] and d["reasons"]


def test_m1_primary_missing_is_not_replaced():
    d, c = _decide(_row("google_trends", Trend.NO_DATA, "primary", fetch="rate_limited"),
                   _row("wikimedia_en", Trend.ABOVE_SEASON_UP, "context"))
    assert d["decision_status"] == Decision.PRIMARY_MISSING and d["weakened"] and c == []


def test_m1_conflicting_sources_keep_primary_decision_but_flag_it():
    d, c = _decide(_row("google_trends", Trend.ABOVE_SEASON_UP, "primary"),
                   _row("wikimedia_en", Trend.SEASONAL_DOWN, "context"))
    assert d["decision_status"] == Decision.SIGNAL and d["usable"] and d["weakened"]
    assert d["context"][0]["conflict"] and [r["source"] for r in c] == ["google_trends"]


def test_m1_real_sample_hirka_stays_flat_for_turkey(tmp_path):
    """Tamamlanma ölçütü: Türkiye ana kaynağı geçerli ve yatayken İngilizce Vikipedi yükselişi Türkiye için
    yükseliş kararı üretmiyor (20.11.2026 gerçek verisi)."""
    run = _copy_sample(tmp_path)
    assert cli.main(["analyze", "--run", str(run)]) == 0
    a = json.loads((run / "analysis.json").read_text(encoding="utf-8"))
    dec = {d["term_id"]: d for d in a["decisions"]}
    assert dec["hirka"]["decision_status"] == Decision.NO_CHANGE and dec["hirka"]["usable"] is False
    assert any(c["source"] == "wikimedia_en" and c["trend_label"] == Trend.SEASONAL_UP
               for c in dec["hirka"]["context"])
    assert dec["palto"]["usable"] and dec["palto"]["query"] == "kaşe kaban"
    assert {d["decision_source"] for d in a["decisions"]} == {"google_trends"}
    assert {r["source"] for r in candidates(a["rows"])} == {"google_trends"}


# --- Madde 7: mevsimsellik açıklamaları ölçümle sınırlı -------------------------------------------------------

import re  # noqa: E402

from trendpipe.prompts import MEANING, ONERI, SYSTEM_PROMPT, TREND_TR  # noqa: E402

_CLAIM = re.compile(r"mevsimsel|her yıl|sezon üstü|sezon altı|mevsimin olağan", re.I)


def test_m7_python_texts_make_no_seasonality_claim():
    for table in (TREND_TR, MEANING, ONERI):
        for label, text in table.items():
            assert not _CLAIM.search(text), (label, text)


def test_m7_prompt_forbids_claims_and_checker_rejects_them():
    assert "Mevsimsellik iddiası kurma" in SYSTEM_PROMPT
    bad = {**GOOD, "one_cikanlar": [{**GOOD["one_cikanlar"][0],
                                     "neden_onemli": "Her yıl tekrar eden mevsimsel artış; sezon üstü."}]}
    issues = " ".join(review(bad, ROWS, NAMES, W)["issues"])
    assert "mevsimsellik kanıtı değildir" in issues


# --- Madde 2: sayılar doğru kayıt, dönem ve yönle doğrulanır ------------------------------------------------

def _with_dayanak(text, term="Palto", oneri="Öne çıkarmayı destekleyebilir.", neden=None):
    item = {**GOOD["one_cikanlar"][0], "terim": term, "dayanak": text}
    if neden:
        item["neden_onemli"] = neden
    return {**GOOD, "ozet": f"{term} için sonuç.", "one_cikanlar": [item],
            "urun_katkisi": [{"terim": term, "oneri": oneri}]}


def _iss(data):
    return " | ".join(review(data, ROWS, NAMES, W)["issues"])


def test_m2_correct_numbers_pass():
    ok = _with_dayanak("Google Trends; yakın dönemde önceki döneme göre %72,1 arttı, yıllık %33,1 arttı.")
    assert review(ok, ROWS, NAMES, W)["ok"], _iss(ok)


def test_m2_swapped_percentages_rejected():
    """Tamamlanma ölçütü: Palto için dönemsel %33,1 ve yıllık %72,1 yazılan yanıt reddediliyor (eskiden ok: true)."""
    bad = _with_dayanak("Google Trends; dönemsel %33,1, yıllık %72,1.")
    rev = review(bad, ROWS, NAMES, W)
    assert not rev["ok"] and "yer değiştirmiş" in " ".join(rev["issues"])


def test_m2_value_of_other_term_rejected():
    bad = _with_dayanak("Google Trends; dönemsel %28,6 arttı.")           # Kazak'ın dönemsel değeri
    assert "başka bir kayda ait (Kazak / Google Trends)" in _iss(bad)


def test_m2_wrong_direction_rejected():
    nd = "Yakın dönemde azaldı; geçen yılın aynı dönemiyle benzer düzeyde."
    bad = _with_dayanak("Google Trends; dönemsel %-40,4.", term="Trençkot", oneri="Öne çıkarmak için erken.", neden=nd)
    assert review(bad, ROWS, NAMES, W)["ok"], _iss(bad)                  # doğru: Trençkot -40,4
    bad = _with_dayanak("Google Trends; dönemsel %40,4 arttı.", term="Trençkot", oneri="Öne çıkarmak için erken.",
                        neden=nd)
    assert "yönü yanlış" in _iss(bad)


def test_m2_numbers_in_suggestion_and_summary_are_bound_too():
    bad = _with_dayanak("Google Trends; dönemsel %72,1.", oneri="Yıllık %72,1 artış var, öne çıkarılabilir.")
    assert "yer değiştirmiş" in _iss(bad)
    bad = {**_with_dayanak("Google Trends; dönemsel %72,1."), "ozet": "Palto yıllık %72,1 arttı."}
    assert "yer değiştirmiş" in _iss(bad)


# --- Madde 4: çalıştırma durumları ve çıkış kodları --------------------------------------------------------

import sys as _sys  # noqa: E402
import types  # noqa: E402

import yaml  # noqa: E402
from conftest import END, FakeResponse, FakeSession, wiki_body  # noqa: E402

from trendpipe.analysis import RunStatus, analysis_status, fetch_status  # noqa: E402
from trendpipe.config import compute_window  # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "config" / "config.yaml"


def _fake_ollama(monkeypatch, reply):
    class Client:
        def __init__(self, host=None, timeout=None):
            pass

        def chat(self, model, messages, options=None, format=None):
            return {"message": {"content": reply if isinstance(reply, str) else json.dumps(reply)}}
    mod = types.ModuleType("ollama")
    mod.Client = Client
    monkeypatch.setitem(_sys.modules, "ollama", mod)


def _fetch_cfg(cfg, tmp_path, monkeypatch, responses, terms=("a", "b")):
    sess = FakeSession(responses, default=FakeResponse(429, "Too many requests"))
    cfg["window"]["yoy"] = False
    cfg["sources"] = {"wikimedia": {"enabled": True, "normalize_by_project": False, "max_retries": 0}}
    cfg["terms"] = [{"id": t, "label": t.upper(), "queries": {"wikimedia": f"Makale_{t}"}} for t in terms]
    cfg["analysis"]["low_volume"] = {}
    import trendpipe.sources as srcmod
    orig = srcmod.build_sources
    monkeypatch.setattr(cli, "build_sources", lambda c, only=None, user_agent="": orig(c, only, user_agent, sess))
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p


def test_m4_total_failure_is_not_reported_as_success(cfg, tmp_path, monkeypatch):
    p = _fetch_cfg(cfg, tmp_path, monkeypatch, {})                      # her istek 429
    rc = cli.main(["all", "--config", str(p), "--out-dir", str(tmp_path / "r"), "--end", END.isoformat(),
                   "--skip-llm"])
    run = next((tmp_path / "r").iterdir())
    m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert rc == 4 and m["status"] == RunStatus.FAILED and m["status_reasons"]
    assert not (run / "analysis.json").exists()                          # başarısız veri sonraki adıma geçmedi


def test_m4_partial_success_is_degraded_with_reasons(cfg, tmp_path, monkeypatch):
    w = compute_window(cfg, end=END)
    p = _fetch_cfg(cfg, tmp_path, monkeypatch, {"Makale_a": FakeResponse(200, wiki_body(w.start, [50] * 14))})
    rc = cli.main(["all", "--config", str(p), "--out-dir", str(tmp_path / "r"), "--end", END.isoformat(),
                   "--skip-llm"])
    run = next((tmp_path / "r").iterdir())
    m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    a = json.loads((run / "analysis.json").read_text(encoding="utf-8"))
    assert rc == 3 and m["status"] == a["status"] == RunStatus.DEGRADED
    assert "b" in m["status_reasons"][0] and a["primary_source_errors"][0]["term_id"] == "b"
    dec = {d["term_id"]: d["decision_status"] for d in a["decisions"]}
    assert dec == {"a": "no_change", "b": "primary_missing"}            # veri var-değişim yok ≠ veri yok


def test_m4_primary_source_without_data_fails_run():
    manifest = {"sources": {"google_trends": {}, "wikimedia": {}},
                "fetches": [{"source": "google_trends", "term_id": "a", "status": "rate_limited"},
                            {"source": "wikimedia", "term_id": "a", "status": "ok"}]}
    status, reasons = fetch_status(manifest, "google_trends")
    assert status == RunStatus.FAILED and "Ana kaynak" in reasons[0]
    assert analysis_status([{"label": "A", "decision_status": "primary_missing"}])[0] == RunStatus.FAILED


def test_m4_sample_run_is_ready(tmp_path):
    run = _copy_sample(tmp_path)
    assert cli.main(["analyze", "--run", str(run)]) == 0
    a = json.loads((run / "analysis.json").read_text(encoding="utf-8"))
    assert a["status"] == RunStatus.READY and a["primary_source"] == "google_trends" and a["primary_source_errors"] == []


def test_m4_rejected_model_answer_exits_nonzero(tmp_path, monkeypatch):
    run = _copy_sample(tmp_path)
    _fake_ollama(monkeypatch, {**GOOD, "one_cikanlar": None})          # iki denemede de bozuk
    assert cli.main(["interpret", "--config", str(CONFIG), "--run", str(run)]) == 4
    i = json.loads((run / "interpretation.json").read_text(encoding="utf-8"))
    assert i["status"] == "rejected" and len(i["attempts"]) == 2


def test_m4_accepted_model_answer_exits_zero(tmp_path, monkeypatch):
    run = _copy_sample(tmp_path)
    _fake_ollama(monkeypatch, GOOD)
    assert cli.main(["interpret", "--config", str(CONFIG), "--run", str(run)]) == 0
    assert json.loads((run / "interpretation.json").read_text(encoding="utf-8"))["status"] == "accepted"


def test_m4_failed_analysis_skips_model(tmp_path, monkeypatch):
    run = tmp_path / "20261118-231912"
    shutil.copytree(SAMPLE.parent / run.name, run)                       # Google Trends yok -> Türkiye kararı yok
    _fake_ollama(monkeypatch, "model çağrılmamalıydı")
    assert cli.main(["interpret", "--config", str(CONFIG), "--run", str(run)]) == 4
    i = json.loads((run / "interpretation.json").read_text(encoding="utf-8"))
    assert i["status"] == "skipped" and "attempts" not in i


# --- Madde 5: RAG / ürün eşleştirmeye devir dosyası ----------------------------------------------------------

from trendpipe.handoff import SCHEMA_VERSION, handoff_ok  # noqa: E402

_TERM_FIELDS = {"term_id": str, "label": str, "query": (str, type(None)), "source": (str, type(None)),
                "market": (str, type(None)), "decision_status": str, "usable": bool, "weakened": bool,
                "trend_label": (str, type(None)), "direction": (str, type(None)),
                "pop_change_pct": (float, int, type(None)), "yoy_change_pct": (float, int, type(None)),
                "data_quality": dict, "caveats": list, "context": list}


def _handoff(tmp_path):
    run = _copy_sample(tmp_path)
    assert cli.main(["analyze", "--run", str(run)]) == 0
    return json.loads((run / "handoff.json").read_text(encoding="utf-8"))


def test_m5_handoff_is_self_describing(tmp_path):
    """Tamamlanma ölçütü: dosya tek başına okunduğunda terimin kaynağı, pazarı, sorgusu ve kullanılabilirliği belli."""
    h = _handoff(tmp_path)
    assert h["schema_version"] == SCHEMA_VERSION and h["run_id"] == "20261120-212027" and handoff_ok(h)
    assert h["market"] == "TR" and h["decision_source"] == "google_trends" and h["status"] == "ready"
    assert h["periods"]["recent"] == ["2026-10-22", "2026-11-18"] and h["fetched_at"]
    for t in h["terms"]:
        for k, typ in _TERM_FIELDS.items():
            assert isinstance(t[k], typ), (t["term_id"], k)
    assert h["usable_terms"] == [t["term_id"] for t in h["terms"] if t["usable"]]


def test_m5_real_query_and_turkey_decision_are_kept(tmp_path):
    t = {x["term_id"]: x for x in _handoff(tmp_path)["terms"]}
    assert t["palto"]["query"] == "kaşe kaban" and t["bot"]["query"] == "kadın bot"
    assert any("kaşe kaban" in c and "genellenmemeli" in c for c in t["palto"]["caveats"])
    assert t["palto"]["usable"] and t["palto"]["direction"] == "up" and t["palto"]["pop_change_pct"] == 72.1
    assert t["hirka"]["usable"] is False and t["hirka"]["decision_status"] == "no_change"     # Türkiye'de yatay
    assert t["trenckot"]["usable"] and t["trenckot"]["direction"] == "down"                    # kanıt, öneri değil
    assert {c["market_scope"] for c in t["hirka"]["context"]} == {"tr-dil", "global"}


def test_m5_handoff_never_reads_model_text(tmp_path):
    h = _handoff(tmp_path)
    text = json.dumps(h, ensure_ascii=False)
    assert "ozet" not in text and "neden_onemli" not in text and "interpretation." in h["usage"]


def test_m5_failed_run_handoff_is_marked_unusable(tmp_path):
    run = tmp_path / "20261118-231912"
    shutil.copytree(SAMPLE.parent / run.name, run)                       # Google Trends yok
    assert cli.main(["analyze", "--run", str(run)]) == 0
    h = json.loads((run / "handoff.json").read_text(encoding="utf-8"))
    assert h["status"] == "failed" and not handoff_ok(h) and h["usable_terms"] == []
    assert all(t["decision_status"] == "primary_missing" for t in h["terms"])


def test_m2_numbers_without_percent_sign_are_bound_too():
    """06.12.2026 örneğinde model dayanağı '%' olmadan yazdı ("yakın dönem: -40,4, yıllık: -1,4"). Bu biçimde de
    yer değiştirme ve ters işaret reddedilir; tarihler sayı sanılmaz."""
    nd = "Yakın dönemde azaldı; geçen yılın aynı dönemiyle benzer düzeyde."
    kw = {"term": "Trençkot", "oneri": "Öne çıkarmak için erken.", "neden": nd}
    ok = _with_dayanak("Google Trends, yakın dönem: -40,4, yıllık: -1,4 (2026-10-22 → 2026-11-18)", **kw)
    assert review(ok, ROWS, NAMES, W)["ok"], _iss(ok)
    assert "yer değiştirmiş" in _iss(_with_dayanak("Google Trends, yakın dönem: -1,4, yıllık: -40,4", **kw))
    assert "yönü yanlış" in _iss(_with_dayanak("Google Trends, yakın dönem: +40,4, yıllık: -1,4", **kw))


def test_m2_numbers_in_limitations_are_bound_too():
    bad = {**_with_dayanak("Google Trends; dönemsel %72,1."),
           "soyleyemediklerimiz": ["Palto'nun yıllık %72,1 artışı tek yıla dayanır."]}
    assert "yer değiştirmiş" in _iss(bad)
