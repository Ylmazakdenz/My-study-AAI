"""Model yanıtının hesaplanan sonuçlarla tutarlılık denetimi (açıklanabilirlik / güvenlik).

Sonraki aşamada Değerlendirme Ajanı'nın aracı olacak. İki katman:
1. validate_structured: JSON yanıtın şemaya ve Python'un aday listesine uyması (kesin kurallar).
2. check_output: serbest metin alanlarında uydurma yüzde, yanlış yön iddiası, veride olmayan iş metrikleri,
   kaynaklar arası karşılaştırma ve İngilizce kelime denetimi (sezgisel kurallar).
"""

from __future__ import annotations

import re

from .prompts import DOWN_LABELS, TREND_TR, candidates

# Yüzde biçimleri: "72,1%", "%72,1", "%-40,4" ve işaretin '%'den önce yazıldığı "+%85,9" / "-%40,4" (model bu biçimi
# de kullanıyor; 06.12 ölçümünde işaret ters çevrilmiş "+%" değerleri denetimden kaçıyordu).
_PCT = re.compile(r"([-+−]?\d+(?:[.,]\d+)?)\s*%|([-+−]?)%\s*([-+−]?\d+(?:[.,]\d+)?)")


def pct_raw(m: re.Match) -> str:
    """_PCT eşleşmesinden işaretli sayı metni ("+%85,9" -> "+85,9")."""
    if m.group(1):
        return m.group(1)
    num = m.group(3)
    return (m.group(2) + num) if m.group(2) and num[0] not in "+-−" else num


def check_numbers(text: str, rows: list[dict], tol: float = 1.0) -> dict:
    """Modelin yazdığı yüzdelerin hesapladığımız değerlerle örtüşüp örtüşmediğini kontrol eder.

    Küçük modeller sayı uydurabilir; eşleşmeyen yüzdeler raporlanır (açıklanabilirlik / güvenlik kontrolü).
    """
    allowed = []
    for r in rows:
        for key in ("pct_change", "yoy_pct_change", "baseline_coverage", "recent_coverage"):
            v = r.get(key)
            if v is None:
                continue
            allowed.append(abs(v * 100) if key.endswith("coverage") else abs(v))
    found, unmatched = [], []
    for m in _PCT.finditer(text):
        raw = pct_raw(m).replace(",", ".").replace("−", "-")
        try:
            val = abs(float(raw))
        except ValueError:
            continue
        found.append(val)
        if not any(abs(val - a) <= tol for a in allowed):
            unmatched.append(val)
    return {"percentages_found": found, "unmatched_percentages": unmatched,
            "ok": not unmatched,
            "note": ("Modelin yazdığı tüm yüzdeler hesaplanan değerlerle uyumlu." if not unmatched else
                     "Modelin yazdığı bazı yüzdeler hesaplanan sonuçlarda yok; yorum dikkatle okunmalı.")}


_UP = re.compile(r"yüksel|artış|arttı|artıyor|artan|kazan", re.I)
_DOWN = re.compile(r"düşüş|düştü|düşüyor|azal|kayb|geril", re.I)
_CAVEAT = re.compile(r"düşük hacim|güvenilir değil|güvenilmez|gürültü|zayıf|ihtiyat", re.I)
_MISSING = re.compile(r"alınamadı|veri yok|bulunamadı|unavailable|eksik gün|hesaplanmadı|hesaplanamadı|"
                      r"veri döndürmedi|veri içermiyor", re.I)
_BUSINESS = re.compile(r"satış\w*|stok\w*|ciro\w*|sipariş\w*|kâr\b|gelir\w*", re.I)
_ENGLISH = re.compile(r"\b(therefore|unavailable|however|because|increase[sd]?|decrease[sd]?|popularity|"
                      r"available|insufficient|the|and|with|data)\b", re.I)


def _lower_tr(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def source_aliases(src: str) -> list[str]:
    """Modelin bir kaynağı yazabileceği biçimler (anahtar, proje adı, Türkçe ad)."""
    al = {src, src.replace("wikimedia", "wikipedia")}
    if src.startswith("wikimedia"):
        if src.endswith("_en"):
            al |= {"en.wikipedia", "wikipedia.en", "wikipedia_en", "ingilizce vikipedi", "ingilizce wikipedia"}
        else:
            al |= {"tr.wikipedia", "wikipedia.tr", "türkçe vikipedi", "türkçe wikipedia"}
    if src == "gdelt":
        al |= {"gdelt haberleri"}
    if src == "google_trends":
        al |= {"google trends", "google aramaları"}
    return sorted(al, key=len, reverse=True)


def mentioned_sources(line_low: str, sources: list[str]) -> list[str]:
    """Satırda geçen kaynaklar; uzun adlar önce eşlenir ('wikimedia_en' içindeki 'wikimedia' ayrıca sayılmaz)."""
    pairs = sorted(((a, s) for s in sources for a in source_aliases(s)), key=lambda x: len(x[0]), reverse=True)
    found: list[str] = []
    work = line_low
    for alias, src in pairs:
        if alias in work:
            work = work.replace(alias, " " * len(alias))
            if src not in found:
                found.append(src)
    return found


# 4. bölüm başlığı: "## 4.", "**4. ...**", "4) ..." gibi biçimlerin hepsi (model biçimi her zaman korumuyor).
_SECTION4 = re.compile(r"^\s*(?:#+\s*|\*\*\s*)?4\s*[.)]", re.M)


def split_sections(text: str) -> tuple[str, str]:
    """(1-3. bölümler, 4. bölüm)."""
    m = _SECTION4.search(text)
    return (text[:m.start()], text[m.start():]) if m else (text, "")


_YOY_PHRASE = re.compile(r"geçen yıl|önceki yıl|geçen sezon|yıllık", re.I)
_YOY_UP = re.compile(r"yüksek|fazla|üzerinde|üstünde|arttı|artış|yüksel|güçlü", re.I)
_YOY_DOWN = re.compile(r"düşük|daha az|altında|azal|düştü|düşüş|geril|zayıf", re.I)
_PROMOTE = re.compile(r"öne çıkar", re.I)
_NOT_PROMOTE = re.compile(r"çıkarılmamalı|çıkarmamak|çıkarmak için erken|yerine|değil|önermiyoruz|izlenmeli", re.I)
_CLAUSE = re.compile(r"[;.]\s|;|,\s|\b(?:ama|ancak|fakat|iken|oysa|buna karşın)\b", re.I)
# "daha fazla yıl/veri gerekir" gibi ifadeler karşılaştırma değildir (20.11.2026 yanlış alarmı).
_COMPARE = re.compile(r"daha (yüksek|düşük|fazla|az|çok)(?!\s+(?:yıl|veri|gün|dönem|zaman|kaynak))", re.I)
_COMPUTED = {"computed", "baseline_zero"}


def check_claims(text: str, rows: list[dict]) -> list[str]:
    """Modelin iddialarını hesaplanan sonuçlarla karşılaştırır (basit, satır bazlı denetim).

    - 1-3. bölüm: bir terim için artış/düşüş iddiası, o terimin hiçbir kaynağında o yön yoksa;
      yön yalnızca düşük hacimli seriden geliyor ve çekince yoksa.
    - 1-3. bölüm: verisi olmayan bir kaynak-terim kanıt olarak gösterilmişse.
    - Tüm metin: verisi hesaplanmış bir kaynak-terim için 'veri yok / eksik gün' denmişse.
    - Tüm metin: iki kaynağın değerleri 'daha yüksek/düşük' diye karşılaştırılmışsa ("daha fazla yıl gerekir" gibi
      ifadeler karşılaştırma sayılmaz).
    - 1-3. bölüm: satış/stok/ciro gibi veride olmayan metrikler. Tüm metin: İngilizce kelimeler.
    """
    issues: list[str] = []
    labels = sorted({r["label"] for r in rows}, key=len, reverse=True)
    sources = sorted({r["source"] for r in rows})
    row = {(r["label"], r["source"]): r for r in rows}
    body = split_sections(text)[0]
    body_lines = set(body.splitlines())

    for line in text.splitlines():
        low = _lower_tr(line)
        in_body = line in body_lines
        srcs = mentioned_sources(low, sources)
        missing_claim = bool(_MISSING.search(line))
        if len(srcs) >= 2 and _COMPARE.search(line):
            issues.append(f"Kaynaklar birbiriyle karşılaştırılmış ({', '.join(srcs)}): \"{line.strip()[:90]}\"")
        for label in labels:
            if _lower_tr(label) not in low:
                continue
            mine = [r for r in rows if r["label"] == label and (r.get("direction") or r.get("yoy_direction"))]
            if in_body:
                # Yön iddiası cümle parçası düzeyinde denetlenir: "palto arttı; trençkot azaldı" gibi bir cümlede
                # her terim yalnızca kendi parçasındaki fiille eşlenir.
                for clause in _CLAUSE.split(line):
                    if _lower_tr(label) not in _lower_tr(clause):
                        continue
                    # Yıllık ifade ("geçen yılın aynı döneminden yüksek") dönemsel ifadeden ayrı denetlenir.
                    m = _YOY_PHRASE.search(clause)
                    pop_text, yoy_text = (clause[:m.start()], clause[m.start():]) if m else (clause, "")
                    if yoy_text:
                        yoy_dirs = {r.get("yoy_direction") for r in mine if r.get("yoy_direction")}
                        for regex, d, word in ((_YOY_UP, "up", "geçen yıldan yüksek"),
                                               (_YOY_DOWN, "down", "geçen yıldan düşük")):
                            if regex.search(yoy_text) and yoy_dirs and d not in yoy_dirs:
                                issues.append(f"'{label}' için '{word}' iddiası var ama hesaplanan yıllık yön farklı "
                                              f"({', '.join(sorted(yoy_dirs))}).")
                    for regex, d, word in ((_UP, "up", "artış"), (_DOWN, "down", "düşüş")):
                        if not regex.search(pop_text):
                            continue
                        matching = [r for r in mine if r.get("direction") == d or r.get("yoy_direction") == d]
                        if not matching:
                            found = ", ".join(f"{r['source']}: dönemsel {r.get('direction') or '-'}, yıllık "
                                              f"{r.get('yoy_direction') or '-'}" for r in mine) or "hesaplanmadı"
                            issues.append(f"'{label}' için {word} iddiası var ama hesaplanan yön farklı ({found}).")
                        elif all(r.get("low_volume") for r in matching) and not _CAVEAT.search(line):
                            issues.append(f"'{label}' için {word} yalnızca düşük hacimli seride var; çekince yok.")
            for src in srcs:
                r = row.get((label, src))
                if r is None:
                    continue
                computed = r.get("result") in _COMPUTED
                if missing_claim and computed:
                    issues.append(f"'{label}' için {src} verisi hesaplandığı halde 'veri yok/eksik' denmiş.")
                elif in_body and not missing_claim and not computed:
                    issues.append(f"'{label}' için {src} verisi yokken kanıt olarak gösterilmiş.")

    biz = sorted({m.group(0).lower() for m in _BUSINESS.finditer(body)})
    if biz:
        issues.append(f"1-3. bölümlerde veride olmayan iş metriklerinden söz ediliyor: {', '.join(biz)}")

    eng = sorted({m.group(0).lower() for m in _ENGLISH.finditer(text)})
    if eng:
        issues.append(f"Yanıtta İngilizce kelimeler var: {', '.join(eng)}")
    return list(dict.fromkeys(issues))


_POP_WORDS = re.compile(r"dönemsel|önceki döneme|önceki dönem|son (?:dört|4) hafta|son 28 gün|yakın dönem", re.I)
_DOWN_WORDS = re.compile(r"azal|düş|geril|kayb|eksi", re.I)
_UP_WORDS = re.compile(r"art|yüksel|çık|kazan", re.I)
_PCT_FIELDS = (("pop", "pct_change", "dönemsel"), ("yoy", "yoy_pct_change", "yıllık"))


# '%' işareti olmadan ölçüm adından hemen sonra yazılan değer: "yakın dönem: -40,4", "yıllık: 33,1". Model dayanak
# alanında bu biçimi de kullanıyor (06.12.2026 örneği); tarihler ve yıllar (2026-11-07) eşleşmez.
_BARE = re.compile(r"(yakın dönem|dönemsel|yıllık)\s*:?\s*([-+−]?\d{1,3}(?:[.,]\d+)?)(?![\d%]|\s*%|[.,]\d|[-/]\d)",
                   re.I)


def _signed(raw: str, end: int, clause: str) -> tuple[float, bool]:
    """Yüzdenin değeri ve işaretin açık olup olmadığı. İşaret yazılmamışsa yakındaki yön kelimesinden çıkarılır."""
    raw = raw.replace(",", ".").replace("−", "-")
    v = float(raw)
    if raw[0] in "+-":
        return v, True
    after = clause[end:end + 25]
    if _DOWN_WORDS.search(after):
        return -abs(v), True
    if _UP_WORDS.search(after):
        return abs(v), True
    return abs(v), False


def _metric_near(clause: str, pos: int) -> str | None:
    """Yüzdeye en yakın ölçüm kelimesi: 'yıllık / geçen yıl' -> yoy, 'dönemsel / önceki döneme' -> pop."""
    best, dist = None, 10**6
    for kind, rx in (("yoy", _YOY_PHRASE), ("pop", _POP_WORDS)):
        for m in rx.finditer(clause):
            d = abs(m.start() - pos)
            if d < dist:
                best, dist = kind, d
    return best


def item_number_issues(text: str, row: dict, rows: list[dict], names: dict, tol: float = 0.6) -> list[str]:
    """Devir listesi madde 2: öğedeki her yüzde, o öğenin kaydıyla (terim + kaynak), doğru ölçümle (dönemsel /
    yıllık) ve doğru yönle eşleşmeli. Bir sayının tüm sonuçlar arasında bir yerde bulunması yeterli değildir."""
    term = row["label"]
    own = {k: row.get(f) for k, f, _ in _PCT_FIELDS}
    coverage = [abs(row[k] * 100) for k in ("baseline_coverage", "recent_coverage") if row.get(k) is not None]
    issues: list[str] = []
    for clause in _CLAUSE.split(text or ""):
        if not clause:
            continue
        found = [(pct_raw(m), m.start(), m.end(), None) for m in _PCT.finditer(clause)]
        found += [(m.group(2), m.start(2), m.end(2), "pop" if m.group(1).lower() != "yıllık" else "yoy")
                  for m in _BARE.finditer(clause)]
        for raw, start, end, forced in found:
            try:
                val, signed = _signed(raw, end, clause)
            except ValueError:
                continue
            if not forced and not signed and any(abs(abs(val) - c) <= tol for c in coverage):
                continue  # veri kapsamı yüzdesi
            kind = forced or _metric_near(clause, start)
            cands = [kind] if kind else ["pop", "yoy"]

            def match(k, v=val, s=signed):
                ref = own.get(k)
                return ref is not None and abs((v if s else abs(v)) - (ref if s else abs(ref))) <= tol

            if any(match(k) for k in cands):
                continue
            shown = f"%{abs(val):g}"
            other_k = "yoy" if kind == "pop" else "pop" if kind == "yoy" else None
            if other_k and match(other_k):
                issues.append(f"'{term}' için dönemsel ve yıllık yüzdeler yer değiştirmiş: {shown} "
                              f"{dict((k, t) for k, _, t in _PCT_FIELDS)[kind]} değil "
                              f"{dict((k, t) for k, _, t in _PCT_FIELDS)[other_k]} değer.")
                continue
            if any(own.get(k) is not None and abs(abs(val) - abs(own[k])) <= tol for k in cands):
                ref = next(own[k] for k in cands if own.get(k) is not None and abs(abs(val) - abs(own[k])) <= tol)
                issues.append(f"'{term}' için {shown} değişiminin yönü yanlış: hesaplanan değer %{ref:+g}.")
                continue
            foreign = next((r for r in rows if r is not row and any(
                r.get(f) is not None and abs(abs(val) - abs(r[f])) <= tol for _, f, _ in _PCT_FIELDS)), None)
            if foreign:
                issues.append(f"'{term}' için yazılan {shown} başka bir kayda ait "
                              f"({foreign['label']} / {names.get(foreign['source'], foreign['source'])}).")
            else:
                issues.append(f"'{term}' için yazılan {shown} bu kaydın hesaplanan değerleriyle uyuşmuyor.")
    return issues


# "belirgin artış yok", "artış görülmedi", "düşüş beklenmiyor" gibi olumsuzlanmış yön ifadeleri iddia sayılmaz.
_DIR_NEGATED = re.compile(r"(?:artış|düşüş|değişim|yükseliş|azalış)\w*\s+(?:yok|görülmedi|olmadı|beklenmiyor|"
                          r"gözlenmedi)|(?:belirgin|anlamlı)\s+(?:bir\s+)?(?:artış|düşüş|değişim)\w*\s+yok", re.I)


def item_direction_issues(text: str, row: dict) -> list[str]:
    """Öne çıkan öğesinin metnindeki yön iddiaları YALNIZCA o öğenin kaydıyla (aday satırı) karşılaştırılır.

    06.12 ölçümünde iki açık bulundu: (1) terim adı geçmeyen cümle parçası ("…; ilgi geçen yılın aynı döneminden
    yüksek") hiç denetlenmiyordu; (2) yön, terimin herhangi bir kaynağında varsa kabul ediliyordu (Palto Türkiye'de
    artarken Türkçe Vikipedi'deki düşüş "azaldı" iddiasını geçiriyordu). Öğe tek bir kayda aittir; ölçüt o kayıttır.
    """
    term = row["label"]
    pop_dir, yoy_dir = row.get("direction"), row.get("yoy_direction")
    issues: list[str] = []
    for clause in _CLAUSE.split(text or ""):
        if not clause or _DIR_NEGATED.search(clause):
            continue
        m = _YOY_PHRASE.search(clause)
        pop_text, yoy_text = (clause[:m.start()], clause[m.start():]) if m else (clause, "")
        if yoy_text and yoy_dir:
            for regex, d, word in ((_YOY_UP, "up", "geçen yıldan yüksek"), (_YOY_DOWN, "down", "geçen yıldan düşük")):
                if regex.search(yoy_text) and d != yoy_dir:
                    issues.append(f"'{term}' için '{word}' iddiası var ama bu kaydın yıllık yönü '{yoy_dir}'.")
        if pop_dir and _YOY_PHRASE.search(pop_text) is None:
            for regex, d, word in ((_UP, "up", "artış"), (_DOWN, "down", "düşüş")):
                if regex.search(pop_text) and d != pop_dir:
                    issues.append(f"'{term}' için {word} iddiası var ama bu kaydın dönemsel yönü '{pop_dir}'.")
    return list(dict.fromkeys(issues))


def check_output(text: str, rows: list[dict]) -> dict:
    nums = check_numbers(text, rows)
    claims = check_claims(text, rows)
    ok = nums["ok"] and not claims
    return {**nums, "claim_issues": claims, "ok": ok,
            "note": "Yanıt hesaplanan sonuçlarla tutarlı." if ok else
                    "Yanıtta hesaplanan sonuçlarla uyuşmayan ifadeler var; aşağıdaki uyarılara bakın."}




def _norm(s: str) -> str:
    return re.sub(r"[^\wçğıöşü/ ]", "", _lower_tr(s)).strip()


# Mevsimsellik iddiaları. 20.11.2026'da model 'geçen yıldan yüksek' terime 'sezon üstü' dedi ve her öneriye
# 'mevsimsel artışlar her yıl görülür' ekledi (K17). Devir listesi madde 7'den beri bu ifadeler hiçbir etikette kabul
# edilmez: tek bir önceki yılla karşılaştırma, bir artışın her yıl olduğunu göstermez. (İkinci öğe: izin verilen
# etiketler; boş = hiçbiri.)
_LABEL_PHRASES = [
    (re.compile(r"sezon\s+(?:üstü|üzeri|altı)"), set(), "sezon üstü/altı"),
    (re.compile(r"mevsimsel\s+(?:bir\s+)?artı[şs]"), set(), "mevsimsel artış"),
    (re.compile(r"mevsimsel\s+(?:bir\s+)?düşü[şs]"), set(), "mevsimsel düşüş"),
    (re.compile(r"her\s+yıl\s+(?:görülen|tekrar|olan|yaşanan|görülür)"), set(), "her yıl görülen"),
    (re.compile(r"mevsimin\s+olağan"), set(), "mevsimin olağan"),
]
_NEGATED = re.compile(r"^\W*(?:\w+\W+){0,2}değil")


def label_phrase_issues(text: str, term: str, allowed: set[str], rows: list[dict], sources: list[str]) -> list[str]:
    """Metindeki etiket ifadeleri ('sezon üstü', 'mevsimsel artış'...) terimin etiketine uyuyor mu?

    allowed: terimin seçilen etiket(ler)i. Bir cümle parçasında başka bir kaynak adı geçiyorsa, o kaynaktaki etiketi de
    o parçada kullanılabilir ("İngilizce Vikipedi'de ise mevsimsel artış var" gibi).
    """
    bad: list[str] = []
    for clause in _CLAUSE.split(text or ""):
        if not clause:
            continue
        low = _lower_tr(clause)
        ok = set(allowed) | {r.get("trend_label") for r in rows if _norm(r["label"]) == _norm(term)
                             and r["source"] in mentioned_sources(low, sources)}
        for rx, labels, phrase in _LABEL_PHRASES:
            for m in rx.finditer(low):
                if _NEGATED.search(low[m.end():]):
                    continue  # "mevsimsel bir artış değil" gibi olumsuzlama
                if not labels & ok and phrase not in bad:
                    bad.append(phrase)
    if not bad:
        return []
    lab = ", ".join(TREND_TR.get(x, x) for x in sorted(allowed)) or "aday değil"
    return [f"'{term}' için {', '.join(repr(b) for b in bad)} ifadesi kullanılmış; tek yıllık karşılaştırma "
            f"mevsimsellik kanıtı değildir, yalnızca ölçüleni yaz (etiket: {lab})."]


def validate_structured(data, rows: list[dict], names: dict) -> list[str]:
    """JSON yanıtın şemaya ve aday listesine uygunluğu. Boş liste = sorun yok."""
    if not isinstance(data, dict):
        return ["Yanıt bir JSON nesnesi değil."]
    issues: list[str] = []
    for key, typ in _SCHEMA_KEYS:
        if not isinstance(data.get(key), typ):
            issues.append(f"'{key}' alanı eksik ya da türü yanlış.")
    if issues:
        return issues
    cands = candidates(rows, list(names))
    allowed = {(_norm(r["label"]), r["source"]) for r in cands}
    cand_label = {_norm(r["label"]): r["trend_label"] for r in cands}
    cand_row = {_norm(r["label"]): r for r in cands}
    sources = sorted({r["source"] for r in rows})
    alias = {}
    for key, disp in names.items():
        for a in (key, disp):
            alias[_norm(a)] = key
    chosen: dict[str, str] = {}   # terim -> seçilen etiket
    for item in data["one_cikanlar"]:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("terim", "kaynak",
                                                                                          "neden_onemli", "dayanak")):
            issues.append("'one_cikanlar' içinde şemaya uymayan öğe var.")
            continue
        term, src = _norm(item["terim"]), alias.get(_norm(item["kaynak"]))
        if (term, src) not in allowed:
            other = [r for r in cands if _norm(r["label"]) == term]
            hint = (f" Bu terimin adayı: {other[0]['label']} / {names.get(other[0]['source'], other[0]['source'])}."
                    if other else "")
            issues.append(f"'{item['terim']} / {item['kaynak']}' aday listesinde yok; yalnızca aday listesindeki "
                          f"terim-kaynak çiftleri seçilebilir.{hint}")
        elif term in chosen:
            issues.append(f"'{item['terim']}' öne çıkanlarda birden fazla kez yazılmış; her terim bir kez yazılır.")
        else:
            chosen[term] = cand_label[term]
            issues += label_phrase_issues(f"{item['neden_onemli']}; {item['dayanak']}", item["terim"],
                                          {chosen[term]}, rows, sources)
            row = cand_row[term]
            issues += item_number_issues(f"{item['neden_onemli']}; {item['dayanak']}", row, rows, names)
            issues += item_direction_issues(item["neden_onemli"], row)
    if not allowed and data["one_cikanlar"]:
        issues.append("Aday listesi boş olduğu halde öne çıkan terim yazılmış.")
    seen: set[str] = set()
    for item in data["urun_katkisi"]:
        if not isinstance(item, dict) or not isinstance(item.get("terim"), str) or not isinstance(item.get("oneri"),
                                                                                                   str):
            issues.append("'urun_katkisi' içinde şemaya uymayan öğe var.")
            continue
        term = _norm(item["terim"])
        if term not in chosen:
            issues.append(f"'urun_katkisi' içindeki '{item['terim']}' öne çıkanlar arasında değil.")
            continue
        if term in seen:
            issues.append(f"'urun_katkisi' içinde '{item['terim']}' birden fazla kez yazılmış; her terim için tek "
                          "öneri yazılır.")
            continue
        seen.add(term)
        if _PROMOTE.search(item["oneri"]) and not _NOT_PROMOTE.search(item["oneri"]) and chosen[term] in DOWN_LABELS:
            issues.append(f"'{item['terim']}' ilgisi düşüyor / geçen yıldan düşük olduğu halde 'öne çıkar' "
                          "önerilmiş.")
        issues += label_phrase_issues(item["oneri"], item["terim"], {chosen[term]}, rows, sources)
        issues += item_number_issues(item["oneri"], cand_row[term], rows, names)
    # Söyleyemediklerimiz: serbest metindeki sayısal iddialar da (madde 2) tek aday terim geçen parçada o kayıtla
    # eşleşmeli. Etiket ifadeleri burada denetlenmez (bu bölüm sınırları anlatır).
    for text in (x for x in data["soyleyemediklerimiz"] if isinstance(x, str)):
        for clause in _CLAUSE.split(text):
            low = _lower_tr(clause or "")
            named = [lb for lb in sorted({r["label"] for r in rows}, key=len, reverse=True) if _lower_tr(lb) in low]
            if len(named) == 1 and _norm(named[0]) in cand_row:
                issues += item_number_issues(clause, cand_row[_norm(named[0])], rows, names)
    # Özet: terim adı geçen her cümle parçasında etiket ifadesi o terime uymalı; tek terim geçiyorsa yüzdeler de o
    # terimin kaydıyla eşleşmeli.
    for clause in _CLAUSE.split(data["ozet"]):
        low = _lower_tr(clause or "")
        named = [lb for lb in sorted({r["label"] for r in rows}, key=len, reverse=True) if _lower_tr(lb) in low]
        if len(named) == 1 and _norm(named[0]) in cand_row:
            issues += item_number_issues(clause, cand_row[_norm(named[0])], rows, names)
        for label in named:
            ok = {cand_label[_norm(label)]} if _norm(label) in cand_label else \
                {r.get("trend_label") for r in rows if r["label"] == label}
            issues += label_phrase_issues(clause, label, ok, rows, sources)
    if not all(isinstance(x, str) for x in data["soyleyemediklerimiz"]):
        issues.append("'soyleyemediklerimiz' yalnızca metin maddeleri içermeli.")
    elif any(len(re.findall(r"[.;]\s+\S", x)) >= 3 for x in data["soyleyemediklerimiz"]):
        issues.append("'soyleyemediklerimiz' içinde birden çok sınır tek maddede birleştirilmiş; her sınır ayrı bir "
                      "liste öğesi olmalı.")
    return issues


def items(data, key: str) -> list:
    """Yanıttaki bir liste alanını güvenle okur: alan yoksa, null ya da liste değilse boş liste.

    Modelin bozuk yanıtı (ör. "one_cikanlar": null) denetimi ya da raporu TypeError ile düşürmesin diye bütün okumalar
    bundan geçer. Bozukluğun kendisi validate_structured'da şema sorunu olarak raporlanır.
    """
    v = data.get(key) if isinstance(data, dict) else None
    return v if isinstance(v, list) else []


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def structured_as_text(data) -> str:
    """Serbest metin denetimi için yanıtı başlıklı metne çevirir (1-3 gövde, 4 sınırlar). Bozuk girdide çökmez."""
    ozet = _s(data.get("ozet")) if isinstance(data, dict) else ""
    picks = [i for i in items(data, "one_cikanlar") if isinstance(i, dict)]
    lines = ["## 1. Öne çıkanlar", f"- {ozet}"]
    lines += [f"- {_s(i.get('terim'))} ({_s(i.get('kaynak'))}): {_s(i.get('neden_onemli'))}" for i in picks]
    lines += ["## 2. Destekleyen ölçüm ve dönem"]
    lines += [f"- {_s(i.get('terim'))} ({_s(i.get('kaynak'))}): {_s(i.get('dayanak'))}" for i in picks
              if _s(i.get("dayanak"))]
    lines += ["## 3. Ürün katkısı"]
    lines += [f"- {_s(i.get('terim'))}: {_s(i.get('oneri'))}" for i in items(data, "urun_katkisi")
              if isinstance(i, dict)]
    lines += ["## 4. Söyleyemediklerimiz"]
    lines += [f"- {x}" for x in items(data, "soyleyemediklerimiz") if isinstance(x, str)]
    return "\n".join(lines)


_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b")


def check_dates(text: str, window: dict | None) -> list[str]:
    """Yanıttaki tarihler (gg.aa.yyyy) analiz dönemlerinin sınır tarihlerinden biri olmalı."""
    if not window:
        return []
    allowed = {v for v in window.values() if isinstance(v, str)}
    bad = []
    for m in _DATE.finditer(text):
        iso = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        if iso not in allowed:
            bad.append(m.group(0))
    return [f"Analiz dönemlerinde olmayan tarih(ler): {', '.join(sorted(set(bad)))}"] if bad else []


_SCHEMA_KEYS = (("ozet", str), ("one_cikanlar", list), ("urun_katkisi", list), ("soyleyemediklerimiz", list))


def schema_valid(data) -> bool:
    """Üst düzey alanlar var ve türleri doğru mu (metin denetimine geçmenin ön koşulu)."""
    return isinstance(data, dict) and all(isinstance(data.get(k), t) for k, t in _SCHEMA_KEYS)


def review(data, rows: list[dict], names: dict, window: dict | None = None) -> dict:
    """Tam denetim: şema/aday kuralları + metin denetimi (+ verilirse tarih denetimi).

    Şema geçersizse (alan eksik, null ya da türü yanlış) metin denetimi yapılmaz: bozuk veri metne çevrilip
    "denetlenmiş" gibi gösterilmez. Sonuç `status` alanında: accepted (tüm denetimler geçti) ya da rejected.
    """
    structural = validate_structured(data, rows, names)
    schema_ok = schema_valid(data)
    if schema_ok:
        text = structured_as_text(data)
        text_check = check_output(text, rows)
        issues = structural + text_check.get("claim_issues", []) + check_dates(text, window)
    else:
        text_check = {"unmatched_percentages": []}
        issues = list(structural)
    if text_check.get("unmatched_percentages"):
        issues.append("Hesaplanan sonuçlarda olmayan yüzdeler: "
                      + ", ".join(f"%{v:g}" for v in text_check["unmatched_percentages"]))
    if not schema_ok:
        note = "Yanıt beklenen biçimde değil (şema hatası); kabul edilmedi ve sonraki aşamaya aktarılmamalı."
    elif issues:
        note = "Yanıtta hesaplanan sonuçlarla uyuşmayan ifadeler var; aşağıdaki uyarılara bakın."
    else:
        note = "Yanıt hesaplanan sonuçlarla tutarlı."
    return {"ok": not issues, "status": "accepted" if not issues else "rejected", "schema_ok": schema_ok,
            "issues": issues, "structural_issues": structural,
            "unmatched_percentages": text_check.get("unmatched_percentages", []), "note": note}
