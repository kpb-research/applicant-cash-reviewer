"""Read each evidence layer independently. The app verifies no documents."""
from .cash import rupiah
from .fields import FACTS


def layer(value=None, source=None, on=None, status="UNKNOWN"):
    return {"value": value, "source": source, "on": on, "status": status}


def compare(key, fact, filing, scope, flag):
    title = FACTS[key]
    seen = layer(fact["observed"], fact["source"], fact["on"])
    sent = layer(fact["submitted"], fact["proof"], filing["sent_on"])
    issuer = layer(fact["visible"], fact["ack"], fact["ack_on"])
    required = key != "temporary"
    timing = "UNKNOWN"
    if seen["value"] is not None and seen["source"]:
        seen["status"] = "SELF_REPORTED" if fact["source"] == "self" else "DOCUMENTED"
        if not fact["on"]:
            flag("OBSERVED_DATE", f"{key}.on", f"{title} — cek tanggal pengamatan. Urutannya belum pasti.")
        if fact["source"] == "self":
            flag("SELF_REPORT", f"{key}.source", f"{title} — cocokkan ingatan dengan dokumen.", "verify")
    elif required or seen["value"] is not None or seen["source"] or seen["on"]:
        flag("OBSERVATION", f"{key}.observed", f"{title} — periksa angka dan sumber pengamatan. Kosong bukan nol.")

    # Retain the applicant's raw readings even when they cannot substantiate a claim.
    if scope == "NOT_SENT":
        sent["status"] = "NOT_SENT"
    elif fact["submitted"] is not None and fact["proof"] == "copy" and filing["stage"] == "sent":
        sent["status"] = "COPY_OF_SUBMISSION"
    elif fact["submitted"] is not None or fact["proof"] or (
        scope == "MATCHED" and key in ("income", "obligations")
    ):
        flag("SUBMISSION_PROOF", f"{key}.proof",
             f"{title} — cocokkan dengan salinan yang dikirim. Ingatan saja belum membuktikan angka terkirim.")

    if filing["sent_on"] and fact["on"] and filing["stage"] == "sent":
        if fact["on"] > filing["sent_on"]:
            timing = "AFTER"
            flag("LATER_OBSERVATION", f"{key}.on",
                 f"{title} — catatan lebih baru dari pengiriman. Jangan anggap perubahan ikut terkirim.", "note")
        else:
            timing = "SAME_DAY" if fact["on"] == filing["sent_on"] else "BEFORE"

    if fact["visible"] is not None or fact["ack"] or fact["ack_on"]:
        if fact["ack_on"] and filing["sent_on"] and fact["ack_on"] < filing["sent_on"]:
            flag("ACK_PRECEDES_FILING", f"{key}.ack_on",
                 f"{title} — konfirmasi mendahului pengiriman. Periksa berkas dan tanggal yang dirujuk.")
        elif (fact["visible"] is not None and fact["ack"] == "field" and fact["ack_on"]
              and filing["sent_on"] and filing["stage"] == "sent"):
            issuer["status"] = "FIELD_ACKNOWLEDGED"
            if fact["ack_on"] == filing["sent_on"]:
                flag("ACK_SAME_DAY", f"{key}.ack_on",
                     f"{title} — konfirmasi dan pengiriman bertanggal sama. Urutan dalam hari belum diketahui.", "note")
        else:
            flag("NO_FIELD_PROOF", f"{key}.ack",
                 f"{title} — minta konfirmasi bertanggal untuk angka ini. Tanda terima umum tidak cukup.")

    # A statement about the original file is never evidence for a different product.
    observed = seen["value"] if seen["status"] != "UNKNOWN" else None
    submitted = sent["value"] if scope == "MATCHED" and sent["status"] != "UNKNOWN" else None
    visible = issuer["value"] if scope == "MATCHED" and issuer["status"] != "UNKNOWN" else None
    if observed is not None and submitted is not None and observed != submitted:
        flag("SUBMITTED_DIFFERS", f"{key}.submitted",
             f"{title} di catatan {rupiah(observed)}, di salinan {rupiah(submitted)}. "
             "Bandingkan sumber dan periode. Koreksi salah baca di sini. "
             "Bila formulir memang berbeda, tanyakan prosedur koreksi lewat kanal resmi dan simpan buktinya.")
    if visible is not None and any(value is not None and visible != value for value in (observed, submitted)):
        flag("ISSUER_DIFFERS", f"{key}.visible",
             f"{title} — angka yang dikonfirmasi berbeda. Klarifikasi tanggal dan nilai kepada penerbit.")
    return {
        "observed": seen, "submitted": sent, "issuer": issuer, "observation_vs_filing": timing,
        "for_target": {"observed": observed, "submitted": submitted, "issuer": visible,
                       "issuer_visibility": "FIELD_ACKNOWLEDGED" if visible is not None else "UNKNOWN"},
    }


def existing_card(draft, facts, flag):
    card = draft["card"]
    permanent = facts["permanent"]["for_target"]["observed"]
    temporary = facts["temporary"]["for_target"]["observed"]
    balance, arrears = card["balance"], card["arrears"]
    end, day = card["expires"], draft["plan"]["as_of"]
    if not card["statement_on"] or card["age"] is None or card["history"] != "documented":
        flag("CARD_HISTORY", "card.statement_on", "Lengkapi tanggal tagihan, usia kartu dan bukti riwayat pembayaran.")
    if balance is None or arrears is None:
        flag("CARD_DEBT", "card.arrears", "Bedakan total terutang dan tunggakan. Isi nol hanya jika terkonfirmasi.")
    elif arrears > balance:
        flag("ARREARS_CONFLICT", "card.arrears", "Tunggakan melebihi total terutang. Periksa periode dan cakupannya.")
    elif arrears > 0:
        flag("ARREARS", "card.arrears", "Dahulukan penyelesaian tunggakan yang sudah ada.", "wait")
    if temporary is not None and not end:
        flag("FACILITY_END", "card.expires", "Periksa tanggal akhir fasilitas sementara. Jangan asumsikan masih aktif.")
    if end and temporary is None:
        flag("FACILITY_AMOUNT", "temporary.observed", "Cek nilai fasilitas sementara yang memiliki tanggal akhir ini.")
    if temporary is not None and end and end < day:
        flag("EXPIRED_FACILITY", "card.expires", "Fasilitas sementara sudah berakhir. Konfirmasi limit yang berlaku.")
    elif temporary is not None and end and draft["plan"]["when"] and end < draft["plan"]["when"]:
        flag("ENDS_BEFORE_NEED", "card.expires",
             "Limit sementara berakhir sebelum kebutuhan. Periksa kembali fasilitas permanen.")
    if balance is not None and permanent is not None and balance > permanent:
        flag("ABOVE_PERMANENT", "card.balance",
             "Total terutang melebihi limit permanen yang dicatat. Tinjau pelunasan sebelum fasilitas berubah.", "wait")
    return {"permanent_idr": permanent, "temporary_total_idr": temporary, "temporary_end": end,
            "balance_idr": balance, "arrears_idr": arrears,
            "balance_over_permanent_idr": None if balance is None or permanent is None
            else max(0, balance - permanent)}
