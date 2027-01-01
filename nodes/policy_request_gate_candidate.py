import math
from datetime import date


def _flagged(needs, field):
    if isinstance(needs, dict):
        return bool(needs.get(field))
    items = [needs] if isinstance(needs, str) else needs
    if not isinstance(items, (list, tuple, set, frozenset)):
        return False
    key = field.casefold().replace("_", " ")
    for item in items:
        if isinstance(item, str):
            text = item.strip().casefold().replace("_", " ").replace("-", " ")
            if key in text or (field == "energy_level" and "energy" in text):
                return True
    return False


def _category_rules(categories, aliases):
    if isinstance(categories, dict):
        raw = list(categories.keys())
    elif isinstance(categories, (list, tuple, set, frozenset)):
        raw = list(categories)
    elif isinstance(categories, str):
        raw = [categories]
    else:
        raw = []
    canon = []
    for value in raw:
        if isinstance(value, str):
            name = value.strip()
            if name and name not in canon:
                canon.append(name)
    canonical = set(canon)
    pairs = []
    if isinstance(aliases, dict):
        for key, value in aliases.items():
            if isinstance(key, str) and isinstance(value, str):
                pairs.append((key.strip(), value.strip()))
            elif isinstance(key, str) and isinstance(value, (list, tuple, set, frozenset)):
                if key.strip() in canonical:
                    for alias in value:
                        if isinstance(alias, str):
                            pairs.append((alias.strip(), key.strip()))
    elif isinstance(aliases, (list, tuple)):
        for item in aliases:
            if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], str):
                pairs.append((item[0].strip(), item[1].strip()))
            elif isinstance(item, dict):
                alias = item.get("alias")
                target = item.get("category", item.get("canonical"))
                if isinstance(alias, str) and isinstance(target, str):
                    pairs.append((alias.strip(), target.strip()))
    alias_map = {}
    for alias, target in pairs:
        if not alias:
            continue
        if alias in canonical and target not in canonical:
            alias_map.setdefault(target, alias)
        elif alias not in canonical and target in canonical:
            alias_map[alias] = target
    return canon, alias_map


def _text_categories(text, canon, alias_map):
    if not isinstance(text, str) or not text:
        return []
    literals = {name: name for name in canon}
    for alias, target in alias_map.items():
        literals.setdefault(alias, target)
    alternatives = sorted(literals.items(), key=lambda pair: (-len(pair[0]), pair[0]))
    used = [False] * len(text)
    found = []
    for literal, category in alternatives:
        if not literal:
            continue
        start = 0
        while True:
            pos = text.find(literal, start)
            if pos < 0:
                break
            end = pos + len(literal)
            if not any(used[pos:end]):
                used[pos:end] = [True] * len(literal)
                if category not in found:
                    found.append(category)
            start = pos + 1
    return found


def _explicit_category(params, canonical, alias_map):
    invalid = False
    found = []
    for field in ("product_category", "category"):
        if field not in params:
            continue
        value = params.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            invalid = True
            continue
        text = value.strip()
        if not text:
            invalid = True
            continue
        normalized = text if text in canonical else alias_map.get(text)
        if normalized is None:
            invalid = True
        elif normalized not in found:
            found.append(normalized)
    return invalid, found


def _iso_date(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        return None
    try:
        date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return text


def resolve_appliance_request(params, question, aliases, categories, collect_context, parse_date, parse_amount):
    safe_params = params if isinstance(params, dict) else {}
    safe_question = question if isinstance(question, str) else ""
    canon, alias_map = _category_rules(categories, aliases)
    invalid_explicit, explicit = _explicit_category(safe_params, set(canon), alias_map)
    text_cats = _text_categories(safe_question, canon, alias_map)
    category = None
    if not invalid_explicit and len(explicit) <= 1:
        if explicit:
            if not text_cats or (len(text_cats) == 1 and text_cats[0] == explicit[0]):
                category = explicit[0]
        elif len(text_cats) == 1:
            category = text_cats[0]
    ctx = collect_context(safe_params, safe_question, aliases, categories)
    ctx = ctx if isinstance(ctx, dict) else {}
    energy = ctx.get("energy_level")
    if _flagged(ctx.get("needs_clarification"), "energy_level") or not isinstance(energy, str) or not energy.strip():
        energy = None
    else:
        energy = energy.strip()
    date_result = parse_date(safe_params.get("purchase_date"), safe_question)
    purchase_date = None
    if isinstance(date_result, dict) and not date_result.get("needs_clarification"):
        purchase_date = _iso_date(date_result.get("value"))
    raw_amount = parse_amount(safe_params, safe_question)
    purchase_amount = None
    if not isinstance(raw_amount, bool) and isinstance(raw_amount, (int, float)):
        try:
            number = float(raw_amount)
        except (OverflowError, ValueError):
            number = None
        if number is not None and math.isfinite(number) and number >= 0:
            purchase_amount = 0.0 if number == 0 else number
    missing = []
    if category is None:
        missing.append("product_category")
    if energy is None:
        missing.append("energy_level")
    if purchase_date is None:
        missing.append("purchase_date")
    if purchase_amount is None:
        missing.append("purchase_amount")
    return {
        "category": category,
        "energy_level": energy,
        "purchase_date": purchase_date,
        "purchase_amount": purchase_amount,
        "missing_fields": missing,
    }


def execute_appliance_request(calc, params, question, aliases, categories, collect_context, parse_date, parse_amount):
    resolved = resolve_appliance_request(params, question, aliases, categories, collect_context, parse_date, parse_amount)
    context = dict(resolved)
    missing = list(resolved["missing_fields"])
    if missing:
        return {"kind": "clarification", "subsidy": None, "missing_fields": missing, "context": context}
    calc_result = calc.calculate_appliance_subsidy(
        resolved["purchase_amount"],
        category=resolved["category"],
        energy_level=resolved["energy_level"],
        purchase_date=resolved["purchase_date"],
    )
    return {"kind": "historical_rule_result", "calculator_result": calc_result, "context": context}