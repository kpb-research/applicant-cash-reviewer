"""Cash now is a stock. A household's monthly balance is a separate flow."""
from p2slice.current_scope import contradictions
from p2slice.loan_math import _loan_math


def rupiah(value):
    return "Rp" + f"{abs(value):,}".replace(",", ".")


def _card(draft, route, room, flag):
    budget = draft["budget"]
    free = budget["cash"]
    if route == "R5":
        pledge = draft["deposit"]
        amount = pledge["pledge"]
        if not amount or not pledge["on"] or pledge["terms"] != "written":
            flag("DEPOSIT_TERMS", "deposit.pledge",
                 "Periksa jumlah blokir, ketersediaan dan syarat pelepasan tertulis. Jangan hitung bunga atau pencairan.")
        free = free - amount if free is not None and amount else None
    spend = budget["spend"]
    if budget["cash"] is None:
        flag("LIQUIDITY", "budget.cash", "Hitung dana yang sudah tersedia di luar biaya hidup dan cadangan.")
    if not spend:
        flag("SPEND", "budget.spend", "Isi nilai positif untuk belanja tambahan yang ingin dilunasi penuh.")
        spend = None
    if not budget["cycle"]:
        flag("FREQUENCY", "budget.cycle", "Pisahkan belanja berulang dari kebutuhan sekali saja.")
    funding = free - spend if free is not None and spend is not None else None
    due_month = room - spend if room is not None and spend is not None else None
    monthly = None
    if budget["cycle"] and due_month is not None:
        monthly = room if budget["cycle"] == "once" else due_month
    if monthly != due_month and monthly is not None and due_month < 0:
        flag("ONE_TIME_PRESSURE", "budget.spend",
             f"Bulan pelunasan kurang {rupiah(due_month)} dari arus bulanan. Cek dana terpisah untuk kebutuhan sekali ini.", "wait")
    return {"basis": "FULL_CARD_REPAYMENT", "available_after_pledge_idr": free,
            "full_payment_idr": spend, "payment_month_remaining_idr": due_month,
            "funding_margin_idr": funding, "monthly_remaining_idr": monthly}


def _loan(draft, observed, flag):
    q, plan = draft["quote"], draft["plan"]
    result = {"basis": "KTA", "funding_margin_idr": None, "monthly_remaining_idr": None}
    if (q["basis"] != "document" or not q["bank"] or not plan["bank"] or not q["on"] or not q["until"]
            or not q["principal"] or not q["months"] or not q["payment"] or q["fees"] is None
            or not q["mode"] or not q["need"]):
        flag("INCOMPLETE_QUOTE", "quote.basis", "Cek bank, masa berlaku, kebutuhan dan rincian lengkap penawaran KTA.")
        return result
    scope = {"as_of": q["on"], "effective_from": q["on"], "effective_to": q["until"],
             "issuer": q["bank"], "product": "TERM_LOAN"}
    selected = {"decision_time": plan["as_of"], "scope": {"issuer": plan["bank"], "product": "TERM_LOAN"}}
    reasons = contradictions(selected, {"field": "loan_terms", "scope": scope})
    if "EXPIRED" in reasons:
        flag("QUOTE_EXPIRED", "quote.until", "Penawaran telah berakhir. Minta penawaran tertulis yang masih berlaku.")
    if "ISSUER_SCOPE_MISMATCH" in reasons:
        flag("QUOTE_ISSUER", "quote.bank", "Bank pada penawaran berbeda. Gunakan dokumen dari bank tujuan.")
    if q["fees"] > q["principal"]:
        flag("QUOTE_FEES", "quote.fees", "Biaya melebihi pokok. Periksa angka dan cara pembayarannya.")
    if reasons or q["fees"] > q["principal"]:
        return result
    if plan["when"] and plan["when"] > q["until"]:
        flag("QUOTE_DATES", "plan.when", "Penawaran berakhir sebelum kebutuhan. Minta konfirmasi untuk tanggal itu.")
    if not observed["income"] or observed["obligations"] is None:
        flag("LOAN_BUDGET", "income.observed", "Periksa penghasilan positif dan kewajiban untuk perhitungan KTA.")
        return result

    def known(value, source="APPLICANT_REPORTED"):
        return {"value": value, "status": "KNOWN", "source": source}

    # The worksheet asks for a single combined figure including the reserve.
    # Keep it intact without inventing a split between these components.
    costs = draft["budget"]["costs"]
    evidence = {"monthly_income": known(observed["income"]),
                "monthly_obligations": known(observed["obligations"]),
                "cash_need": known(q["need"]),
                "loan_terms": known({"principal": q["principal"], "fees": q["fees"],
                                     "monthly_payment": q["payment"], "tenor_months": q["months"],
                                     "fee_treatment": q["mode"]}, "SYNTHETIC_DOCUMENT")}
    values = _loan_math(evidence, True)
    after_payment = values["income_after_stated_commitments_and_payment_idr"]
    result.update(funding_margin_idr=-values["cash_gap_after_upfront_fees_idr"],
                  monthly_remaining_idr=None if costs is None else after_payment - costs,
                  received_idr=values["funding_received_idr"],
                  separate_fees_idr=values["fees_due_separately_idr"],
                  net_idr=values["net_cash_after_upfront_fees_idr"], need_idr=q["need"],
                  payment_idr=q["payment"], months=q["months"])
    if result["separate_fees_idr"]:
        cash = draft["budget"]["cash"]
        if cash is None or cash < result["separate_fees_idr"]:
            flag("SEPARATE_FEE", "budget.cash", "Verifikasi dana untuk biaya yang dibayar terpisah sebelum pencairan.",
                 "wait" if cash is not None else "review")
    return result


def compare_cash(draft, target, facts, flag):
    observed = {key: item["for_target"]["observed"] for key, item in facts.items()}
    income, debt = observed["income"], observed["obligations"]
    cash_record = draft["budget"]
    costs = cash_record["costs"]
    if costs is None:
        flag("COSTS", "budget.costs", "Sertakan biaya hidup dan cadangan untuk pengeluaran tidak rutin.")
    room = income - debt - costs if None not in (income, debt, costs) else None
    if target["route"] == "R6":
        result = _loan(draft, observed, flag)
        next_check = "Cek potongan dan dana bersih dari penawaran."
    elif target["route"]:
        result = _card(draft, target["route"], room, flag)
        next_check = "Tunda atau kurangi belanja. Jangan hitung limit atau gaji mendatang sebagai kas saat ini."
    else:
        return {}
    if cash_record["cash"] is not None and (target["route"] != "R6" or result.get("separate_fees_idr")):
        if cash_record["on"] is None:
            flag("CASH_UNDATED", "budget.on",
                 "Tanggal dana bebas tidak diketahui. Cek saldo terkini sebelum mengandalkan angka ini.", "verify")
        elif cash_record["on"] < target["as_of"]:
            flag("CASH_RECHECK", "budget.on",
                 "Dana bebas dicatat sebelum tanggal penilaian. Periksa kembali ketersediaannya.", "verify")
    result["monthly_before_idr"] = room
    funding, monthly = result["funding_margin_idr"], result["monthly_remaining_idr"]
    if funding is not None and funding < 0:
        flag("FUNDING_SHORT", "quote.fees" if target["route"] == "R6" else "budget.cash",
             f"Dana kurang {rupiah(funding)}. {next_check}", "wait")
    if monthly is not None and monthly < 0:
        flag("MONTHLY_SHORT", "obligations.observed",
             f"Anggaran bulanan kurang {rupiah(monthly)}. Tinjau kewajiban dan kecilkan beban baru.", "wait")
    if funding == 0 or monthly == 0:
        flag("NO_BUFFER", "budget.costs", "Salah satu saldo tepat nol. Cek biaya yang belum tercatat.", "wait")
    return result
