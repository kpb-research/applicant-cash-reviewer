"""Pure applicant-side review. No network, lender defaults or machine clock."""
from .cash import compare_cash
from .evidence import compare, existing_card
from .fields import FACTS, validate
from .routes import identify, match_filing


def review(draft):
    validate(draft)
    checks = []

    def flag(code, field, text, level="review"):
        checks.append({"code": code, "field": field, "text": text, "level": level})

    target = identify(draft["plan"], flag)
    scope = match_filing(target, draft["filing"], flag)
    existing = target["route"] in ("R3", "R4")
    facts = {key: compare(key, draft[key], draft["filing"], scope, flag)
             for key in FACTS if existing or key in ("income", "obligations")}
    facility = existing_card(draft, facts, flag) if existing else None
    cash = compare_cash(draft, target, facts, flag)
    if not target["product"]:
        state = "ABSTAIN"
    elif any(check["level"] == "review" for check in checks):
        state = "REVIEW_REQUIRED"
    elif any(check["level"] == "wait" for check in checks):
        state = "WAIT_IMPROVE"
    else:
        state = "PROCEED_WITH_ACTIONS"
    return {
        "state": state, "target": target, "filing_match": scope, "facts": facts,
        "facility": facility, "cash": cash, "checks": checks,
        "approval": "ABSTAIN", "limit_estimate": "N_A_WITH_REASON", "issuer_policy": "UNKNOWN",
        "boundary": "Simulasi persiapan saja. Keputusan, limit baru dan aturan internal bank tidak dinilai. "
                    "Tidak ada dokumen yang diverifikasi atau dikirim oleh alat ini.",
    }
