"""Öğrenme mekanizması: ders hafızası.

Denetim bir model yanıtını reddettiğinde (ya da düzeltme turu gerektiğinde) hatanın TÜRÜ kalıcı bir "ders" olarak
kaydedilir. Sonraki yorumlarda en sık/en yeni dersler isteme eklenir; ders genel kuralı ve o anki veriye göre somut
uyarıyı birlikte verir (ör. "Bu çalıştırmada 'geçen yıldan yüksek' yazılamaz: Kazak — yıllık %+6,4, benzer düzey").

Neden: 06.12 canlı çalıştırmasında model aynı hatayı (Kazak için "geçen yıldan yüksek") düzeltme turunda da
tekrarladı; tek seferlik düzeltme mesajı yetmedi. Ders hafızası hatayı bir sonraki çalıştırmaya taşır. Etkisi
`trendpipe eval model --lessons both` ile ölçülür (ilk denemede kabul oranı, ders açık/kapalı).

Kurallar:
- Ders yalnızca denetimin bulduğu hatadan doğar (Python kararı); model kendi dersini yazmaz.
- Ders genel kuraldır; sayılar her çalıştırmada GÜNCEL veriden yeniden üretilir (eski sayı isteme girmez).
- Hafıza yerel bir JSON dosyasıdır (data/lessons/lessons.json, Git dışı); silinebilir, elle okunabilir.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .analysis import DOWN_TRENDS
from .prompts import TREND_TR, _pct, candidates

# Denetim mesajından hata türü (checks.py'deki mesajlarla eşleşir; sıra önemlidir).
KINDS: list[tuple[str, re.Pattern]] = [
    ("schema", re.compile(r"alanı eksik ya da türü yanlış|şemaya uymayan|geçerli JSON değil|yalnızca metin")),
    ("yoy_claim", re.compile(r"'geçen yıldan (?:yüksek|düşük)' iddiası")),
    ("direction", re.compile(r"(?:artış|düşüş) iddiası var")),
    ("swap", re.compile(r"yer değiştirmiş")),
    ("sign", re.compile(r"yönü yanlış")),
    ("foreign", re.compile(r"başka bir kayda ait")),
    ("invented", re.compile(r"uyuşmuyor|Hesaplanan sonuçlarda olmayan yüzde")),
    ("seasonal", re.compile(r"mevsimsellik")),
    ("non_candidate", re.compile(r"aday listesinde yok|öne çıkanlar arasında değil|Aday listesi boş")),
    ("duplicate", re.compile(r"birden fazla kez")),
    ("promote_down", re.compile(r"'öne çıkar'")),
    ("business", re.compile(r"iş metrik")),
    ("date", re.compile(r"olmayan tarih")),
    ("source_compare", re.compile(r"Kaynaklar birbiriyle karşılaştırılmış")),
    ("low_volume", re.compile(r"düşük hacimli")),
    ("english", re.compile(r"İngilizce kelime")),
]

RULES = {
    "schema": "Yanıt yalnızca istenen JSON şemasında olmalı; hiçbir alan boş (null) bırakılmaz, listeler liste olur.",
    "yoy_claim": "'Geçen yıldan yüksek/düşük' yalnızca etiketi bunu söyleyen terim için yazılır. Etiketi 'geçen "
                 "yılla benzer düzey' olan terim için 'geçen yıldan yüksek' YAZILMAZ; özet cümlesinde de.",
    "direction": "Her terimin yönü yalnızca kendi aday satırındaki yöndür; artan terime 'azaldı', azalana 'arttı' "
                 "yazılmaz. Başka kaynaktaki yön Türkiye kararını değiştirmez.",
    "swap": "Dönemsel ve yıllık yüzdeler karıştırılmaz: 'yakın dönem' yanına dönemsel, 'yıllık' yanına yıllık değer.",
    "sign": "Yüzdenin işareti hesaplanan değerle aynı olmalı (azalışta eksi).",
    "foreign": "Bir terimin dayanağına başka terimin yüzdesi yazılmaz.",
    "invented": "Yalnızca aday satırındaki yüzdeler yazılır; yuvarlama dışında yeni sayı üretilmez.",
    "seasonal": "Tek yıllık karşılaştırma mevsimsellik kanıtı değildir: 'mevsimsel artış', 'her yıl görülen', "
                "'sezon üstü' gibi ifadeler kullanılmaz.",
    "non_candidate": "Öne çıkanlar ve ürün önerileri yalnızca ADAY LİSTESİ'ndeki terim-kaynak çiftlerinden seçilir.",
    "duplicate": "Her terim öne çıkanlarda ve ürün önerilerinde yalnızca bir kez yazılır.",
    "promote_down": "Düşüşteki ya da geçen yıldan düşük terim için 'öne çıkar' önerilmez.",
    "business": "Veride satış, stok, ciro, sipariş yoktur; bunlardan söz edilmez.",
    "date": "Yalnızca analiz dönemlerinin tarihleri yazılır.",
    "source_compare": "Farklı kaynakların değerleri birbiriyle karşılaştırılmaz (ölçekleri farklıdır).",
    "low_volume": "Düşük hacimli serideki değişim çekincesiz (ör. 'güvenilir değil') yazılmaz.",
    "english": "Yanıt tamamen Türkçe olmalı.",
}


def _num(v):
    return _pct(v) if v is not None else "-"


def _facts_yoy(rows):
    bad = [r for r in candidates(rows) if r.get("yoy_direction") != "up" and r.get("yoy_pct_change") is not None]
    if not bad:
        return ""
    return "Bu çalıştırmada 'geçen yıldan yüksek' YAZILAMAZ: " + "; ".join(
        f"{r['label']} (yıllık {_num(r['yoy_pct_change'])}, {TREND_TR.get(r['trend_label'], '')})" for r in bad) + "."


def _facts_direction(rows):
    c = candidates(rows)
    word = {"up": "artış", "down": "düşüş"}
    return ("Bu çalıştırmada yönler (yalnız ana kaynak): " + "; ".join(
        f"{r['label']} {word.get(r.get('direction'), 'yatay')}" for r in c) + ".") if c else ""


def _facts_numbers(rows):
    c = candidates(rows)
    return ("Bu çalıştırmanın değerleri: " + "; ".join(
        f"{r['label']} dönemsel {_num(r.get('pct_change'))}, yıllık {_num(r.get('yoy_pct_change'))}" for r in c)
        + ".") if c else ""


def _facts_candidates(rows):
    c = candidates(rows)
    return ("Bu çalıştırmada adaylar yalnızca: " + ", ".join(r["label"] for r in c) + ".") if c else ""


def _facts_down(rows):
    d = [r["label"] for r in candidates(rows) if r.get("trend_label") in DOWN_TRENDS]
    return ("Bu çalıştırmada öne çıkarılmayacak terimler: " + ", ".join(d) + ".") if d else ""


FACTS: dict[str, Callable[[list[dict]], str]] = {
    "yoy_claim": _facts_yoy, "direction": _facts_direction, "swap": _facts_numbers, "sign": _facts_numbers,
    "foreign": _facts_numbers, "invented": _facts_numbers, "non_candidate": _facts_candidates,
    "promote_down": _facts_down,
}


def classify(issue: str) -> str:
    for kind, rx in KINDS:
        if rx.search(issue):
            return kind
    return "other"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class LessonStore:
    path: Path

    def __init__(self, path: str | Path = "data/lessons/lessons.json"):
        # TRENDPIPE_LESSONS ortam değişkeni yolu geçersiz kılar (testler ve deneyler hafızayı ayırmak için).
        self.path = Path(os.environ.get("TRENDPIPE_LESSONS") or path)

    def load(self) -> dict:
        if not self.path.exists():
            return {"version": 1, "lessons": {}}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except ValueError:  # bozuk dosya öğrenmeyi durdurmasın; üzerine yazılır
            return {"version": 1, "lessons": {}}

    def save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def learn(self, issues: list[str], run_id: str, source: str = "interpret") -> list[str]:
        """Denetim sorunlarından dersleri günceller; eklenen/güncellenen türleri döndürür."""
        data = self.load()
        touched = []
        for issue in issues:
            kind = classify(issue)
            if kind == "other":
                continue
            les = data["lessons"].setdefault(kind, {"kind": kind, "rule": RULES[kind], "count": 0,
                                                    "first_seen": _now(), "runs": []})
            les["count"] += 1
            les["last_seen"] = _now()
            les["last_example"] = issue[:240]
            les["source"] = source
            if run_id not in les["runs"]:
                les["runs"] = (les["runs"] + [run_id])[-10:]
            if kind not in touched:
                touched.append(kind)
        if touched:
            self.save(data)
        return touched

    def learn_from_interpretation(self, interp: dict) -> list[str]:
        """Kayıtlı bir yorumun tüm denemelerindeki sorunlardan öğrenir (ilk denemede düzeltilen hatalar da ders)."""
        issues = [i for a in interp.get("attempts") or [] for i in (a.get("review") or {}).get("issues", [])]
        return self.learn(issues, interp.get("run_id", "?"), source="recorded")

    def select(self, max_lessons: int = 4) -> list[dict]:
        les = sorted(self.load()["lessons"].values(), key=lambda x: x.get("last_seen", ""), reverse=True)
        return sorted(les, key=lambda x: -x["count"])[:max_lessons]      # önce en sık, eşitlikte en yeni

    def clear(self) -> int:
        n = len(self.load()["lessons"])
        if self.path.exists():
            self.path.unlink()
        return n


def lessons_prompt(lessons: list[dict], rows: list[dict]) -> str:
    """Seçilen derslerin istem metni: genel kural + bu çalıştırmanın verisinden somut uyarı."""
    if not lessons:
        return ""
    lines = ["GEÇMİŞ ÇALIŞTIRMALARDAN DERSLER (bu hatalar daha önce yapıldı ve denetimde reddedildi; TEKRARLAMA):"]
    for les in lessons:
        fact = FACTS.get(les["kind"], lambda _r: "")(rows)
        lines.append(f"- {les['rule']}" + (f" {fact}" if fact else ""))
    return "\n".join(lines)
