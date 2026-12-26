"""Exact functions from frozen applicant.py, with isolated import scaffold."""
import math

def _usable(item):
    return (isinstance(item, dict) and item.get("status") == "KNOWN"
            and item.get("source") in ("APPLICANT_REPORTED", "SYNTHETIC_DOCUMENT")
            and item.get("value") not in (None, ""))

def _value(evidence, key):
    item = evidence.get(key)
    return item["value"] if _usable(item) else None

def _amount(value, positive=False):
    return (type(value) in (int, float) and abs(value) < 10 ** 15 and math.isfinite(value)
            and (value > 0 if positive else value >= 0))

def _loan_math(evidence, intake):
    terms = _value(evidence, "loan_terms")
    income = _value(evidence, "monthly_income")
    obligations = _value(evidence, "monthly_obligations")
    if not isinstance(terms, dict) or not _amount(income, True) or not _amount(obligations):
        return {}
    payment, fees, tenor = (terms.get(k) for k in ("monthly_payment", "fees", "tenor_months"))
    if not (_amount(payment, True) and _amount(fees) and type(tenor) is int and 0 < tenor < 10 ** 6):
        return {}
    values = {"monthly_income_idr": income, "existing_monthly_commitments_idr": obligations,
              "quoted_monthly_payment_idr": payment, "upfront_fees_idr": fees,
              "tenor_months": tenor,
              "income_after_stated_commitments_and_payment_idr": round(income - obligations - payment, 2)}
    living = _value(evidence, "household_monthly_costs")
    reserve = _value(evidence, "irregular_monthly_reserve")
    if _amount(living) and _amount(reserve):
        values["monthly_living_costs_idr"] = living
        values["monthly_irregular_cost_reserve_idr"] = reserve
        values["monthly_cash_after_stated_costs_idr"] = round(income - obligations - payment - living - reserve, 2)
    principal, fee_treatment = terms.get("principal"), terms.get("fee_treatment")
    if intake and _amount(principal, True) and fee_treatment in ("DEDUCTED", "PAID_SEPARATELY"):
        values["quoted_principal_idr"] = principal
        values["scheduled_payments_plus_stated_fees_idr"] = round(payment * tenor + fees, 2)
        values["stated_cost_above_principal_idr"] = round(payment * tenor + fees - principal, 2)
        values["net_cash_after_upfront_fees_idr"] = round(principal - fees, 2)
        values["funding_received_idr"] = round(principal - fees, 2) if fee_treatment == "DEDUCTED" else principal
        values["fees_due_separately_idr"] = fees if fee_treatment == "PAID_SEPARATELY" else 0
        need = _value(evidence, "cash_need")
        if _amount(need, True):
            values["cash_needed_idr"] = need
            values["cash_gap_after_upfront_fees_idr"] = round(need - values["net_cash_after_upfront_fees_idr"], 2)
    return values
