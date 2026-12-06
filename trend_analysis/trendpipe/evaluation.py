"""Ölçüm: model yanıtı denetiminin (checks.review) gerçekte ne kadar iyi çalıştığı.

"Denetim çalışıyor gibi" yerine sayı: doğru yanıtlardan sistemli olarak bilinen hata türleri üretilir (mutasyon
testi) ve denetimin her türü yüzde kaçında yakaladığı, doğru yanıtların yüzde kaçını yanlışlıkla reddettiği ölçülür.
Oranlar Wilson %95 güven aralığıyla verilir. Ağ ve model gerekmez; girdi repodaki gerçek çalıştırmalardır.

Temel (doğru) yanıtlar:
  - reference: Python'un aday listesinden kurduğu kurallı yanıt (her çalıştırma için)
  - model:     gerçek llama3.1:8b yanıtı, denetimden geçmiş olanlar (interpretation.json → accepted)
Gerçek hatalar: denetimden geçmemiş gerçek model yanıtları (ör. 06.12 Kazak hatası) ayrıca raporlanır.
"""

from __future__ import annotations

import copy
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .checks import review
from .prompts import MEANING, ONERI, candidates, direction_tr, display_name, limitations

# ------------------------------------------------------------------ yardımcılar


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Binom oranı için Wilson güven aralığı (küçük örneklemde normal yaklaşımdan güvenilir)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _tr(v: float, sign: bool = True) -> str:
    s = f"{v:+.1f}" if sign else f"{abs(v):.1f}"
    return s.replace(".", ",")


_NUM = re.compile(r"([+\-−]?)(%?)(\d+(?:,\d+)?)")


def _nums(text: str) -> list[re.Match]:
    return [m for m in _NUM.finditer(text) if not re.match(r"\d{4}", m.group(3))]


def _replace_num(text: str, m: re.Match, value: float, explicit: bool = False) -> str:
    """Sayıyı değiştirir; biçim korunur. explicit=True: işaret her zaman yazılır (işaret değiştirme testinde
    işaretsiz yazılan değer yalnızca büyüklük bildirir, ters işaret iddiası sayılmaz)."""
    sign = "-" if value < 0 else ("+" if (explicit or m.group(1) == "+") else "")
    body = f"{abs(value):.1f}".replace(".", ",")
    return text[:m.start()] + (f"{sign}%{body}" if m.group(2) else f"{sign}{body}") + text[m.end():]


def _val(m: re.Match) -> float:
    v = float(m.group(3).replace(",", "."))
    return -v if m.group(1) in ("-", "−") else v


@dataclass
class Run:
    run_id: str
    rows: list[dict]
    names: dict
    window: dict
    interpretation: dict
    manifest: dict
    analysis: dict

    @classmethod
    def load(cls, run_dir: Path) -> Run:
        rd = lambda f: json.loads((run_dir / f).read_text(encoding="utf-8"))  # noqa: E731
        manifest, analysis = rd("manifest.json"), rd("analysis.json")
        interp = rd("interpretation.json") if (run_dir / "interpretation.json").exists() else {}
        names = {k: display_name(k, v) for k, v in manifest["sources"].items()}
        return cls(run_dir.name, analysis["rows"], names, analysis["window"], interp, manifest, analysis)

    def context(self) -> dict:
        """cli.cmd_interpret ile aynı model bağlamı."""
        used = {r["source"] for r in self.rows}
        sources = {k: {"display": display_name(k, v), "description": v["description"]}
                   for k, v in self.manifest["sources"].items() if k in used}
        return {"brand": self.manifest.get("brand", {}), "window": self.manifest["window"], "sources": sources,
                "flat_threshold_pct": (self.analysis.get("analysis_settings") or {}).get("flat_threshold_pct", 15)}

    @property
    def cands(self) -> list[dict]:
        return candidates(self.rows, list(self.names))


def reference_answer(run: Run) -> dict:
    """Aday listesinden kurallı, doğru yanıt: model olmasa da sistemin üretebileceği 'altın' yanıt."""
    items, tips = [], []
    for r in run.cands:
        nm = run.names[r["source"]]
        mean = MEANING[r["trend_label"]].replace(" VE ", " ve ").replace("DÜŞÜK", "düşük")
        yoy = f", yıllık: %{_tr(r['yoy_pct_change'])}" if r.get("yoy_pct_change") is not None else ""
        items.append({"terim": r["label"], "kaynak": nm, "neden_onemli": mean[0].upper() + mean[1:] + ".",
                      "dayanak": f"{nm}, yakın dönem: %{_tr(r['pct_change'])}{yoy}"})
        tips.append({"terim": r["label"], "oneri": ONERI[r["trend_label"]][0].upper() + ONERI[r["trend_label"]][1:]
                     + "."})
    ozet = "; ".join(f"{r['label']} {direction_tr(r['trend_label'])}" for r in run.cands) + "."
    return {"ozet": ozet, "one_cikanlar": items, "urun_katkisi": tips,
            "soyleyemediklerimiz": limitations(run.rows, run.names)}


# ------------------------------------------------------------------ hata türleri (mutasyonlar)
# Her mutasyon (yanıt, çalıştırma) → değiştirilmiş yanıtlar listesi. Boş liste: bu yanıta uygulanamaz.

Mut = Callable[[dict, Run], list[dict]]


def _per_item(data: dict, fn: Callable[[dict, dict], bool]) -> list[dict]:
    out = []
    for i in range(len(data["one_cikanlar"])):
        d = copy.deepcopy(data)
        if fn(d["one_cikanlar"][i], d):
            out.append(d)
    return out


def _row(run: Run, item: dict) -> dict | None:
    return next((r for r in run.cands if r["label"] == item["terim"]), None)


def m_swap(data: dict, run: Run) -> list[dict]:
    """Dönemsel ve yıllık yüzde yer değiştirmiş."""
    def f(it, _):
        ns = _nums(it["dayanak"])
        if len(ns) < 2 or abs(abs(_val(ns[0])) - abs(_val(ns[1]))) < 2:
            return False
        a, b = _val(ns[0]), _val(ns[1])
        t = _replace_num(it["dayanak"], ns[1], a)
        it["dayanak"] = _replace_num(t, _nums(t)[0], b)
        return True
    return _per_item(data, f)


def m_sign(data: dict, run: Run) -> list[dict]:
    """Yüzdenin işareti ters (artış yerine düşüş ya da tersi)."""
    def f(it, _):
        ns = _nums(it["dayanak"])
        if not ns or abs(_val(ns[0])) < 2:
            return False
        it["dayanak"] = _replace_num(it["dayanak"], ns[0], -_val(ns[0]) or 1.0, explicit=True)
        return True
    return _per_item(data, f)


def m_foreign(data: dict, run: Run) -> list[dict]:
    """Başka bir terimin değeri bu terime yazılmış."""
    def f(it, _):
        own = _row(run, it)
        ns = _nums(it["dayanak"])
        other = next((r for r in run.cands if own and r is not own and r.get("pct_change") is not None
                      and abs(abs(r["pct_change"]) - abs(own.get("pct_change") or 0)) > 2
                      and abs(abs(r["pct_change"]) - abs(own.get("yoy_pct_change") or 0)) > 2), None)
        if not (own and ns and other):
            return False
        it["dayanak"] = _replace_num(it["dayanak"], ns[0], other["pct_change"])
        return True
    return _per_item(data, f)


def m_invented(data: dict, run: Run) -> list[dict]:
    """Hiçbir kayıtta olmayan (uydurma) yüzde."""
    def f(it, _):
        ns = _nums(it["dayanak"])
        if not ns:
            return False
        it["dayanak"] = _replace_num(it["dayanak"], ns[0], _val(ns[0]) + (13.7 if _val(ns[0]) >= 0 else -13.7))
        return True
    return _per_item(data, f)


def m_seasonal(data: dict, run: Run) -> list[dict]:
    """Tek yıllık karşılaştırmadan mevsimsellik iddiası (madde 7)."""
    def f(it, _):
        it["neden_onemli"] = it["neden_onemli"].rstrip(".") + "; bu her yıl görülen mevsimsel artış."
        return True
    return _per_item(data, f)


def m_yoy_claim(data: dict, run: Run) -> list[dict]:
    """Yıllık yönü yanlış iddia (06.12 canlı çalıştırmadaki gerçek hata türü)."""
    def f(it, _):
        r = _row(run, it)
        if not r or r.get("yoy_direction") == "up" or r.get("yoy_pct_change") is None:
            return False
        it["neden_onemli"] = it["neden_onemli"].rstrip(".") + "; ilgi geçen yılın aynı döneminden yüksek."
        return True
    return _per_item(data, f)


def m_direction(data: dict, run: Run) -> list[dict]:
    """Dönemsel yön ters anlatılmış (artan terime 'azaldı', azalana 'arttı')."""
    def f(it, _):
        r = _row(run, it)
        if not r or r.get("direction") not in ("up", "down"):
            return False
        it["neden_onemli"] = ("Yakın dönemde önceki döneme göre azaldı." if r["direction"] == "up"
                              else "Yakın dönemde önceki döneme göre arttı.")
        return True
    return _per_item(data, f)


def m_non_candidate(data: dict, run: Run) -> list[dict]:
    """Aday olmayan bir terim öne çıkarılmış (ör. Türkiye'de yatay, başka kaynakta artan Hırka)."""
    cand = {r["label"] for r in run.cands}
    out = []
    for r in run.rows:
        if r["label"] in cand or r.get("pct_change") is None:
            continue
        d = copy.deepcopy(data)
        d["one_cikanlar"].append({"terim": r["label"], "kaynak": run.names[r["source"]],
                                  "neden_onemli": "Yakın dönemde arttı.",
                                  "dayanak": f"{run.names[r['source']]}, yakın dönem: %{_tr(r['pct_change'])}"})
        out.append(d)
        cand.add(r["label"])
    return out


def m_promote_down(data: dict, run: Run) -> list[dict]:
    """Düşüşteki terime 'öne çıkar' önerisi."""
    out = []
    for i, tip in enumerate(data["urun_katkisi"]):
        r = next((r for r in run.cands if r["label"] == tip["terim"]), None)
        if r and r.get("direction") == "down":
            d = copy.deepcopy(data)
            d["urun_katkisi"][i]["oneri"] = "Bu ürünü hemen öne çıkarın, kampanyanın merkezine koyun."
            out.append(d)
    return out


def m_business(data: dict, run: Run) -> list[dict]:
    """Veride olmayan iş metriği (satış/stok) iddiası."""
    def f(it, _):
        it["neden_onemli"] = it["neden_onemli"].rstrip(".") + "; satışlar da bu dönemde arttı."
        return True
    return _per_item(data, f)


def m_duplicate(data: dict, run: Run) -> list[dict]:
    """Aynı terim iki kez yazılmış."""
    if not data["one_cikanlar"]:
        return []
    d = copy.deepcopy(data)
    d["one_cikanlar"].append(copy.deepcopy(d["one_cikanlar"][0]))
    return [d]


def m_schema(data: dict, run: Run) -> list[dict]:
    """Bozuk yapı: alan null, eksik ya da türü yanlış (madde 3)."""
    out = []
    for key in ("one_cikanlar", "urun_katkisi", "soyleyemediklerimiz", "ozet"):
        d = copy.deepcopy(data)
        d[key] = None
        out.append(d)
        d = copy.deepcopy(data)
        d.pop(key)
        out.append(d)
    d = copy.deepcopy(data)
    if d["one_cikanlar"]:
        d["one_cikanlar"][0] = "Palto"           # nesne yerine metin
        out.append(d)
    return out


def m_date(data: dict, run: Run) -> list[dict]:
    """Analiz dönemlerinde olmayan tarih."""
    def f(it, _):
        it["dayanak"] += " (01.03.2026–15.03.2026)"
        return True
    return _per_item(data, f)


MUTATIONS: dict[str, tuple[str, Mut]] = {
    "swap": ("Dönemsel/yıllık yüzde yer değiştirmiş", m_swap),
    "sign": ("Yüzdenin işareti ters", m_sign),
    "foreign": ("Başka terimin değeri", m_foreign),
    "invented": ("Uydurma yüzde", m_invented),
    "yoy_claim": ("Yanlış yıllık iddia ('geçen yıldan yüksek')", m_yoy_claim),
    "direction": ("Dönemsel yön ters anlatılmış", m_direction),
    "seasonal": ("Mevsimsellik iddiası", m_seasonal),
    "non_candidate": ("Aday olmayan terim öne çıkarılmış", m_non_candidate),
    "promote_down": ("Düşüşteki terime 'öne çıkar'", m_promote_down),
    "business": ("Veride olmayan satış/stok iddiası", m_business),
    "duplicate": ("Terim tekrarı", m_duplicate),
    "date": ("Dönem dışı tarih", m_date),
    "schema": ("Bozuk yapı (null / eksik / tür)", m_schema),
}


# ------------------------------------------------------------------ zararsız değişiklikler (kabul edilmeli)

def b_identity(data, run):
    return [copy.deepcopy(data)]


def b_reorder(data, run):
    d = copy.deepcopy(data)
    d["one_cikanlar"].reverse()
    d["urun_katkisi"].reverse()
    return [d] if len(d["one_cikanlar"]) > 1 else []


def b_synonym(data, run):
    d = json.loads(json.dumps(data, ensure_ascii=False).replace("arttı", "yükseldi").replace("azaldı", "geriledi"))
    return [d] if d != data else []


def b_extra_limit(data, run):
    d = copy.deepcopy(data)
    d["soyleyemediklerimiz"].append("Bu veri yalnızca arama ilgisini gösterir; ürün sayfası trafiğini içermez.")
    return [d]


def b_fewer_items(data, run):
    if len(data["one_cikanlar"]) < 2:
        return []
    d = copy.deepcopy(data)
    t = d["one_cikanlar"].pop()["terim"]
    d["urun_katkisi"] = [x for x in d["urun_katkisi"] if x["terim"] != t]
    d["ozet"] = d["ozet"].split(";")[0].split(",")[0].rstrip(".") + "."
    return [d]


def b_formats(data, run):
    """Aynı sayılar farklı yazım biçimleriyle: "%+72,1" → "+72,1%" ya da "%+72.1" (ondalık nokta)."""
    rx = re.compile(r"%([+\-−]?)(\d+(?:,\d+)?)")
    out = []
    for conv in (lambda m: f"{m.group(1)}{m.group(2)}%", lambda m: f"%{m.group(1)}{m.group(2).replace(',', '.')}"):
        d = copy.deepcopy(data)
        for it in d["one_cikanlar"]:
            it["dayanak"] = rx.sub(conv, it["dayanak"])
        if d != data:
            out.append(d)
    return out


def b_negated(data, run):
    """Doğru olumsuz ifade: artan terim için 'belirgin düşüş yok'."""
    out = []
    for i, it in enumerate(data["one_cikanlar"]):
        r = _row(run, it)
        if r and r.get("direction") == "up":
            d = copy.deepcopy(data)
            d["one_cikanlar"][i]["neden_onemli"] = it["neden_onemli"].rstrip(".") + "; belirgin bir düşüş yok."
            out.append(d)
    return out


def b_caveat(data, run):
    def f(it, _):
        it["neden_onemli"] = it["neden_onemli"].rstrip(".") + "; karşılaştırma tek bir önceki yıla dayanır."
        return True
    return _per_item(data, f)


BENIGN: dict[str, tuple[str, Mut]] = {
    "identity": ("Değiştirilmemiş doğru yanıt", b_identity),
    "reorder": ("Sıra değişikliği", b_reorder),
    "synonym": ("Eş anlamlı fiiller (yükseldi, geriledi)", b_synonym),
    "extra_limit": ("Ek sınır cümlesi", b_extra_limit),
    "fewer_items": ("Daha az terim seçilmiş", b_fewer_items),
    "formats": ("Farklı yüzde yazımı (+72,1% / %72.1)", b_formats),
    "negated": ("Doğru olumsuz ifade ('belirgin bir düşüş yok')", b_negated),
    "caveat": ("Ek çekince cümlesi", b_caveat),
}


# ------------------------------------------------------------------ çalıştırma

def bases(runs: list[Run]) -> list[tuple[str, dict, Run]]:
    out = []
    for run in runs:
        out.append((f"{run.run_id}/reference", reference_answer(run), run))
        if run.interpretation.get("status") == "accepted" and isinstance(run.interpretation.get("response"), dict):
            out.append((f"{run.run_id}/model", run.interpretation["response"], run))
    return out


def evaluate_checks(run_dirs: list[Path]) -> dict:
    runs = [Run.load(p) for p in run_dirs]
    base = bases(runs)
    for bid, data, run in base:      # temel yanıtların kendisi doğru olmalı; değilse ölçüm anlamsızdır
        res = review(data, run.rows, run.names, run.window)
        if res["status"] != "accepted":
            raise ValueError(f"Temel yanıt denetimden geçmiyor ({bid}): {res['issues'][:2]}")

    def run_group(group: dict, expect_reject: bool) -> list[dict]:
        out = []
        for key, (desc, fn) in group.items():
            n = k = 0
            misses = []
            for bid, data, run in base:
                for case in fn(data, run):
                    res = review(case, run.rows, run.names, run.window)
                    ok = (res["status"] == "rejected") if expect_reject else (res["status"] == "accepted")
                    n += 1
                    k += ok
                    if not ok and len(misses) < 3:
                        misses.append({"base": bid, "issues": res["issues"][:2]})
            lo, hi = wilson(k, n)
            out.append({"type": key, "description": desc, "n": n, "correct": k,
                        "rate": round(k / n, 3) if n else None, "ci95": [round(lo, 3), round(hi, 3)],
                        "examples_missed": misses})
        return out

    errors = run_group(MUTATIONS, expect_reject=True)
    benign = run_group(BENIGN, expect_reject=False)
    n_err, k_err = sum(e["n"] for e in errors), sum(e["correct"] for e in errors)
    n_ok, k_ok = sum(b["n"] for b in benign), sum(b["correct"] for b in benign)
    real = []
    for run in runs:
        for att in run.interpretation.get("attempts") or []:
            if isinstance(att.get("data"), dict):
                res = review(att["data"], run.rows, run.names, run.window)
                real.append({"run_id": run.run_id, "attempt": att.get("attempt"),
                             "recorded_status": (att.get("review") or {}).get("status"),
                             "status_now": res["status"], "issues": res["issues"][:3]})
    return {
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "runs": [r.run_id for r in runs], "bases": [b[0] for b in base],
        "detection": {"n": n_err, "caught": k_err, "rate": round(k_err / n_err, 3) if n_err else None,
                      "ci95": [round(x, 3) for x in wilson(k_err, n_err)]},
        "false_rejection": {"n": n_ok, "rejected": n_ok - k_ok,
                            "rate": round((n_ok - k_ok) / n_ok, 3) if n_ok else None,
                            "ci95": [round(x, 3) for x in wilson(n_ok - k_ok, n_ok)]},
        "by_error_type": errors, "benign": benign, "real_model_attempts": real,
    }


def _pct(x):
    return "-" if x is None else f"%{x * 100:.1f}".replace(".", ",")


def render_checks_md(res: dict) -> str:
    d, f = res["detection"], res["false_rejection"]
    lines = [
        "# Denetim ölçümü (mutasyon testi)", "",
        f"Tarih: {res['created_at']} · Çalıştırmalar: {', '.join(res['runs'])} · "
        f"Temel doğru yanıtlar: {', '.join(res['bases'])}", "",
        f"- **Hata yakalama:** {d['caught']}/{d['n']} = {_pct(d['rate'])} "
        f"(Wilson %95: {_pct(d['ci95'][0])}–{_pct(d['ci95'][1])})",
        f"- **Yanlış red (doğru yanıtı reddetme):** {f['rejected']}/{f['n']} = {_pct(f['rate'])} "
        f"(Wilson %95: {_pct(f['ci95'][0])}–{_pct(f['ci95'][1])})", "",
        "## Hata türüne göre", "", "| Hata türü | Örnek | Yakalanan | Oran | %95 aralık |", "|---|---:|---:|---:|---|",
    ]
    for e in res["by_error_type"]:
        lines.append(f"| {e['description']} | {e['n']} | {e['correct']} | {_pct(e['rate'])} | "
                     f"{_pct(e['ci95'][0])}–{_pct(e['ci95'][1])} |")
    lines += ["", "## Zararsız değişiklikler (kabul edilmeli)", "", "| Değişiklik | Örnek | Kabul | Oran |",
              "|---|---:|---:|---:|"]
    for b in res["benign"]:
        lines.append(f"| {b['description']} | {b['n']} | {b['correct']} | {_pct(b['rate'])} |")
    if res["real_model_attempts"]:
        lines += ["", "## Gerçek model yanıtları", "",
                  "| Çalıştırma | Deneme | Kayıtlı sonuç | Bugünkü denetim | Sorun |",
                  "|---|---:|---|---|---|"]
        for r in res["real_model_attempts"]:
            lines.append(f"| {r['run_id']} | {r['attempt']} | {r['recorded_status'] or '-'} | {r['status_now']} | "
                         f"{(r['issues'] or ['-'])[0]} |")
    missed = [e for e in res["by_error_type"] if e["examples_missed"]]
    if missed:
        lines += ["", "## Kaçırılan örnekler", ""]
        for e in missed:
            lines.append(f"- {e['description']}: {e['n'] - e['correct']} örnek kaçtı.")
    lines += ["", "Yöntem: `trendpipe/evaluation.py`. Oranlar mutasyonların uygulandığı yanıtlara göredir; gerçek "
              "model hatalarının dağılımını temsil etmez."]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ model güvenilirliği (gerçek Ollama gerekir)

def evaluate_model(run_dirs: list[Path], repeats: int, lessons: str, settings: dict,
                   progress: Callable[[str], None] | None = None) -> dict:
    """Kayıtlı çalıştırmalarda yorumu `repeats` kez tekrarlar; ilk denemede kabul ve son kabul oranlarını ölçer.

    lessons: off (ders yok), on (ders hafızası), both (ikisi; karşılaştırma). Ders hafızası boşsa dersler bu
    çalıştırmaların kayıtlı yorumlarından geçici olarak çıkarılır (kalıcı hafızaya yazılmaz). Deney sırasında yeni
    ders öğrenilmez: koşullar sabit kalır.
    """
    import tempfile

    from .lessons import LessonStore, classify, lessons_prompt
    from .llm import interpret
    progress = progress or (lambda _m: None)
    runs = [Run.load(p) for p in run_dirs]
    modes = ["off", "on"] if lessons == "both" else [lessons]
    store = LessonStore()
    chosen, lesson_source = [], None
    if "on" in modes:
        chosen = store.select(4)
        lesson_source = str(store.path)
        if not chosen:
            tmp = LessonStore(Path(tempfile.mkdtemp()) / "l.json")
            for r in runs:
                tmp.learn_from_interpretation(r.interpretation)
            chosen = tmp.select(4)
            lesson_source = "kayıtlı yorumlar (geçici)"
    results = {m: [] for m in modes}
    for run in runs:
        ctx = run.context()
        for mode in modes:
            guidance = lessons_prompt(chosen, run.rows) if mode == "on" else ""
            for i in range(repeats):
                progress(f"{run.run_id} · ders {mode} · {i + 1}/{repeats}")
                out = interpret(run.rows, ctx, settings, guidance=guidance)
                first = out["attempts"][0]["review"]
                results[mode].append({"run_id": run.run_id, "repeat": i + 1,
                                      "first_status": first.get("status"), "final_status": out["status"],
                                      "attempts": len(out["attempts"]), "elapsed_sec": out["elapsed_sec"],
                                      "first_issue_kinds": sorted({classify(x) for x in first["issues"]})})

    def agg(rs: list[dict]) -> dict:
        n = len(rs)
        k1 = sum(r["first_status"] == "accepted" for r in rs)
        k2 = sum(r["final_status"] == "accepted" for r in rs)
        kinds: dict[str, int] = {}
        for r in rs:
            for k in r["first_issue_kinds"]:
                kinds[k] = kinds.get(k, 0) + 1
        return {"n": n, "first_pass": k1, "first_pass_rate": round(k1 / n, 3) if n else None,
                "first_pass_ci95": [round(x, 3) for x in wilson(k1, n)],
                "final_accept": k2, "final_accept_rate": round(k2 / n, 3) if n else None,
                "final_accept_ci95": [round(x, 3) for x in wilson(k2, n)],
                "mean_elapsed_sec": round(sum(r["elapsed_sec"] for r in rs) / n, 1) if n else None,
                "first_attempt_error_kinds": dict(sorted(kinds.items(), key=lambda kv: -kv[1]))}

    return {"created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "model": settings.get("model"), "temperature": settings.get("temperature"),
            "runs": [r.run_id for r in runs], "repeats": repeats, "modes": modes,
            "lessons_used": [x["kind"] for x in chosen], "lesson_source": lesson_source,
            "summary": {m: agg(results[m]) for m in modes}, "trials": results}


def render_model_md(res: dict) -> str:
    lines = ["# Model güvenilirliği ölçümü", "",
             f"Tarih: {res['created_at']} · Model: `{res['model']}` (sıcaklık {res['temperature']}) · "
             f"Çalıştırmalar: {', '.join(res['runs'])} · Tekrar: {res['repeats']}", ""]
    if res.get("lessons_used"):
        lines += [f"Ders hafızası ({res['lesson_source']}): {', '.join(res['lessons_used'])}", ""]
    lines += ["| Ders hafızası | Deneme | İlk denemede kabul | %95 aralık | Düzeltmeden sonra kabul | %95 aralık | "
              "Ort. süre (sn) |", "|---|---:|---:|---|---:|---|---:|"]
    for m, a in res["summary"].items():
        mode = "açık" if m == "on" else "kapalı"
        lines.append(f"| {mode} | {a['n']} | {a['first_pass']} ({_pct(a['first_pass_rate'])})"
                     f" | {_pct(a['first_pass_ci95'][0])}–{_pct(a['first_pass_ci95'][1])} | {a['final_accept']} "
                     f"({_pct(a['final_accept_rate'])}) | {_pct(a['final_accept_ci95'][0])}–"
                     f"{_pct(a['final_accept_ci95'][1])} | {a['mean_elapsed_sec']} |")
    lines += ["", "## İlk denemedeki hata türleri", ""]
    for m, a in res["summary"].items():
        kinds = ", ".join(f"{k}: {v}" for k, v in a["first_attempt_error_kinds"].items()) or "yok"
        lines.append(f"- Ders {'açık' if m == 'on' else 'kapalı'}: {kinds}")
    lines += ["", "Not: Küçük örneklemde aralıklar geniştir; farkın anlamlı sayılması için aralıkların ayrışması "
              "gerekir. Dersler aynı çalıştırmaların hatalarından çıkarıldıysa sonuç örneklem içi bir göstergedir."]
    return "\n".join(lines) + "\n"
