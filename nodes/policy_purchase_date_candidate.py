import re
from datetime import date

_PURCHASE_VERBS = ("购买", "买的", "下单", "购入", "成交")
_UNRELATED_VERBS = ("咨询", "发文", "政策生效", "配送", "申请", "开票")

_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_CN_RE = re.compile(r"(?<!\d)(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_SLASH_RE = re.compile(r"(?<!\d)(\d{4})/(\d{1,2})/(\d{1,2})(?!\d)")

_CLAUSE_SPLIT_RE = re.compile(r"[，,。；;！!？?\n\r]+")

_ANCHOR_WINDOW = 12


def _valid_date(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def _find_dates(text):
    results = []
    for rx in (_ISO_RE, _CN_RE):
        for m in rx.finditer(text):
            y, mo, d = m.group(1), m.group(2), m.group(3)
            dt = _valid_date(y, mo, d)
            results.append({
                "start": m.start(),
                "end": m.end(),
                "raw": m.group(0),
                "date": dt,
                "valid": dt is not None,
            })
    results.sort(key=lambda x: x["start"])
    return results


def _nearest_verb(text, start, end):
    nearby = []
    for kind, verbs in (("purchase", _PURCHASE_VERBS), ("unrelated", _UNRELATED_VERBS)):
        for verb in verbs:
            for m in re.finditer(re.escape(verb), text):
                dist = start - m.end() if m.end() <= start else m.start() - end if m.start() >= end else 0
                if dist <= _ANCHOR_WINDOW:
                    nearby.append((dist, kind, verb))
    if not nearby:
        return None
    nearest = min(a[0] for a in nearby)
    kinds = {a[1] for a in nearby if a[0] == nearest}
    if len(kinds) != 1:
        return ("ambiguous", "", "")
    return (next(iter(kinds)), "", "")


def _parse_explicit(explicit):
    if explicit is None:
        return None
    if type(explicit) is date:
        return explicit
    if not isinstance(explicit, str):
        return None
    s = explicit.strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return _valid_date(m.group(1), m.group(2), m.group(3))
    m = _CN_RE.fullmatch(s)
    if m:
        return _valid_date(m.group(1), m.group(2), m.group(3))
    return None


def _result(value=None, date_missing=False, needs_clarification=False, reason=""):
    return {
        "value": value.isoformat() if value else None,
        "date_missing": bool(date_missing),
        "needs_clarification": bool(needs_clarification),
        "reason": reason,
    }


def parse_purchase_date(explicit, question):
    explicit_dt = _parse_explicit(explicit)
    explicit_present = explicit is not None and str(explicit).strip() != ""

    text = question if isinstance(question, str) else ""
    if len(text) > 4096:
        return _result(needs_clarification=True, reason="question_too_long")
    clauses = [c for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]

    anchored_purchase = []
    anchored_invalid = []
    unanchored = []
    ambiguous = False
    partial = False

    for clause in clauses:
        dates = _find_dates(clause)
        if not dates:
            if any(v in clause for v in _PURCHASE_VERBS) and re.search(r"(?<!\d)\d{4}(?:年|[-/])", clause):
                partial = True
            continue
        for d in dates:
            anchor = _nearest_verb(clause, d["start"], d["end"])
            if anchor is None:
                unanchored.append(d)
            elif anchor[0] == "ambiguous":
                ambiguous = True
            elif anchor[0] == "purchase":
                if d["valid"]:
                    anchored_purchase.append(d)
                else:
                    anchored_invalid.append(d)
            else:
                pass

    if ambiguous or partial:
        return _result(needs_clarification=True, reason="ambiguous_or_partial_purchase_date")

    if explicit_present:
        if explicit_dt is None:
            return _result(needs_clarification=True, reason="explicit_invalid")
        if anchored_invalid:
            return _result(needs_clarification=True, reason="anchored_invalid_conflict")
        if anchored_purchase:
            distinct = {d["date"] for d in anchored_purchase}
            if len(distinct) > 1:
                return _result(needs_clarification=True, reason="purchase_conflict")
            only = next(iter(distinct))
            if only != explicit_dt:
                return _result(needs_clarification=True, reason="explicit_conflict")
        return _result(value=explicit_dt, reason="explicit_ok")

    if anchored_invalid:
        return _result(needs_clarification=True, reason="anchored_invalid")

    if anchored_purchase:
        distinct = {d["date"] for d in anchored_purchase}
        if len(distinct) > 1:
            return _result(needs_clarification=True, reason="purchase_conflict")
        return _result(value=next(iter(distinct)), reason="anchored_unique")

    if unanchored:
        return _result(needs_clarification=True, reason="unanchored_date")

    return _result(date_missing=True, reason="no_date")
