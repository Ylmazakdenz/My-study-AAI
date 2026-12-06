"""Ölçüm (evaluation.py) ve ders hafızası (lessons.py).

Denetim ölçümü gerçek çalıştırmalar üzerinde koşar; buradaki eşikler bir gerilemeyi yakalamak içindir: denetim
zayıflarsa (bilinen bir hata türünü kaçırırsa) ya da doğru yanıtı reddetmeye başlarsa test kırılır.
Model gerektiren ölçüm, `trendpipe.llm.chat` sahte bir işlevle değiştirilerek test edilir.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from trendpipe import cli
from trendpipe import llm as llm_mod
from trendpipe.checks import review
from trendpipe.evaluation import MUTATIONS, Run, evaluate_checks, evaluate_model, reference_answer, wilson
from trendpipe.lessons import LessonStore, classify, lessons_prompt

ROOT = Path(__file__).resolve().parents[1]
RUNS = [ROOT / "data/sample/20261120-212027", ROOT / "data/sample/20261206-135539"]
CONFIG = ROOT / "config/config.yaml"


def test_wilson_interval_known_values():
    lo, hi = wilson(0, 10)
    assert lo == 0 and abs(hi - 0.2775) < 1e-3
    lo, hi = wilson(10, 10)
    assert abs(lo - 0.7225) < 1e-3 and hi == 1
    assert wilson(0, 0) == (0.0, 0.0)


@pytest.mark.parametrize("run_dir", RUNS, ids=lambda p: p.name)
def test_reference_answer_is_accepted(run_dir):
    run = Run.load(run_dir)
    assert review(reference_answer(run), run.rows, run.names, run.window)["status"] == "accepted"


def test_checker_catches_every_known_error_type_without_false_rejections():
    res = evaluate_checks(RUNS)
    by = {e["type"]: e for e in res["by_error_type"]}
    assert set(by) == set(MUTATIONS) and all(e["n"] > 0 for e in by.values())
    missed = {k: e["n"] - e["correct"] for k, e in by.items() if e["correct"] < e["n"]}
    assert not missed, missed
    assert res["false_rejection"]["rejected"] == 0 and res["false_rejection"]["n"] >= 30
    real = {(r["run_id"], r["attempt"]): r["status_now"] for r in res["real_model_attempts"]}
    assert real[("20261206-135539", 1)] == real[("20261206-135539", 2)] == "rejected"   # gerçek Kazak hatası
    assert real[("20261120-212027", 1)] == "accepted"


# --- ölçümün bulduğu açıkların regresyon testleri -----------------------------------------------------------

def _live():
    run = Run.load(RUNS[1])
    return run, reference_answer(run)


def test_sign_written_before_percent_is_checked():
    """'+%85,9' biçiminde işaret '%'den önce; eskiden işaretsiz sayılıyordu ve ters işaret geçiyordu."""
    run, base = _live()
    bad = copy.deepcopy(base)
    palto = next(i for i in bad["one_cikanlar"] if i["terim"] == "Palto")
    palto["dayanak"] = "Google Trends, yakın dönemde önceki döneme göre -%85,9, yıllık +%27,7"
    assert "yönü yanlış" in " ".join(review(bad, run.rows, run.names, run.window)["issues"])
    palto["dayanak"] = "Google Trends, yakın dönemde önceki döneme göre +%85,9, yıllık +%27,7"
    assert review(bad, run.rows, run.names, run.window)["status"] == "accepted"


def test_item_direction_is_judged_by_its_own_row_not_other_sources():
    """Palto Türkiye'de artıyor; Türkçe Vikipedi'deki düşüş 'azaldı' iddiasını artık geçirmiyor."""
    run, base = _live()
    bad = copy.deepcopy(base)
    next(i for i in bad["one_cikanlar"] if i["terim"] == "Palto")["neden_onemli"] = "Yakın dönemde azaldı."
    assert "dönemsel yönü 'up'" in " ".join(review(bad, run.rows, run.names, run.window)["issues"])


def test_yoy_claim_without_term_name_in_clause_is_checked():
    """Gerçek 06.12 hatasının öğe içindeki biçimi: terim adı geçmeyen parçada 'geçen yıldan yüksek'."""
    run, base = _live()
    bad = copy.deepcopy(base)
    k = next(i for i in bad["one_cikanlar"] if i["terim"] == "Kazak")
    k["neden_onemli"] = "Yakın dönemde arttı; ilgi geçen yılın aynı döneminden yüksek."
    assert "yıllık yönü 'flat'" in " ".join(review(bad, run.rows, run.names, run.window)["issues"])


def test_negated_direction_is_not_a_claim():
    run = Run.load(RUNS[0])                       # Bot / Çizme: geçen yıldan yüksek, son dönemde sabit
    data = reference_answer(run)
    bot = next(i for i in data["one_cikanlar"] if i["terim"] == "Bot / Çizme")
    bot["neden_onemli"] = "İlgi geçen yılın aynı döneminden yüksek, yakın dönemde belirgin artış yok."
    assert review(data, run.rows, run.names, run.window)["status"] == "accepted"


# --- ders hafızası ---------------------------------------------------------------------------------------------

def _interp(run_dir: Path) -> dict:
    return json.loads((run_dir / "interpretation.json").read_text(encoding="utf-8"))


def test_classify_real_issue_messages():
    assert classify("'Kazak' için 'geçen yıldan yüksek' iddiası var ama hesaplanan yıllık yön farklı") == "yoy_claim"
    assert classify("'Palto' için dönemsel ve yıllık yüzdeler yer değiştirmiş: %33.1") == "swap"
    assert classify("'one_cikanlar' alanı eksik ya da türü yanlış.") == "schema"
    assert classify("tamamen başka bir şey") == "other"


def test_learn_from_recorded_live_run_and_render_with_current_data(tmp_path):
    store = LessonStore(tmp_path / "l.json")
    assert store.learn_from_interpretation(_interp(RUNS[1])) == ["yoy_claim"]
    les = store.select()
    assert les[0]["kind"] == "yoy_claim" and les[0]["count"] == 2 and "20261206-135539" in les[0]["runs"]
    live_rows = Run.load(RUNS[1]).rows
    text = lessons_prompt(les, live_rows)
    assert "Kazak (yıllık %+6,4" in text and "YAZILAMAZ" in text
    # Aynı ders başka bir çalıştırmada o çalıştırmanın sayılarıyla somutlanır (eski sayı taşınmaz)
    other = lessons_prompt(les, Run.load(RUNS[0]).rows)
    assert "Kazak" not in other and "Trençkot (yıllık %-1,4" in other
    assert store.clear() == 1 and store.select() == []


def test_lessons_change_prompt_and_are_learned_after_interpret(tmp_path, monkeypatch):
    run = tmp_path / RUNS[1].name
    shutil.copytree(RUNS[1], run)
    lessons_file = Path(__import__("os").environ["TRENDPIPE_LESSONS"])
    LessonStore(lessons_file).learn(["'X' için dönemsel ve yıllık yüzdeler yer değiştirmiş"], "eski")
    seen = []
    bad = _interp(RUNS[1])["attempts"][0]["data"]          # gerçek hatalı yanıt (Kazak)

    def fake_chat(messages, settings, fmt=None):
        seen.append(messages[1]["content"])
        return {"content": json.dumps(bad, ensure_ascii=False), "elapsed_sec": 0.01}
    monkeypatch.setattr(llm_mod, "chat", fake_chat)
    assert cli.main(["interpret", "--config", str(CONFIG), "--run", str(run)]) == 4
    assert "GEÇMİŞ ÇALIŞTIRMALARDAN DERSLER" in seen[0] and "Palto dönemsel %+85,9" in seen[0]
    i = _interp(run)
    assert i["lessons_used"] == ["swap"] and i["lessons_learned"] == ["yoy_claim"]
    assert {x["kind"] for x in LessonStore(lessons_file).select()} == {"swap", "yoy_claim"}


def test_lessons_can_be_disabled_in_config(tmp_path, monkeypatch):
    import yaml
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg["learning"]["enabled"] = False
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    run = tmp_path / RUNS[1].name
    shutil.copytree(RUNS[1], run)
    lessons_file = Path(__import__("os").environ["TRENDPIPE_LESSONS"])
    LessonStore(lessons_file).learn(["'X' için dönemsel ve yıllık yüzdeler yer değiştirmiş"], "eski")
    seen = []
    good = reference_answer(Run.load(RUNS[1]))
    monkeypatch.setattr(llm_mod, "chat", lambda m, s, fmt=None: seen.append(m[1]["content"]) or
                        {"content": json.dumps(good, ensure_ascii=False), "elapsed_sec": 0.01})
    assert cli.main(["interpret", "--config", str(p), "--run", str(run)]) == 0
    assert "DERSLER" not in seen[0] and _interp(run)["lessons_used"] == []


def test_model_evaluation_compares_lessons_on_and_off(monkeypatch):
    """Sahte model: istemde ders yoksa gerçek Kazak hatasını yapar, ders varsa doğru yanıt verir."""
    run = Run.load(RUNS[1])
    bad = _interp(RUNS[1])["attempts"][0]["data"]
    good = reference_answer(run)

    def fake_chat(messages, settings, fmt=None):
        ans = good if "DERSLER" in messages[1]["content"] else bad
        return {"content": json.dumps(ans, ensure_ascii=False), "elapsed_sec": 0.5}
    monkeypatch.setattr(llm_mod, "chat", fake_chat)
    res = evaluate_model([RUNS[1]], repeats=3, lessons="both", settings={"model": "sahte", "temperature": 0.2})
    off, on = res["summary"]["off"], res["summary"]["on"]
    assert off["first_pass"] == 0 and off["first_attempt_error_kinds"] == {"yoy_claim": 3}
    assert on["first_pass"] == 3 and on["final_accept"] == 3
    assert res["lessons_used"] == ["yoy_claim"] and res["lesson_source"] == "kayıtlı yorumlar (geçici)"
