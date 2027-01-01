import re
from datetime import date

_DATE_FULL_RE = re.compile(r"(?:(\d{4})-(\d{2})-(\d{2})|(\d{4})年(\d{1,2})月(\d{1,2})日)")
_DATE_SCAN_RE = re.compile(r"(?<!\d)(?:\d{4}-\d{1,2}-\d{1,2}|\d{4}年\d{1,2}月\d{1,2}日)(?!\d)")
_ENERGY_TEXT_RE = re.compile(r"(?<!\d)(?:1级能效|2级能效|1级水效)")

def _parse_date(text):
    m = _DATE_FULL_RE.fullmatch(text.strip())
    if not m:
        return None
    try:
        return date(int(m.group(1) or m.group(4)), int(m.group(2) or m.group(5))
, int(m.group(3) or m.group(6))).isoformat()
    except ValueError:
        return None

def _explicit_energy_candidates(raw):
    s = raw.strip()
    if s in ("1级", "2级"):
        return {"1级能效" if s == "1级" else "2级能效"}
    found = set(_ENERGY_TEXT_RE.findall(s))
    return found or ({s} if s else set())

def _category_from_text(question, aliases, categories):
    cat_set = {c for c in categories if isinstance(c, str) and c}
    surface = {}
    for c in cat_set:
        surface.setdefault(c, set()).add(c)
    for alias, canonical in aliases.items():
        if isinstance(alias, str) and alias and canonical in cat_set and alias not in cat_set:
            surface.setdefault(alias, set()).add(canonical)
    if not surface or not question:
        return None
    ordered = sorted(surface, key=lambda s: (-len(s), s))
    pattern = re.compile("|".join(re.escape(s) for s in ordered))
    found = set()
    for hit in pattern.finditer(question):
        found.update(surface[hit.group(0)])
    return next(iter(found)) if len(found) == 1 else None

def collect_appliance_context(params, question, aliases, categories):
    question = question if isinstance(question, str) else ""
    clarifications = []
    def add(field):
        if field not in clarifications: clarifications.append(field)
    cat_set = {c for c in categories if isinstance(c, str) and c}
    raw_cat = next((params[k] for k in ("product_category", "category")
                    if params.get(k) is not None and str(params.get(k)).strip()), None)
    if raw_cat is not None:
        if not isinstance(raw_cat, str):
            category = None
            add("product_category")
        else:
            s = raw_cat.strip()
            if s in cat_set: category = s
            elif s in aliases and aliases[s] in cat_set: category = aliases[s]
            else: category = None; add("product_category")
    else:
        category = _category_from_text(question, aliases, categories)
        if category is None: add("product_category")
    raw_date = params.get("purchase_date")
    date_missing = False
    if raw_date is not None and str(raw_date).strip():
        purchase_date = _parse_date(str(raw_date))
        explicit_hits = [_parse_date(m.group(0)) for m in _DATE_SCAN_RE.finditer(question)]
        if purchase_date is None or any(x is None or x != purchase_date for x in explicit_hits):
            purchase_date = None; add("purchase_date")
    else:
        hits = [m.group(0) for m in _DATE_SCAN_RE.finditer(question)]
        dates = [_parse_date(x) for x in hits]
        if not hits:
            purchase_date = None
            date_missing = True
        elif any(x is None for x in dates) or len(set(dates)) != 1:
            purchase_date = None
            add("purchase_date")
        else:
            purchase_date = dates[0]
    text_energy = set(_ENERGY_TEXT_RE.findall(question))
    raw_energy = params.get("energy_level")
    if raw_energy is not None and str(raw_energy).strip():
        raw = str(raw_energy).strip()
        explicit_set = _explicit_energy_candidates(raw)
        permitted = {"1级能效", "2级能效", "1级水效"}
        if len(explicit_set | text_energy) != 1 or not (explicit_set | text_energy).issubset(permitted):
            energy_level = None; add("energy_level")
        else: energy_level = next(iter(explicit_set | text_energy))
    elif len(text_energy) > 1:
        energy_level = None; add("energy_level")
    else:
        energy_level = next(iter(text_energy)) if text_energy else None
    return {"category": category, "purchase_date": purchase_date, "energy_level": energy_level,
            "date_missing": date_missing, "needs_clarification": clarifications}

