"""R6 applicability of a selected source, relative to the supplied local assessment date."""
BUDGET_FIELDS = ("monthly_income", "monthly_obligations", "household_monthly_costs", "irregular_monthly_reserve")
R6_FIELDS = (*BUDGET_FIELDS, "loan_terms")


def contradictions(draft, assertion):
    scope = assertion["scope"]
    day = draft["decision_time"][:10]
    reasons = []
    if scope["as_of"] and scope["as_of"] > day:
        reasons.append("FUTURE_AS_OF")
    if scope["effective_from"] and scope["effective_from"] > day:
        reasons.append("NOT_YET_EFFECTIVE")
    if scope["effective_to"] and scope["effective_to"] < day:
        reasons.append("EXPIRED")
    if assertion["field"] == "loan_terms":
        for key in ("issuer", "product"):
            target = draft["scope"][key]
            if target is not None and scope[key] is not None and target != scope[key]:
                reasons.append(key.upper() + "_SCOPE_MISMATCH")
    return reasons


def exclusions(evidence):
    if evidence.draft["purpose"]["selected_route"] != "R6":
        return {}
    excluded = {}
    for field in R6_FIELDS:
        row = evidence.selected(field)
        if row:
            reasons = contradictions(evidence.draft, row)
            if reasons:
                excluded[field] = reasons
    return excluded


def explain(draft, assertion, reasons):
    names = {"monthly_income":"Pendapatan", "monthly_obligations":"Komitmen bulanan",
             "household_monthly_costs":"Biaya rumah tangga", "irregular_monthly_reserve":"Cadangan bulanan",
             "loan_terms":"Penawaran"}
    scope = assertion["scope"]
    day = draft["decision_time"][:10]
    details = {
        "FUTURE_AS_OF":f"tanggal posisi {scope['as_of']} sesudah tanggal penilaian {day}",
        "NOT_YET_EFFECTIVE":f"baru berlaku pada {scope['effective_from']}, sesudah {day}",
        "EXPIRED":f"masa berlaku berakhir {scope['effective_to']}, sebelum {day}",
        "ISSUER_SCOPE_MISMATCH":"penerbit pada sumber berbeda dari penerbit tujuan",
        "PRODUCT_SCOPE_MISMATCH":"produk pada sumber berbeda dari produk tujuan",
    }
    return names[assertion["field"]] + " belum digunakan untuk penilaian ini. " + ". ".join(details[r][0].upper()+details[r][1:] for r in reasons) + ". Periksa sumber atau koreksi catatannya."
