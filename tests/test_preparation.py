"""Independent amounts and boundary cases for the new local adapter."""
from copy import deepcopy
import json
import unittest

from p2slice.wire import Invalid

from preparation.fields import blank
from preparation.review import review
from preparation.sheet import MAX_VERSIONS, correct, prepare, read_json, reopen


def first():
    form = blank()
    form["plan"].update(goal="first", first="plain", as_of="2026-06-15", bank="B",
                        channel="digital", use="online")
    form["filing"]["stage"] = "no"
    form["income"].update(observed=5000000, source="record", on="2026-06-01")
    form["obligations"].update(observed=1200000, source="record", on="2026-06-02")
    form["budget"].update(costs=2340000, cash=1459999, on="2026-06-15", spend=1460000, cycle="monthly")
    return form


def filed():
    form = first()
    form["filing"].update(stage="sent", bank="B", product="plain", channel="digital", sent_on="2026-06-10")
    form["income"].update(submitted=5050000, proof="copy")
    form["obligations"].update(submitted=1200000, proof="copy", visible=1200000, ack="field", ack_on="2026-06-12")
    return form


def codes(result):
    return {check["code"] for check in result["checks"]}


def loan():
    form = first()
    form["plan"].update(goal="loan", first=None)
    form["quote"].update(bank="B", on="2026-05-01", until="2026-06-15", basis="document",
                         need=6800000, principal=7000000, fees=200004, mode="DEDUCTED",
                         payment=1459999, months=6)
    return form


class Preparation(unittest.TestCase):
    def test_product_not_shopping_channel(self):
        form = first()
        r = review(form)
        self.assertEqual((r["target"]["route"], r["filing_match"]), ("R2", "NOT_SENT"))
        self.assertIn("langsung", r["target"]["action"])
        self.assertIsNone(r["facility"])
        self.assertNotIn("card", r["facts"])
        self.assertNotIn("CARD_HISTORY", codes(r))
        form["plan"]["channel"] = "partner"
        mixed = review(form)
        self.assertEqual(mixed["target"]["route"], "R2")
        self.assertIn("CHANNEL_PRODUCT", codes(mixed))
        form["plan"]["first"] = "partner"
        partner = review(form)
        self.assertEqual(partner["target"]["route"], "R1")
        self.assertIn("mitra", partner["target"]["action"])
        self.assertEqual(partner["cash"], r["cash"])
        self.assertNotIn("CHANNEL_PRODUCT", codes(partner))

    def test_scope_switch_keeps_old_facts_off_target(self):
        for name, value in (("channel", "branch"), ("bank", "A"), ("first", "partner")):
            form = filed()
            form["plan"][name] = value
            r = review(form)
            self.assertEqual(r["filing_match"], "OTHER_FILE")
            self.assertEqual(r["state"], "REVIEW_REQUIRED")
            self.assertEqual(r["facts"]["obligations"]["issuer"]["value"], 1200000)
            self.assertEqual(r["facts"]["obligations"]["for_target"],
                             dict(observed=1200000, submitted=None, issuer=None, issuer_visibility="UNKNOWN"))
            self.assertNotIn("SUBMITTED_DIFFERS", codes(r))

    def test_evidence_is_field_specific(self):
        form = filed()
        facts = review(form)["facts"]
        self.assertEqual(facts["income"]["for_target"], dict(
            observed=5000000, submitted=5050000, issuer=None, issuer_visibility="UNKNOWN"))
        self.assertEqual(facts["obligations"]["for_target"]["issuer"], 1200000)
        form["income"].update(visible=5090000, ack="general", ack_on="2026-06-11")
        self.assertIn("NO_FIELD_PROOF", codes(review(form)))
        self.assertIsNone(review(form)["facts"]["income"]["for_target"]["issuer"])
        form["income"].update(ack="field")
        confirmed = review(form)
        self.assertIn("ISSUER_DIFFERS", codes(confirmed))
        self.assertEqual(confirmed["cash"]["monthly_remaining_idr"], 0)
        form["income"].update(ack_on=None, proof="memory")
        r = review(form)
        self.assertIsNone(r["facts"]["income"]["for_target"]["submitted"])
        self.assertIsNone(r["facts"]["income"]["for_target"]["issuer"])
        self.assertIn("SUBMISSION_PROOF", codes(r))

    def test_uncertain_order_and_contradiction(self):
        form = filed()
        form["obligations"]["ack_on"] = "2026-06-09"
        result = review(form)
        self.assertIn("ACK_PRECEDES_FILING", codes(result))
        self.assertIsNone(result["facts"]["obligations"]["for_target"]["issuer"])
        form["filing"]["sent_on"] = None
        result = review(form)
        self.assertEqual(result["facts"]["income"]["observation_vs_filing"], "UNKNOWN")
        self.assertIn("SENT_DATE", codes(result))
        form["filing"]["sent_on"] = "2026-05-14"
        self.assertIn("LATER_OBSERVATION", codes(review(form)))
        form["filing"]["stage"] = "no"
        with self.assertRaisesRegex(Invalid, "CONFLICTING_FILING"):
            review(form)

    def test_unresolved_never_defaults_to_a_route_or_increase(self):
        form = first()
        form["plan"]["first"] = None
        self.assertIsNone(review(form)["target"]["route"])
        self.assertEqual(review(form)["state"], "ABSTAIN")
        form["plan"]["goal"] = "existing"
        self.assertIn("RELATION", codes(review(form)))
        form["plan"]["relation"] = "same"
        result = review(form)
        self.assertEqual(result["target"]["route"], "R4")
        self.assertIn("DURATION", codes(result))
        self.assertEqual(result["state"], "ABSTAIN")

    def test_reference_and_limit_are_distinct(self):
        form = first()
        form["plan"].update(goal="existing", relation="different")
        form["permanent"].update(observed=8000000, source="record", on="2026-05-20")
        form["temporary"].update(observed=12000000, source="record", on="2026-06-02")
        form["card"].update(balance=8300000, arrears=0, expires="2026-06-14",
                            history="documented", age=13, statement_on="2026-06-10")
        reference = review(form)
        self.assertEqual(reference["target"]["route"], "R3")
        self.assertIn("EXPIRED_FACILITY", codes(reference))
        self.assertEqual(reference["facility"]["balance_over_permanent_idr"], 300000)
        self.assertEqual(reference["facility"]["permanent_idr"], 8000000)
        for change in ("temporary", "permanent"):
            form["plan"].update(relation="same", increase=change)
            result = review(form)
            self.assertEqual(result["target"]["route"], "R4")
            self.assertEqual(result["target"]["product"], change)
            self.assertEqual(result["facility"], reference["facility"])
            self.assertIn("ABOVE_PERMANENT", codes(result))
        form["card"]["arrears"] = 9000000
        self.assertIn("ARREARS_CONFLICT", codes(review(form)))
        form["card"]["arrears"] = 1
        self.assertIn("ARREARS", codes(review(form)))

    def test_deposit_cannot_pay_the_bill(self):
        form = first()
        form["plan"]["goal"] = "secured"
        form["budget"].update(cash=4700000, spend=1000000)
        result = review(form)
        self.assertEqual(result["target"]["route"], "R5")
        self.assertIsNone(result["cash"]["funding_margin_idr"])
        self.assertIn("DEPOSIT_TERMS", codes(result))
        form["deposit"].update(pledge=4098000, terms="written", on="2026-06-01")
        r = review(form)
        self.assertEqual(r["cash"]["funding_margin_idr"], -398000)
        self.assertEqual(r["cash"]["monthly_remaining_idr"], 460000)
        self.assertEqual(r["state"], "WAIT_IMPROVE")

    def test_loan_uses_actual_fee_treatment_and_scope(self):
        form = loan()
        for mode, received, separate in (("DEDUCTED", 6799996, 0), ("PAID_SEPARATELY", 7000000, 200004)):
            form["quote"]["mode"] = mode
            r = review(form)
            self.assertEqual(r["target"]["route"], "R6")
            self.assertEqual(r["cash"]["received_idr"], received)
            self.assertEqual(r["cash"]["separate_fees_idr"], separate)
            self.assertEqual(r["cash"]["funding_margin_idr"], -4)
            self.assertEqual(r["cash"]["monthly_remaining_idr"], 1)
        form["budget"]["cash"] = None
        self.assertIn("SEPARATE_FEE", codes(review(form)))
        for k, value in (("until", "2026-06-14"), ("bank", "A"), ("fees", None),
                         ("fees", 7000001), ("basis", "estimate"), ("payment", 0)):
            changed = loan()
            changed["quote"][k] = value
            r = review(changed)
            self.assertIsNone(r["cash"]["funding_margin_idr"])
            self.assertIsNone(r["cash"]["monthly_remaining_idr"])
            self.assertEqual(r["state"], "REVIEW_REQUIRED")

    def test_margins_move_independently(self):
        form = first()
        for free in (0, 1459999, 1460000, 1460001, 10**15 - 1):
            for spend in (1, 1459999, 1460000, 1460001, 10**15 - 1):
                form["budget"].update(cash=free, spend=spend)
                r = review(form)
                self.assertEqual(r["cash"]["funding_margin_idr"], free - spend)
                self.assertEqual(r["cash"]["monthly_remaining_idr"], 1460000 - spend)
                self.assertEqual(r["state"], "WAIT_IMPROVE" if spend >= min(free, 1460000)
                                 else "PROCEED_WITH_ACTIONS")
                self.assertEqual((r["approval"], r["limit_estimate"], r["issuer_policy"]),
                                 ("ABSTAIN", "N_A_WITH_REASON", "UNKNOWN"))
        form["budget"].update(spend=1700000, cycle="once")
        r = review(form)
        self.assertEqual(r["cash"]["monthly_remaining_idr"], 1460000)
        self.assertEqual(r["cash"]["payment_month_remaining_idr"], -240000)
        self.assertIn("ONE_TIME_PRESSURE", codes(r))

    def test_unknown_is_not_zero_or_a_different_layer(self):
        for group, key in (("obligations", "observed"), ("income", "source"), ("budget", "costs"),
                           ("budget", "spend"), ("budget", "cycle")):
            form = filed()
            form[group][key] = None
            r = review(form)
            self.assertIsNone(r["cash"]["monthly_remaining_idr"])
            self.assertEqual(r["state"], "REVIEW_REQUIRED")
        form = first()
        form["budget"]["cash"] = None
        self.assertIsNone(review(form)["cash"]["funding_margin_idr"])
        form["budget"]["cash"] = 0
        self.assertEqual(review(form)["cash"]["funding_margin_idr"], -1460000)

    def test_invalid_sources_types_and_dates(self):
        for group, key, value in (
            ("income", "source", "MODEL_PROPOSED"), ("income", "proof", "KNOWN"),
            ("obligations", "ack", "APPLICANT_REPORTED"), ("budget", "on", "2026-06-16"),
            ("filing", "sent_on", "2026-02-29"), ("income", "ack_on", "2026-06-16"),
            ("income", "on", "2026-06-16"), ("plan", "as_of", None),
            ("plan", "goal", []), ("plan", "as_of", "20260615"),
            *(("income", "observed", x) for x in (True, "0", 2.7, -1, 10**15, float("nan"), {}))
        ):
            form = filed()
            form[group][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(Invalid):
                review(form)
        for raw in (b'{"a":1,"a":2}', b'NaN', b'1e880', b'\xff', b''):
            with self.assertRaises(ValueError):
                read_json(raw)


class PortableFile(unittest.TestCase):
    def test_single_edit_keeps_source_and_unrelated_values(self):
        form = filed()
        original = prepare(form)
        previous = deepcopy(original)
        last = original["versions"][-1]["digest"]
        result = correct(original, last, {"income.submitted": 5000000})
        expected = deepcopy(form)
        expected["income"]["submitted"] = 5000000
        self.assertEqual(result["versions"][-1]["draft"], expected)
        self.assertEqual(result["versions"][-1]["previous"], last)
        self.assertEqual(result["versions"][0], previous["versions"][0])
        self.assertEqual(result["changes"], [{"field": "income.submitted", "before": 5050000, "after": 5000000}])
        self.assertEqual(original, previous)
        self.assertEqual(original["result"]["cash"], result["result"]["cash"])
        self.assertIn("SUBMITTED_DIFFERS", codes(original["result"]))
        self.assertNotIn("SUBMITTED_DIFFERS", codes(result["result"]))
        self.assertIsNone(result["result"]["facts"]["income"]["for_target"]["issuer"])
        loaded = reopen(read_json(json.dumps(result).encode()))
        self.assertEqual(loaded, result)
        self.assertEqual(prepare(expected, loaded, loaded["versions"][-1]["digest"]), loaded)
        with self.assertRaisesRegex(Invalid, "STALE_REVISION"):
            correct(loaded, last, {"budget.cash": 2000000})

    def test_bad_file_never_becomes_a_result(self):
        a = prepare(filed())
        b = correct(a, a["versions"][0]["digest"], {"plan.choice": "wait"})
        for mutate in (
            lambda s: s["versions"][0]["draft"]["income"].update(source="self"),
            lambda s: s["versions"][1].update(previous=None),
            lambda s: s["result"].update(approval="approved"),
            lambda s: s["changes"].clear(),
            lambda s: s["result"]["cash"].update(monthly_remaining_idr=False),
            lambda s: s["versions"].reverse(),
            lambda s: s["versions"][0]["draft"]["plan"].update(name="unwanted"),
            lambda s: s.update(format="legacy-file"),
            lambda s: s.update(versions=[]),
        ):
            bad = deepcopy(b)
            mutate(bad)
            with self.assertRaises(Invalid):
                reopen(bad)
        self.assertEqual(reopen(b), b)

    def test_explicit_revision_and_limits(self):
        current = prepare(first())
        for i in range(MAX_VERSIONS - 1):
            current = correct(current, current["versions"][-1]["digest"], {"budget.cash": i})
        current = reopen(read_json(json.dumps(current, indent=2).encode()))
        with self.assertRaisesRegex(Invalid, "HISTORY_FULL"):
            correct(current, current["versions"][-1]["digest"], {"budget.cash": 10000})
        for edits in ({}, {"raw": "unexpected"}, {"income.as_of": 1500000}, {"budget.cash": -7}):
            with self.assertRaises(Invalid):
                correct(current, current["versions"][-1]["digest"], edits)
        with self.assertRaisesRegex(Invalid, "STALE_REVISION"):
            prepare(first(), expected="stale")
        self.assertEqual(len(current["versions"]), MAX_VERSIONS)

    def test_applicant_choice_is_distinct_from_an_assessment(self):
        form = filed()
        prior = review(form)
        for choice in ("wait", "prepare", "alternative", "clarify"):
            form["plan"]["choice"] = choice
            result = review(form)
            self.assertEqual(prior["cash"], result["cash"])
            self.assertEqual(result["state"], "REVIEW_REQUIRED")
            self.assertEqual(result["target"]["choice"], choice)
            self.assertTrue(result["chosen_step"])
        self.assertIn("penghasilan", prior["ask"])
        form["income"]["submitted"] = 5000000
        self.assertNotEqual(review(form)["ask"], prior["ask"])

    def test_cannot_reassign_existing_proof_in_a_revision(self):
        sheet = prepare(filed())
        original = sheet["versions"][0]["digest"]
        switched = correct(sheet, original, {"plan.first": "partner", "plan.channel": "partner"})
        self.assertEqual(switched["result"]["filing_match"], "OTHER_FILE")
        with self.assertRaisesRegex(Invalid, "FILING_CHANGED"):
            correct(switched, switched["versions"][-1]["digest"],
                    {"filing.product": "partner", "filing.channel": "partner"})
        self.assertEqual(reopen(switched), switched)


class EvidenceBoundaries(unittest.TestCase):
    def test_undated_available_cash_cannot_establish_positive_preparation(self):
        form = first()
        form["budget"].update(cash=1900000, spend=1000000)
        baseline = review(form)
        self.assertEqual(baseline["state"], "PROCEED_WITH_ACTIONS")
        self.assertEqual(baseline["facts"]["income"]["submitted"]["status"], "NOT_SENT")
        for on, code in ((None, "CASH_UNDATED"), ("2026-06-13", "CASH_RECHECK")):
            form["budget"].update(on=on, cash=1900000)
            pending = review(form)
            self.assertEqual(pending["state"], "REVIEW_REQUIRED")
            self.assertEqual(pending["cash"], baseline["cash"])
            self.assertIn(code, codes(pending))
            form["budget"]["cash"] = 900000
            self.assertEqual(review(form)["state"], "WAIT_IMPROVE")

    def test_uncorroborated_observation_and_same_day(self):
        form = filed()
        form["budget"].update(cash=1700000, spend=1300000)
        form["income"].update(submitted=5000000, source="self")
        form["obligations"].update(ack_on="2026-06-10", on="2026-06-10")
        r = review(form)
        self.assertEqual(r["state"], "REVIEW_REQUIRED")
        self.assertEqual(r["facts"]["income"]["observed"]["status"], "SELF_REPORTED")
        self.assertEqual(r["facts"]["obligations"]["observation_vs_filing"], "SAME_DAY")
        self.assertIn("ACK_SAME_DAY", codes(r))
        self.assertIn("SELF_REPORT", codes(r))

    def test_expired_and_other_issuer_remain_separate_problems(self):
        form = loan()
        form["quote"].update(bank="C", until="2026-06-14")
        r = review(form)
        self.assertTrue({"QUOTE_ISSUER", "QUOTE_EXPIRED"} <= codes(r))
        self.assertIsNone(r["cash"]["funding_margin_idr"])

    def test_separate_facility_proofs_cannot_modify_household_cash(self):
        form = filed()
        form["plan"].update(goal="existing", relation="same", increase="permanent")
        form["filing"]["product"] = "permanent"
        form["permanent"].update(observed=7000000, on="2026-06-01", source="record", submitted=10500000,
                                 proof="copy", visible=7000000, ack="field", ack_on="2026-06-11")
        form["temporary"].update(observed=10500000, on="2026-06-03", source="record")
        form["card"].update(balance=7500000, arrears=0, age=24, history="documented",
                            statement_on="2026-06-02", expires="2026-07-02")
        r = review(form)
        self.assertEqual(r["facility"]["balance_over_permanent_idr"], 500000)
        self.assertIn("ISSUER_DIFFERS", codes(r))
        self.assertIsNone(r["facts"]["temporary"]["for_target"]["issuer"])
        form["permanent"]["submitted"] = 7000000
        fixed = review(form)
        self.assertNotIn("ISSUER_DIFFERS", codes(fixed))
        self.assertEqual(r["facility"], fixed["facility"])
        self.assertEqual(r["cash"], fixed["cash"])

    def test_dated_sources_are_bound_to_their_fact(self):
        form = filed()
        form["income"]["source"] = "pay_record"
        form["obligations"]["source"] = "bills"
        original = prepare(form)
        revised = correct(original, original["versions"][-1]["digest"], {"income.submitted": 5000000})
        for fact in ("income", "obligations"):
            self.assertEqual(revised["result"]["facts"][fact]["observed"],
                             original["result"]["facts"][fact]["observed"])
            self.assertEqual(revised["result"]["facts"][fact]["observed"]["source"], form[fact]["source"])
        form["obligations"]["source"] = "pay_record"
        with self.assertRaisesRegex(Invalid, "BAD_OPTION"):
            review(form)
