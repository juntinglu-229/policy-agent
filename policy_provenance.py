"""Public policy estimation boundary. Legacy arithmetic in tools.py is fixture-only.

No live approval, current-rule lookup, or policy data update. Only the explicitly
reviewed archived snapshot may produce an explicitly historical estimate.
"""
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import hashlib
import json
import math

ROOT = Path(__file__).resolve().parent
RULES_PATH = ROOT / "rules" / "subsidy_rules.json"
ARCHIVE_PATH = ROOT / "市级消费活动政策" / "关于印发《济南市2025年家电以旧换新补贴实施细则》的通知(1).pdf"
APPROVED_SNAPSHOT_SHA = "9412a0ce16d4d381ce78c05b77e5b56c08c227250d0e2d1229c1b24885c5ae7f"
ARCHIVE_SHA = "a93bbd516ed9c890c34021d62dbbba14be37f888db5414e4f80e4b00e9f18935"
RULE_GROUPS = ("家电", "济南自主家电品类", "历史家电规则")
ARCHIVE_GROUP = "历史家电规则"
ARCHIVE_PUBLISHED = date(2025, 1, 20)
ARCHIVE_LIMIT = date(2025, 12, 31)
SCHEMA = "2.0"

@dataclass(frozen=True)
class Snapshot:
    code: str
    data: dict | None = None
    digest: str | None = None

    @property
    def ok(self):
        return self.code == "reviewed_snapshot"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def _unique_object(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate JSON key")
        d[k] = v
    return d

def _parse_date(value):
    if type(value) is date:
        return value
    if not isinstance(value, str):
        return None
    try:
        result = date.fromisoformat(value)
        return result if value == result.isoformat() else None
    except ValueError:
        return None

def _number(value, lower=0, upper=math.inf):
    try:
        return type(value) in (int,float) and math.isfinite(value) and lower <= value <= upper
    except OverflowError:
        return False

def validate_snapshot(raw: bytes, approved_sha=APPROVED_SNAPSHOT_SHA, as_of=None):
    """Check structure and overlapping exact categories before accepting the pinned version."""
    digest = sha(raw)
    try:
        data = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, TypeError):
        return Snapshot("invalid_json", digest=digest)
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA:
        return Snapshot("unsupported_schema", digest=digest)
    updated = _parse_date(data.get("updated_at"))
    if updated is None or updated > (as_of or date.today()):
        return Snapshot("invalid_revision_date", digest=digest)
    rules = data.get("rules")
    if not isinstance(rules, dict):
        return Snapshot("invalid_rules", digest=digest)
    groups = []
    for group in RULE_GROUPS:
        rule = rules.get(group)
        if not isinstance(rule, dict):
            return Snapshot("invalid_rules", digest=digest)
        start, end = _parse_date(rule.get("effective_from")), _parse_date(rule.get("effective_to"))
        cats, tiers = rule.get("categories"), rule.get("tiers")
        source = rule.get("source")
        file = rule.get("source_file")
        if start is None or end is None or start > end:
            return Snapshot("invalid_rule_dates", digest=digest)
        if not isinstance(source,str) or not source.strip() or not isinstance(file,str) or not file.strip():
            return Snapshot("missing_source", digest=digest)
        if not isinstance(cats,list) or not cats or any(not isinstance(x,str) or not x.strip() for x in cats) or len(set(cats)) != len(cats):
            return Snapshot("invalid_categories", digest=digest)
        if not isinstance(tiers,dict) or not tiers or any(not isinstance(k,str) or not k.strip() or not _number(v,0,1) for k,v in tiers.items()):
            return Snapshot("invalid_rate", digest=digest)
        if not _number(rule.get("max_per_item")) or not _number(rule.get("min_purchase")):
            return Snapshot("invalid_amount_contract", digest=digest)
        for other_start, other_end, other_cats in groups:
            if start <= other_end and other_start <= end and set(cats) & other_cats:
                return Snapshot("conflicting_rule_groups", digest=digest)
        groups.append((start,end,set(cats)))
    if digest != approved_sha:
        return Snapshot("unreviewed_revision", digest=digest)
    return Snapshot("reviewed_snapshot", data, digest)

def read_approved_snapshot(calc, as_of=None):
    try:
        snap = validate_snapshot(RULES_PATH.read_bytes(), as_of=as_of)
    except OSError:
        return Snapshot("missing_rule_file")
    if not snap.ok:
        return snap
    # Reject fallback rules or a different in-memory revision, including races.
    if calc.rules != snap.data["rules"]:
        return Snapshot("runtime_revision_mismatch", digest=snap.digest)
    try:
        archive = ARCHIVE_PATH.read_bytes()
    except OSError:
        return Snapshot("missing_archive", digest=snap.digest)
    if sha(archive) != ARCHIVE_SHA:
        return Snapshot("archive_digest_mismatch", digest=snap.digest)
    return snap

def unavailable(code, digest=None):
    return {
        "kind":"historical_rule_unavailable", "subsidy":None, "eligible":None,
        "calculation":"保存的规则依据不足或版本不可核验，未自动计算金额或判断资格。",
        "policy_status":"需核验官方政策、产品目录和个人资格；未判断当前是否可申请。",
        "policy_provenance":{"status":"unavailable","reason":code,"snapshot_sha256":digest},
        "missing_fields":["policy_rule"],
    }

def public_appliance_estimate(calc, purchase_amount, category=None, energy_level=None, purchase_date=None, *, as_of=None):
    """Allow reviewed archived arithmetic, never current or actual eligibility."""
    today = as_of or date.today()
    snap = read_approved_snapshot(calc, as_of=today)
    if not snap.ok:
        return unavailable(snap.code, snap.digest)
    when = _parse_date(purchase_date)
    if when is None:
        return unavailable("missing_or_invalid_purchase_date",snap.digest)
    if when >= today:
        return unavailable("current_or_future_date_unverified",snap.digest)
    if not ARCHIVE_PUBLISHED <= when <= ARCHIVE_LIMIT:
        return unavailable("no_reviewed_archive_for_date",snap.digest)
    # The archive's Dec31 local review ceiling is not proof that the activity
    # remained open. A verified later municipal suspension narrows calculation.
    from policy_boundary_supplement import pause_day,pause_metadata,PAUSE_EXPLANATION,MISSING_EXPLANATION
    if pause_day(when):
        source=pause_metadata()
        reason='historical_suspension_unresolved' if source else 'historical_suspension_source_unavailable'
        result=unavailable(reason,snap.digest)
        result['policy_status']=PAUSE_EXPLANATION if source else MISSING_EXPLANATION
        result['calculation']=result['policy_status']
        if source:
            result['policy_source']=source['reference']
            result['source_url']=source['source_url']
            result['policy_provenance']['boundary_source']=source
        return result
    if not isinstance(category,str) or not category.strip() or energy_level not in ("1级能效","2级能效"):
        return unavailable("unverified_category_or_tier",snap.digest)
    if not _number(purchase_amount,0) or purchase_amount == 0:
        return unavailable("invalid_purchase_amount",snap.digest)
    historical = snap.data["rules"][ARCHIVE_GROUP]
    if purchase_amount < historical["min_purchase"]:
        return unavailable("unverified_minimum_purchase",snap.digest)
    try:
        raw = calc.calculate_appliance_subsidy(purchase_amount,category,energy_level,when)
    except (ValueError,TypeError,KeyError,OverflowError):
        return unavailable("rule_calculation_error",snap.digest)
    if raw.get("eligible") is not True or raw.get("policy_source") != historical["source"] or not _number(raw.get("subsidy")):
        return unavailable("no_reviewed_matching_rule",snap.digest)
    return {
        **raw, "eligible":None, "kind":"historical_rule_result",
        "calculation":"仅为已审阅的2025年归档算例；不代表当前政策、可申请状态或个人资格。"+raw["calculation"],
        "policy_provenance":{
            "status":"reviewed_historical_estimate","schema_version":SCHEMA,
            "snapshot_sha256":snap.digest,"snapshot_updated_at":snap.data["updated_at"],
            "source_sha256":ARCHIVE_SHA,"source_document":"济商务字〔2025〕5号",
            "source_pages":[3,4],"source_articles":[1,2],
            "source_published":ARCHIVE_PUBLISHED.isoformat(),"scope":"archived_arithmetic_only",
            "limitations":["未验证当前政策、实际资格、资金与产品目录","不推定无标产品比例或最低采购金额"],
        },
    }

def reject_unverified_tool(tool):
    """No approved date-bound complete contracts for digital/recommendation yet."""
    return {**unavailable("unreviewed_digital_or_recommendation"), "tool":tool}

