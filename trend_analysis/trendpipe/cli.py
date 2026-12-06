"""Komut satırı (yalnızca argüman okuma ve ekrana yazma; iş pipeline.py'de).

  trendpipe check-llm                       # model bağlantısını test et
  trendpipe fetch                           # veriyi çek ve kaydet
  trendpipe analyze --run latest            # değişimi hesapla (ağ gerekmez)
  trendpipe interpret --run latest          # modele yorumlat
  trendpipe all                             # hepsi sırayla
  trendpipe mcp --root .                    # ajan araçlarını MCP sunucusu olarak sun (stdio)
  trendpipe eval checks                     # denetimin hata yakalama / yanlış red oranı (ağ ve model gerekmez)
  trendpipe eval model --lessons both       # modelin güvenilirliği; ders hafızası açık/kapalı karşılaştırması
  trendpipe lessons list|learn|clear        # ders hafızası (öğrenme mekanizması)
`trendpipe` komutu yerine `python -m trendpipe` da kullanılabilir.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import __version__
from .cache import FetchCache
from .config import ConfigError, compute_window, llm_settings, load_config, load_env, parse_terms, user_agent
from .llm import LLMError, interpret, ping, render_markdown
from .logs import attach_run_log, detach_run_log, setup_console
from .models import FetchResult, FetchStatus, Term
from .pipeline import analyze_dir, fetch_run
from .prompts import TREND_TR, display_name
from .sources import build_sources
from .storage import read_json, resolve_run_dir, write_json

STATUS_ICON = {FetchStatus.OK: "OK ", FetchStatus.EMPTY: "BOŞ", FetchStatus.NOT_FOUND: "YOK",
               FetchStatus.ERROR: "HATA", FetchStatus.SKIPPED: "ATLA"}


def _csv_list(s: str | None) -> list[str] | None:
    return [x.strip() for x in s.split(",") if x.strip()] if s else None


def _pct(v) -> str:
    return f"{v:+.1f}%" if v is not None else "-"


# ---------------- komutlar ----------------

def cmd_check_llm(args) -> int:
    s = llm_settings()
    print(f"Model bağlantısı deneniyor: host={s['host']} model={s['model']}")
    try:
        out = ping(s)
    except LLMError as exc:
        print(f"[HATA] {exc}", file=sys.stderr)
        return 2
    print(f"[OK] {out['elapsed_sec']} sn — yanıt: {out['content'].strip()}")
    return 0


def _print_fetch(res: FetchResult, t: Term) -> None:
    if res.status == FetchStatus.OK:
        detail = f"{len(res.points)} nokta"
        if res.error:
            detail += f" ({res.error})"
    else:
        detail = " ".join((res.error or "").split())
    if res.attempts > 1:
        detail = f"({res.attempts}. deneme) {detail}"
    series = "yıllık" if res.series == "yoy" else "dönem"
    icon = "ÖNB" if res.from_cache else STATUS_ICON[res.status]
    if res.from_cache:
        detail += f" — önbellek: {res.fetched_at} tarihli istek"
    print(f"  [{icon:4}] {res.source:13} {series:6} {t.label:16} {res.query!r:22} {detail[:120]}")


def cmd_fetch(args) -> Path:
    cfg = load_config(args.config)
    terms = parse_terms(cfg, _csv_list(args.terms), args.term)
    window = compute_window(cfg, end=date.fromisoformat(args.end) if args.end else None)
    sources = build_sources(cfg, _csv_list(args.sources), user_agent=user_agent())
    if not sources:
        raise ConfigError("Açık kaynak yok. config'te 'enabled: true' yapın ya da --sources verin.")
    print(f"Dönem: önceki {window.baseline_start}–{window.baseline_end} | yakın {window.recent_start}–"
          f"{window.recent_end}" + (f" | geçen yıl {window.ly_start}–{window.ly_end}" if window.has_yoy else ""))
    print(f"Kaynaklar: {', '.join(s.name for s in sources)} | Terimler: {', '.join(t.label for t in terms)}\n")
    cc = cfg.get("cache") or {}
    cache = FetchCache(cc.get("dir", "data/cache"), cc.get("ttl_hours", 24), cc.get("enabled", True))
    run_dir = fetch_run(cfg, terms, window, sources, args.out_dir, config_file=args.config, on_result=_print_fetch,
                        cache=cache, refresh=args.refresh)
    m = read_json(run_dir / "manifest.json")
    ok = sum(r["status"] == FetchStatus.OK for r in m["fetches"])
    cached = sum(bool(r.get("from_cache")) for r in m["fetches"])
    note = f" ({cached} tanesi önbellekten, kaynağa gidilmedi)" if cached else ""
    print(f"\n{ok}/{len(m['fetches'])} istek veri döndürdü{note}. Kayıt: {run_dir}/ (manifest.json, raw/, "
          "processed/, run.log)")
    if cached and not args.refresh:
        print(f"Önbellek süresi {cache.ttl_hours:g} saat; kaynaktan yeniden çekmek için: --refresh")
    _print_status("Veri çekme", m.get("status"), m.get("status_reasons"))
    return run_dir


# Çıkış kodları (README → "Çıkış kodları"). 1: ayar/dosya hatası, 2: modele bağlanılamadı (mevcut).
EXIT = {"ready": 0, "accepted": 0, "degraded": 3, "failed": 4, "rejected": 4, "skipped": 4}


def _print_status(stage: str, status: str | None, reasons: list[str] | None) -> None:
    icon = {"ready": "✅", "accepted": "✅", "degraded": "⚠️", "failed": "❌", "rejected": "❌", "skipped": "❌"}
    print(f"\n{stage} durumu: {icon.get(status, '?')} {status}", file=sys.stderr if status != "ready" else sys.stdout)
    for r in reasons or []:
        print(f"  - {r}", file=sys.stderr if status != "ready" else sys.stdout)


def cmd_analyze(args, run_dir: Path | None = None) -> Path:
    run_dir = run_dir or resolve_run_dir(args.run, args.out_dir)
    # Analiz ayarları varsayılan olarak GÜNCEL config'ten alınır (düzeltilen yöntemler eski kayıtlara da uygulanır);
    # --use-run-config ile çalıştırma anındaki ayarlar kullanılır. Kullanılan ayarlar analysis.json'a yazılır.
    if getattr(args, "use_run_config", False):
        a = read_json(run_dir / "manifest.json").get("analysis_settings", {})
    else:
        a = load_config(args.config)["analysis"]
    from .pipeline import term_audiences
    rows = analyze_dir(run_dir, a, term_audiences(load_config(args.config)))
    an = read_json(run_dir / "analysis.json")
    print(f"Analiz: {run_dir}/analysis.csv  (durum: {an.get('status')})\n")
    print(f"  {'kaynak':13} {'terim':16} {'dönemsel':>9} {'yıllık':>9}  etiket")
    for r in sorted(rows, key=lambda r: (r["source"], -(r.get("pct_change") or -1e9))):
        print(f"  {r['source']:13} {r['label']:16} {_pct(r.get('pct_change')):>9} "
              f"{_pct(r.get('yoy_pct_change')):>9}  {TREND_TR.get(r['trend_label'], r['trend_label'])}")
    return run_dir


def cmd_interpret(args, run_dir: Path | None = None, analyzed: bool = False) -> int:
    run_dir = run_dir or resolve_run_dir(args.run, args.out_dir)
    manifest = read_json(run_dir / "manifest.json")
    if not analyzed:
        # Analiz her yorumdan önce güncel kodla yeniden yapılır (çevrimdışı, saniyeler sürer); böylece eski bir
        # sürümün ürettiği analysis.json ile yorum yapılmaz.
        cmd_analyze(args, run_dir)
    analysis = read_json(run_dir / "analysis.json")
    rows = analysis["rows"]
    if analysis.get("status") == "failed":
        # Kullanılabilir sonuç yokken model çağrılmaz; sonraki aşama için açık "skipped" kaydı bırakılır.
        write_json(run_dir / "interpretation.json", {"run_id": manifest["run_id"], "status": "skipped",
                                                     "reason": "analysis.json durumu 'failed'",
                                                     "analysis_status_reasons": analysis.get("status_reasons")})
        _print_status("Yorum", "skipped", ["Analiz kullanılabilir sonuç üretmedi; model çağrılmadı."]
                      + (analysis.get("status_reasons") or []))
        return EXIT["skipped"]
    used = {r["source"] for r in rows}
    sources = {k: {"display": display_name(k, v), "description": v["description"]}
               for k, v in manifest["sources"].items() if k in used}
    context = {"brand": manifest.get("brand", {}), "window": manifest["window"], "sources": sources,
               "flat_threshold_pct": (analysis.get("analysis_settings") or {}).get("flat_threshold_pct", 15)}
    s = llm_settings()
    # Ders hafızası (öğrenme): önceki reddedilen yanıtların hata türleri, bu çalıştırmanın verisiyle somutlanarak
    # isteme eklenir. Yorumdan sonra bu çalıştırmanın hataları da hafızaya yazılır.
    from .lessons import LessonStore, lessons_prompt
    learn = (load_config(args.config).get("learning") or {}) if Path(args.config).exists() else {}
    store = LessonStore(learn.get("path", "data/lessons/lessons.json")) if learn.get("enabled", True) else None
    used = store.select(learn.get("max_lessons", 4)) if store else []
    guidance = lessons_prompt(used, rows)
    if used:
        print(f"Ders hafızası: {len(used)} ders isteme eklendi ({', '.join(x['kind'] for x in used)}).")
    print(f"\nModele gönderiliyor: host={s['host']} model={s['model']} ...")
    handler = attach_run_log(run_dir)
    try:
        out = interpret(rows, context, s, guidance=guidance)
    except LLMError as exc:
        print(f"[HATA] {exc}", file=sys.stderr)
        return 2
    finally:
        detach_run_log(handler)
    meta = {"model": s["model"], "temperature": s["temperature"],
            "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "run_id": manifest["run_id"], "window": manifest["window"]}
    names = {k: v["display"] for k, v in sources.items()}
    # host adresi kaydedilmez (özel ağ/tünel adresi olabilir).
    from .provenance import run_environment
    # status: accepted | rejected — sonraki aşama yalnızca accepted yorumu kullanır (devir listesi madde 3).
    learned = (store.learn([i for a in out["attempts"] for i in a["review"]["issues"]], manifest["run_id"])
               if store else [])
    if learned:
        print(f"Ders hafızası güncellendi: {', '.join(learned)}")
    write_json(run_dir / "interpretation.json", {**meta, "status": out["status"], "environment": run_environment(),
                                                 "lessons_used": [x["kind"] for x in used], "lessons_learned": learned,
                                                 "elapsed_sec": out["elapsed_sec"],
                                                 "review": out["review"], "chosen_attempt": out["chosen_attempt"],
                                                 "response": out["data"], "attempts": out["attempts"],
                                                 "prompt": out["messages"][:2]})
    md = render_markdown(out, rows, names, meta)
    (run_dir / "interpretation.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"Kayıt: {run_dir}/interpretation.md")
    if out["status"] != "accepted":
        _print_status("Yorum", out["status"], ["Model yanıtı denetimden geçmedi; sonraki aşamada kullanılmamalı."])
        return EXIT[out["status"]]
    return EXIT.get(analysis.get("status"), 0)


def cmd_doctor(args) -> int:
    from .doctor import report, run
    print("Kurulum kontrolü\n")
    return report(run(args.config, args.out_dir, network=args.network, llm=not args.no_llm))


def cmd_clean(args) -> int:
    """Eski çalıştırmaları ve önbelleği temizler. Varsayılan olarak yalnızca planı gösterir; silmek için --yes."""
    import shutil
    out = Path(args.out_dir)
    if "sample" in out.resolve().parts:
        print("[HATA] data/sample altındaki örnek çalıştırmalar repoya aittir; bu komutla silinmez.", file=sys.stderr)
        return 1
    runs = sorted([p for p in out.glob("*") if (p / "manifest.json").exists()]) if out.exists() else []
    old = runs[:-args.keep] if args.keep > 0 else runs
    cfg = load_config(args.config)
    cc = cfg.get("cache") or {}
    cache = FetchCache(cc.get("dir", "data/cache"), cc.get("ttl_hours", 24))
    n_cache = len(list(cache.dir.glob("*.json"))) if cache.dir.exists() else 0
    print(f"Çalıştırmalar ({out}): {len(runs)} adet; en yeni {args.keep} tanesi kalır, {len(old)} tanesi silinecek.")
    for p in old:
        print(f"  - {p.name}")
    if args.cache:
        print(f"Önbellek ({cache.dir}): {n_cache} kayıt silinecek.")
    if not args.yes:
        print("\nHiçbir şey silinmedi. Silmek için aynı komutu --yes ile çalıştırın.")
        return 0
    for p in old:
        shutil.rmtree(p)
    removed = cache.clear() if args.cache else cache.prune()
    print(f"\n{len(old)} çalıştırma silindi; önbellekten {removed} kayıt silindi.")
    return 0


def cmd_mcp(args) -> int:
    """MCP sunucusunu stdio üzerinden başlatır. stdout MCP iletişimine ayrılmıştır; buraya hiçbir şey yazılmaz."""
    import os
    try:
        from .mcp_server import serve
    except ImportError:
        print("[HATA] MCP paketi kurulu değil: pip install -e '.[mcp]'", file=sys.stderr)
        return 1
    from .tools import ToolContext
    if args.root:
        os.chdir(args.root)      # istemci sunucuyu başka bir klasörden başlatabilir; göreli yollar köke göre
        load_env()
    serve(ToolContext(config=args.config, runs_dir=args.out_dir, sample_dir=args.sample_dir))
    return 0


def _eval_runs(args) -> list[Path]:
    if args.runs:
        return [resolve_run_dir(r, args.sample_dir) for r in _csv_list(args.runs)]
    # Varsayılan: güncel sürümle analiz edilmiş (handoff.json olan) örnekler.
    return sorted(p.parent for p in Path(args.sample_dir).glob("*/handoff.json"))


def cmd_eval(args) -> int:
    from .evaluation import evaluate_checks, render_checks_md
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.eval_dir) / f"{args.what}-{stamp}"
    runs = _eval_runs(args)
    if not runs:
        print("[HATA] Ölçülecek çalıştırma yok (--runs ya da --sample-dir).", file=sys.stderr)
        return 1
    if args.what == "checks":
        res = evaluate_checks(runs)
        md = render_checks_md(res)
    else:
        from .evaluation import evaluate_model, render_model_md
        res = evaluate_model(runs, repeats=args.repeats, lessons=args.lessons, settings=llm_settings(),
                             progress=lambda msg: print(msg, file=sys.stderr))
        md = render_model_md(res)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "report.json", res)
    (out / "report.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"Kayıt: {out}/report.md")
    return 0


def cmd_lessons(args) -> int:
    from .lessons import LessonStore
    learn = load_config(args.config).get("learning") or {}
    store = LessonStore(learn.get("path", "data/lessons/lessons.json"))
    if args.action == "learn":
        run_dir = resolve_run_dir(args.run, args.out_dir)
        path = run_dir / "interpretation.json"
        if not path.exists():
            print(f"[HATA] {run_dir} içinde interpretation.json yok.", file=sys.stderr)
            return 1
        got = store.learn_from_interpretation(read_json(path))
        print(f"{run_dir.name}: " + (f"öğrenilen/güncellenen dersler: {', '.join(got)}" if got else "yeni ders yok"))
        return 0
    if args.action == "clear":
        if not args.yes:
            print(f"{len(store.load()['lessons'])} ders silinecek ({store.path}). Onay için: --yes")
            return 0
        print(f"{store.clear()} ders silindi.")
        return 0
    lessons = store.select(99)
    if not lessons:
        print(f"Ders yok ({store.path}).")
    for x in lessons:
        print(f"- [{x['kind']}] {x['count']} kez, son: {x.get('last_seen', '-')}\n  kural: {x['rule']}\n"
              f"  örnek: {x.get('last_example', '-')}")
    return 0


def cmd_all(args) -> int:
    run_dir = cmd_fetch(args)
    if read_json(run_dir / "manifest.json").get("status") == "failed":
        print("Veri çekme başarısız; analiz ve yorum yapılmadı.", file=sys.stderr)
        return EXIT["failed"]
    print()
    cmd_analyze(args, run_dir)
    if args.skip_llm:
        return EXIT.get(read_json(run_dir / "analysis.json").get("status"), 0)
    return cmd_interpret(args, run_dir, analyzed=True)


# ---------------- argparse ----------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="trendpipe", description="Giyim trend veri hattı")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-v", "--verbose", action="store_true", help="ayrıntılı log (istekler, tekrar denemeler)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, fetch=False, run=False):
        sp.add_argument("--config", default="config/config.yaml", help="ayar dosyası (varsayılan: config/config.yaml)")
        sp.add_argument("--out-dir", default="data/runs", help="çalıştırmaların bulunduğu klasör")
        if fetch:
            sp.add_argument("--terms", help="sadece bu terim id'leri, virgülle: trenckot,hirka")
            sp.add_argument("--term", action="append", help="config dışı ek terim (tekrarlanabilir): --term 'Yelek'")
            sp.add_argument("--sources", help="kaynak seçimi, virgülle (config'teki adlar): google_trends,wikimedia")
            sp.add_argument("--end", help="dönem bitiş tarihi YYYY-MM-DD (varsayılan: bugün - end_offset_days)")
            sp.add_argument("--refresh", action="store_true",
                            help="önbelleği yok say, tüm veriyi kaynaktan yeniden çek")
        if run:
            sp.add_argument("--run", default="latest", help="çalıştırma klasörü ya da 'latest'")
            sp.add_argument("--use-run-config", action="store_true",
                            help="analiz ayarlarını güncel config yerine çalıştırma anında kaydedilenlerden al")

    sub.add_parser("check-llm", help="model bağlantısını test et")
    common(sub.add_parser("fetch", help="veriyi kaynaklardan çek ve kaydet"), fetch=True)
    common(sub.add_parser("analyze", help="kayıtlı veride değişimi hesapla"), run=True)
    common(sub.add_parser("interpret", help="analizi modele yorumlat"), run=True)
    sp = sub.add_parser("doctor", help="kurulumu kontrol et (Python, paketler, ayarlar, Ollama, klasörler)")
    common(sp)
    sp.add_argument("--network", action="store_true", help="kaynak sunucularına erişimi de dene (veri çekmez)")
    sp.add_argument("--no-llm", action="store_true", help="Ollama kontrolünü atla")
    sp = sub.add_parser("clean", help="eski çalıştırmaları ve önbelleği temizle (önce planı gösterir)")
    common(sp)
    sp.add_argument("--keep", type=int, default=10, help="saklanacak en yeni çalıştırma sayısı (varsayılan 10)")
    sp.add_argument("--cache", action="store_true", help="önbelleği tamamen temizle (yoksa yalnız süresi dolanlar)")
    sp.add_argument("--yes", action="store_true", help="planı onayla ve sil")
    sp = sub.add_parser("mcp", help="ajan araçlarını MCP sunucusu olarak sun (stdio)")
    common(sp)
    sp.add_argument("--root", help="proje kökü (trend_analysis klasörü); göreli yollar buna göre çözülür")
    sp.add_argument("--sample-dir", default="data/sample", help="örnek çalıştırmalar (canlı kayıt yoksa kullanılır)")
    sp = sub.add_parser("lessons", help="ders hafızası: listele, kayıtlı yorumdan öğren, temizle")
    sp.add_argument("action", choices=["list", "learn", "clear"])
    common(sp, run=True)
    sp.add_argument("--yes", action="store_true", help="clear için onay")
    sp = sub.add_parser("eval", help="ölçüm: denetimin başarısı (checks) ya da modelin güvenilirliği (model)")
    sp.add_argument("what", choices=["checks", "model"])
    sp.add_argument("--runs", help="ölçülecek çalıştırmalar, virgülle (varsayılan: handoff.json olan örnekler)")
    sp.add_argument("--sample-dir", default="data/sample", help="örnek çalıştırmaların klasörü")
    sp.add_argument("--eval-dir", default="data/eval", help="ölçüm raporlarının yazılacağı klasör")
    sp.add_argument("--repeats", type=int, default=5, help="model ölçümünde çalıştırma başına tekrar (varsayılan 5)")
    sp.add_argument("--lessons", choices=["off", "on", "both"], default="off",
                    help="model ölçümünde ders hafızası: kapalı, açık ya da ikisi (karşılaştırma)")
    sp = sub.add_parser("all", help="fetch + analyze + interpret")
    common(sp, fetch=True)
    sp.add_argument("--skip-llm", action="store_true", help="model adımını atla")
    return p


def _utf8_console() -> None:
    """Windows konsolunda (cp1254) '→', '✅' gibi karakterler hata vermesin."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    load_env()
    args = build_parser().parse_args(argv)
    setup_console(args.verbose)
    try:
        if args.cmd == "check-llm":
            return cmd_check_llm(args)
        if args.cmd == "fetch":
            run_dir = cmd_fetch(args)
            return EXIT.get(read_json(run_dir / "manifest.json").get("status"), 0)
        if args.cmd == "analyze":
            cmd_analyze(args)
            return 0
        if args.cmd == "interpret":
            return cmd_interpret(args)
        if args.cmd == "all":
            return cmd_all(args)
        if args.cmd == "clean":
            return cmd_clean(args)
        if args.cmd == "doctor":
            return cmd_doctor(args)
        if args.cmd == "mcp":
            return cmd_mcp(args)
        if args.cmd == "eval":
            return cmd_eval(args)
        if args.cmd == "lessons":
            return cmd_lessons(args)
    except (ConfigError, FileNotFoundError, ValueError) as exc:
        print(f"[HATA] {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:  # çıktı `| head` gibi bir komuta verildiyse sessizce bitir
        return 0
    return 1


__all__ = ["main"]
