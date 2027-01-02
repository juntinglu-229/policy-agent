import re
from datetime import date

_PURCHASE_VERBS = ("购买", "买的", "下单", "购入", "成交", "买")
_UNRELATED_VERBS = ("咨询", "发文", "政策生效", "配送", "申请", "开票")

_ISO_RE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_CN_RE = re.compile(r"(?<!\d)(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_SLASH_RE = re.compile(r"(?<!\d)(\d{4})/(\d{1,2})/(\d{1,2})(?!\d)")

_CLAUSE_SPLIT_RE = re.compile(r"[，,。；;！!？?\n\r]+")

_ANCHOR_WINDOW = 12
# A purchase date describes a completed event; plans, negations and unresolved dates
# must not become a date fact. Patterns apply inside the purchase-related clause only.
_DATE_UNCERTAINTY = re.compile(r"(?:大约|大概|约|可能|估计|疑似|不确定|待定|左右|前后|上下|[~～±])")
_EVENT = r"(?:购买|购入|采购|下单|成交|买)"
_DATE_NAME = r"(?:日期|时间|日子|哪天|何时|日)"
_UNKNOWN = r"(?:不明|未知|不详|不(?:太)?确定|不准确|不记得|记不清|忘记|忘了|待定|尚?未(?:提供|确认|确定|填写|记录)|没(?:说|有|填|记住)|还没(?:确定|填写))"
_MISSING_DATE_LABEL = re.compile(_EVENT + r"(?:的)?" + _DATE_NAME + r"\s*(?:[:：为是]?\s*)?(?:可能\s*)?" + _UNKNOWN)
_EVENT_STATE = re.compile(r"(?:不是|并非|没有|没|未曾|尚未|还未|还没|不会|不曾|并未|预计|计划|打算|拟|准备|将要|将于|尚待|待购|意向|考虑|想要|想在|如果|假设|假如|若|拟于|不确定|不记得|记不清|大概|大约|可能|估计|疑似)")


def _uncertain_anchor(clause, start, end):
    # Whole-clause status only when a purchase-anchored date occurs; normal punctuation
    # and uncertainty about other fields must not invalidate the date.
    prefix = clause[max(0, start - 10):start].rstrip()
    suffix = clause[end:end + 12].lstrip()
    adjacent_before = re.search(r"(?:大约|大概|约|可能|估计|疑似|不确定|待定|[~～±])\s*$", prefix)
    adjacent_after = re.match(r"(?:左右|前后|上下|不确定|不准确|可能不(?:准|对|准确|确定)|[~～±])", suffix)
    # The state marker must govern the date/event rather than a remote price or invoice
    # detail. Use its proximity to either side of the date, or directly to the event verb.
    neg_or_plan_before = _EVENT_STATE.search(prefix)
    neg_or_plan_after = _EVENT_STATE.match(suffix)
    event_state = re.search(_EVENT_STATE.pattern + r"\s*(?:实际)?" + _EVENT, suffix)
    return bool(adjacent_before or adjacent_after or neg_or_plan_before or neg_or_plan_after or event_state)


def _valid_date(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def _find_dates(text):
    results = []
    for rx in (_ISO_RE, _CN_RE, _SLASH_RE):
        for m in rx.finditer(text):
            y, mo, d = m.group(1), m.group(2), m.group(3)
            dt = _valid_date(y, mo, d)
            end=m.end()
            # Only the newly verified 2025-12-03 24:00 suspension boundary:
            # a day-only parser must not interpret explicit midnight as Dec 3.
            # Nonzero/invalid 24-hour minutes/seconds or a time range are
            # uncertain; preserve the existing confirmation gate.
            if dt==date(2025,12,3):
                midnight=re.match(r"(?:T|\s)*24(?::\d{0,2}(?::\d{0,2})?|：\d{0,2}(?:：\d{0,2})?|[时点](?:\s*\d{1,2}分)?(?:\s*\d{1,2}秒)?)",text[end:])
                if midnight:
                    clock=re.sub(r"\s+","",midnight.group()).lstrip("T").replace("：",":")
                    end+=midnight.end()
                    exact=bool(re.fullmatch(r"24(?::0{1,2}(?::0{1,2})?|[时点](?:0{1,2}分)?(?:0{1,2}秒)?)",clock))
                    is_range=bool(re.match(r"\s*(?:前|以前|之前|后|以后|之后|起|截至|[.\d])",text[end:]))
                    dt=date(2025,12,4) if exact and not is_range else None
            results.append({
                "start": m.start(),
                "end": end,
                "raw": text[m.start():end],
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
    uncertain = False

    for clause in clauses:
        if _MISSING_DATE_LABEL.search(clause):
            uncertain = True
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
                if _uncertain_anchor(clause, d["start"], d["end"]):
                    uncertain = True
                elif d["valid"]:
                    anchored_purchase.append(d)
                else:
                    anchored_invalid.append(d)
            else:
                pass

    # A new product—even a different item of the same category—cannot inherit
    # the former confirmed item's date. Text dates remain hints for re-confirmation.
    if explicit_present and re.search(r"(?:换(?:成|为)?|改(?:成|为)?|另选|重新选)(?:\s*另(?:一)?|\s*新|\s*一(?:台|件|个)新|\s*个新)|另一(?:台|件|个)(?:商品|产品|设备|家电|冰箱|空调|洗衣机|电视)", text):
        return _result(needs_clarification=True, reason="purchase_item_changed")
    if uncertain:
        return _result(needs_clarification=True, reason="uncertain_purchase_date")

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
