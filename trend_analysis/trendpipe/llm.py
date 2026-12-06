"""Model bağlantısı ve yorum adımı.

Bağlantı yöntemi hocanın notebook'undakiyle aynıdır: `ollama` Python paketi + Ollama sunucusu. Hocanın kodu
`ollama.chat(model=..., ...)` çağırır (varsayılan adres http://localhost:11434); burada aynı çağrı
`ollama.Client(host=...)` ile yapılır, böylece adres ve model .env'den değiştirilebilir (yerel Ollama ya da Colab).

Yorum adımı (interpret):
1. Python adayları, kanıtları ve sınırları hazırlar (prompts.py).
2. Model JSON şemasına uyan yanıt verir (Ollama `format` parametresi).
3. Yanıt denetlenir (checks.review). Sorun varsa model, sorunlar listelenerek bir kez daha yanıtlamaya çağrılır
   (öz-düzeltme döngüsü). En az sorunlu yanıt kullanılır; kalan sorunlar raporda açıkça yazılır.
4. Rapor (markdown) Python tarafından oluşturulur.
"""

from __future__ import annotations

import json
import time

from .checks import _norm, items, review
from .logs import get_logger
from .prompts import (
    RESPONSE_SCHEMA,
    SYSTEM_PROMPT,
    TREND_TR,
    _pct,
    _val,
    build_user_prompt,
    candidates,
    evidence_line,
    limitations,
    reason_tr,
    value_unit,
)

log = get_logger("llm")


class LLMError(RuntimeError):
    pass


def chat(messages: list[dict], settings: dict, fmt: dict | str | None = None) -> dict:
    try:
        import ollama  # type: ignore
    except ImportError as exc:
        raise LLMError("'ollama' paketi kurulu değil: pip install -r requirements.txt") from exc

    client = ollama.Client(host=settings["host"], timeout=settings.get("timeout"))
    t0 = time.monotonic()
    kwargs = {"format": fmt} if fmt is not None else {}
    try:
        resp = client.chat(model=settings["model"], messages=messages,
                           options={"temperature": settings.get("temperature", 0.2)}, **kwargs)
    except Exception as exc:  # bağlantı reddi, model yok, zaman aşımı...
        hint = ""
        msg = str(exc).lower()
        if "connect" in msg or "refused" in msg:
            hint = (" | İpucu: Ollama çalışıyor mu? Mac'te Ollama uygulamasını açın (ya da terminalde "
                    "'ollama serve'); Colab'da notebook'un sunucu hücresini çalıştırın. OLLAMA_HOST'u kontrol edin.")
        elif "not found" in msg:
            hint = (f" | İpucu: model indirilmemiş olabilir: ollama pull {settings['model']} "
                    "(ya da .env'deki OLLAMA_MODEL'i indirdiğiniz modelle değiştirin)")
        raise LLMError(f"{type(exc).__name__}: {exc}{hint}") from exc
    return {"content": resp["message"]["content"], "elapsed_sec": round(time.monotonic() - t0, 2)}


def ping(settings: dict) -> dict:
    """Bağlantıyı doğrulamak için basit istek."""
    return chat([{"role": "user", "content": "Bağlantı testi. Sadece 'Merhaba, bağlantı çalışıyor.' yaz."}],
                settings)


def _parse(content: str):
    try:
        return json.loads(content)
    except (ValueError, TypeError):
        # Bazı modeller JSON'u ```json ... ``` içine alabiliyor
        s = content.strip().strip("`")
        if s.lower().startswith("json"):
            s = s[4:]
        try:
            return json.loads(s)
        except (ValueError, TypeError):
            return None


def interpret(rows: list[dict], context: dict, settings: dict, max_attempts: int = 2, guidance: str = "") -> dict:
    """guidance: isteğe eklenecek ek yönlendirme (ders hafızası, lessons.lessons_prompt). Boşsa istem değişmez."""
    names = {k: v["display"] for k, v in context["sources"].items()}
    user = build_user_prompt(rows, context) + (f"\n\n{guidance}" if guidance else "")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]
    attempts = []
    total = 0.0
    for i in range(max_attempts):
        try:
            out = chat(messages, settings, fmt=RESPONSE_SCHEMA)
        except LLMError as exc:
            if not attempts:
                raise
            log.warning("yorum denemesi %d başarısız (%s); önceki deneme kullanılacak", i + 1, exc)
            break
        total += out["elapsed_sec"]
        data = _parse(out["content"])
        rev = review(data, rows, names, context.get("window")) if data is not None else \
            {"ok": False, "status": "rejected", "schema_ok": False, "issues": ["Yanıt geçerli JSON değil."],
             "structural_issues": ["JSON değil"], "unmatched_percentages": [],
             "note": "Yanıt geçerli JSON değil; kabul edilmedi ve sonraki aşamaya aktarılmamalı."}
        attempts.append({"attempt": i + 1, "raw": out["content"], "data": data, "review": rev,
                         "elapsed_sec": out["elapsed_sec"]})
        log.info("yorum denemesi %d: %d sorun", i + 1, len(rev["issues"]))
        if rev["ok"]:
            break
        if i + 1 < max_attempts:
            messages = messages + [
                {"role": "assistant", "content": out["content"]},
                {"role": "user", "content": "Yanıtında şu sorunlar var:\n" + "\n".join(f"- {x}" for x in rev["issues"])
                 + "\nKurallara uyarak JSON yanıtını düzeltip yeniden ver."},
            ]
    # En iyi deneme: önce geçerli JSON, sonra en az kural (şema/aday) ihlali, sonra en az metin sorunu
    best = min(attempts, key=lambda a: (a["data"] is None, len(a["review"].get("structural_issues", [])),
                                        len(a["review"]["issues"])))
    # status: accepted yalnızca seçilen deneme tüm denetimlerden geçtiyse; aksi halde rejected (sonraki aşama okumaz).
    return {"data": best["data"], "review": best["review"], "chosen_attempt": best["attempt"],
            "status": best["review"].get("status", "accepted" if best["review"]["ok"] else "rejected"),
            "attempts": attempts, "messages": messages, "elapsed_sec": round(total, 2)}


def evidence_table(rows: list[dict], names: dict) -> str:
    """Python'un hesapladığı tüm sonuçlar (modelden bağımsız, doğrulama için)."""
    order = list(TREND_TR)
    out = ["| Terim | Kaynak | Birim | Dönemsel değişim | Yıllık değişim | Etiket |", "|---|---|---|---:|---:|---|"]
    for r in sorted(rows, key=lambda r: (order.index(r.get("trend_label", "veri_yok")), r["source"], r["label"])):
        lab = TREND_TR.get(r.get("trend_label"), "-")
        if r.get("signal") in ("no_data", "insufficient"):
            lab += f" ({reason_tr(r)})"
        pop = (f"{_val(r, r.get('baseline_mean'))} → {_val(r, r.get('recent_mean'))} ({_pct(r.get('pct_change'))})"
               if r.get("baseline_mean") is not None else "-")
        yoy = (f"{_val(r, r.get('yoy_ly_mean'))} → {_val(r, r.get('yoy_recent_mean'))} "
               f"({_pct(r.get('yoy_pct_change'))})"
               if r.get("yoy_pct_change") is not None else "-")
        unit = value_unit(r) if r.get("baseline_mean") is not None or r.get("yoy_pct_change") is not None else "-"
        out.append(f"| {r['label']} | {names.get(r['source'], r['source'])} | {unit} | {pop} | {yoy} | {lab} |")
    return "\n".join(out)


def render_markdown(result: dict, rows: list[dict], names: dict, meta: dict) -> str:
    """Raporu Python oluşturur; modelin metinleri ilgili yerlere yerleştirilir."""
    rev = result["review"]
    data = result["data"] if isinstance(result.get("data"), dict) else {}
    w = meta["window"]
    # Eşleştirme, denetimle (checks._norm) aynı kuralla yapılır; büyük/küçük harf ve Türkçe I/İ farkı sorun olmaz.
    by_key = {(_norm(r["label"]), r["source"]): r for r in rows}
    alias = {}
    for key, disp in names.items():
        alias[_norm(key)] = key
        alias[_norm(disp)] = key
    lines = [
        "# Trend yorumu", "",
        f"- Model: `{meta['model']}` (Ollama), sıcaklık {meta['temperature']} — {meta['created_at']} — "
        f"{result['elapsed_sec']} sn, {len(result['attempts'])} deneme (kullanılan: {result['chosen_attempt']})",
        f"- Çalıştırma: `{meta['run_id']}` — yakın dönem {w['recent_start']} → {w['recent_end']}"
        + (f", geçen yılın aynı dönemi {w['ly_start']} → {w['ly_end']}" if w.get("ly_start") else ""),
        f"- Tutarlılık kontrolü: {'✅' if rev['ok'] else '⚠️'} {rev['note']}",
        *[f"  - {i}" for i in rev["issues"]],
        "",
    ]
    if not rev.get("schema_ok", True):
        lines += ["> **KABUL EDİLMEDİ:** Model yanıtı beklenen biçimde değil. Aşağıdaki model bölümleri boş ya da "
                  "eksik olabilir; bu yorum sonraki aşamada kullanılmamalı. Python'un hesapladığı sonuçlar en "
                  "alttaki tabloda.", ""]
    if isinstance(data.get("ozet"), str) and data["ozet"].strip():
        lines += ["## Özet", "", data["ozet"].strip(), ""]

    lines += ["## 1. Öne çıkan terimler", ""]
    cands = candidates(rows, list(names))
    cand_keys = {(_norm(r["label"]), r["source"]) for r in cands}
    chosen = []
    for it in items(data, "one_cikanlar"):
        if not isinstance(it, dict):
            continue
        src = alias.get(_norm(str(it.get("kaynak", ""))), it.get("kaynak"))
        r = by_key.get((_norm(str(it.get("terim", ""))), src))
        if not r or (_norm(r["label"]), r["source"]) not in cand_keys or r in chosen:
            continue  # aday olmayan ya da tekrarlanan seçim rapora girmez (uyarılarda listelenir)
        chosen.append(r)
        lines.append(f"- **{it.get('terim')}** ({names.get(src, it.get('kaynak'))}) — "
                     f"*{TREND_TR.get(r['trend_label'])}*: {it.get('neden_onemli') or '(model yazmadı)'}")
    chosen_terms = {_norm(r["label"]) for r in chosen}
    if not chosen:
        lines.append("- Güvenilir bir değişim gösteren terim yok." if not cands else
                     "- Model öne çıkan terim seçmedi.")

    lines += ["", "## 2. Destekleyen ölçüm ve dönem", ""]
    model_dayanak = {}
    for it in items(data, "one_cikanlar"):
        if isinstance(it, dict):
            src = alias.get(_norm(str(it.get("kaynak", ""))), it.get("kaynak"))
            model_dayanak[(_norm(str(it.get("terim", ""))), src)] = it.get("dayanak")
    for r in chosen:
        lines.append(f"- **{r['label']}** ({names.get(r['source'], r['source'])}): "
                     f"{model_dayanak.get((_norm(r['label']), r['source'])) or '(model yazmadı)'}")
        lines.append("  - *Python hesabı:* " + evidence_line(r, names)[2:])
    if not chosen:
        lines.append("- Öne çıkan terim olmadığı için kanıt satırı yok.")

    lines += ["", "## 3. Ürün seçimine olası katkı", ""]
    shown: set[str] = set()
    for it in items(data, "urun_katkisi"):
        t = _norm(str(it.get("terim", ""))) if isinstance(it, dict) else ""
        if t in chosen_terms and t not in shown:  # terim başına tek öneri
            shown.add(t)
            lines.append(f"- **{it.get('terim')}**: {it.get('oneri') or '(model yazmadı)'}")
    if not shown:
        lines.append("- (yok)")

    lines += ["", "## 4. Bu veriyle söyleyemediklerimiz", ""]
    lines += [f"- {x}" for x in items(data, "soyleyemediklerimiz") if isinstance(x, str)] or ["- (model yazmadı)"]
    lines += ["", "**Sistem notları (Python):**", ""] + [f"- {x}" for x in limitations(rows, names)]

    lines += ["", "---", "", "## Ek: Python'un hesapladığı tüm sonuçlar (modelden bağımsız)", "",
              evidence_table(rows, names), ""]
    return "\n".join(lines)
