"""Optional fictional form. The reviewer has no dependency on these values."""
from .fields import blank


def example():
    form = blank()
    form["plan"].update(as_of="2026-12-12", goal="first", first="plain", bank="A",
                        channel="branch", use="online", when="2027-01-09")
    form["budget"].update(costs=4600000, cash=1075000, on="2026-12-12", spend=1200000, cycle="monthly")
    form["filing"].update(stage="sent", product="plain", bank="A", channel="branch", sent_on="2026-12-09")
    form["income"].update(observed=7820000, on="2026-12-06", source="pay_record",
                          submitted=7280000, proof="copy")
    form["obligations"].update(observed=980000, on="2026-12-07", source="bills",
                               submitted=980000, proof="copy", visible=980000,
                               ack="field", ack_on="2026-12-11")
    return form
