"""A compact allowlist shared by the form, editable JSON and all imports."""
from datetime import date

from p2slice.wire import Invalid

BANKS = {"A": "Bank A", "B": "Bank B", "C": "Bank C"}
CHANNELS = {"branch": "Kantor bank", "digital": "Aplikasi / web bank",
            "partner": "Mitra / marketplace", "other": "Kanal lain"}
PRODUCTS = {
    "plain": "Kartu pertama biasa", "partner": "Kartu pertama co-brand",
    "reference": "Kartu acuan ke penerbit lain", "temporary": "Kenaikan sementara",
    "permanent": "Kenaikan permanen", "secured": "Kartu dengan jaminan deposito",
    "loan": "KTA tanpa agunan",
}
ROUTES = {"plain": "R2", "partner": "R1", "reference": "R3", "temporary": "R4",
          "permanent": "R4", "secured": "R5", "loan": "R6"}
FACTS = {"income": "Penghasilan bersih", "obligations": "Kewajiban bulanan",
         "permanent": "Limit permanen saat ini", "temporary": "Limit sementara (total)"}
DOCUMENTS = {
    "income": {"pay_record": "Catatan penghasilan"},
    "obligations": {"bills": "Rekap tagihan"},
    "permanent": {"facility": "Surat fasilitas", "statement": "Tagihan kartu"},
    "temporary": {"facility": "Surat fasilitas", "statement": "Tagihan kartu"},
}
PROOF = {"copy": "Salinan terkirim", "memory": "Hanya ingatan"}
ACK = {"field": "Konfirmasi angka", "general": "Resi umum / dugaan"}
CHOICES = {"clarify": "Minta penjelasan", "wait": "Tunggu dan perbaiki",
           "alternative": "Bandingkan alternatif", "prepare": "Siapkan dokumen"}


def fact_fields(key):
    sources = {**DOCUMENTS[key], "record": "Catatan saya", "self": "Ingatan saya"}
    return {
        "observed": ("Yang saya lihat", "money"), "source": ("Dasar pengamatan", sources),
        "on": ("Tanggal pengamatan", "date"),
        "submitted": ("Yang saya laporkan", "money"), "proof": ("Bukti pengiriman angka", PROOF),
        "visible": ("Angka menurut penerbit", "money"), "ack": ("Dasar konfirmasi", ACK),
        "ack_on": ("Tanggal konfirmasi", "date"),
    }


# Each entry defines a label and either a type or a closed set of options.
# None always means unknown. There are deliberately no unconstrained text fields.
FIELDS = {
    "plan": {
        "as_of": ("Tanggal penilaian (wajib)", "date"),
        "goal": ("Apa yang ingin saya siapkan?", {
            "first": "Kartu kredit pertama", "existing": "Saya sudah punya kartu",
            "secured": "Kartu dengan jaminan deposito", "loan": "Pinjaman tanpa agunan (KTA)"}),
        "first": ("Jenis kartu pertama", {"plain": PRODUCTS["plain"], "partner": PRODUCTS["partner"]}),
        "relation": ("Penerbit tujuan", {"same": "Sama, ubah limit kartu ini",
                                         "different": "Berbeda, gunakan kartu acuan"}),
        "increase": ("Jenis kenaikan", {"temporary": "Sementara", "permanent": "Permanen"}),
        "bank": ("Kode bank tujuan (rekaan)", BANKS),
        "channel": ("Kanal yang dipilih", CHANNELS),
        "use": ("Tujuan penggunaan", {"daily": "Belanja rutin", "online": "Belanja marketplace",
                                      "single": "Kebutuhan sekali", "other": "Kebutuhan lain"}),
        "when": ("Tanggal kebutuhan", "date"),
        "choice": ("Langkah yang saya pilih", CHOICES),
    },
    "budget": {
        "costs": ("Biaya hidup dan cadangan bulanan", "money"),
        "cash": ("Dana bebas saat ini, sebelum jaminan baru", "money"),
        "on": ("Tanggal catatan dana bebas", "date"),
        "spend": ("Belanja baru yang akan dilunasi penuh", "money"),
        "cycle": ("Frekuensi belanja baru", {"monthly": "Setiap bulan", "once": "Sekali saja"}),
    },
    "filing": {
        "stage": ("Sudah mengirim permohonan?", {"no": "Belum dikirim", "sent": "Sudah dikirim"}),
        "product": ("Produk pada berkas", PRODUCTS), "bank": ("Kode bank pada berkas", BANKS),
        "channel": ("Kanal pengiriman sebenarnya", CHANNELS),
        "sent_on": ("Tanggal pengiriman", "date"),
    },
    **{key: fact_fields(key) for key in FACTS},
    "card": {
        "statement_on": ("Tanggal tagihan acuan", "date"),
        "age": ("Usia kartu dalam bulan", "months"),
        "history": ("Riwayat pembayaran", {"documented": "Ada catatan pembayaran", "unclear": "Belum jelas"}),
        "balance": ("Total terutang", "money"), "arrears": ("Bagian yang menunggak", "money"),
        "expires": ("Akhir limit sementara saat ini", "date"),
    },
    "deposit": {
        "pledge": ("Dana yang akan diblokir", "money"),
        "terms": ("Ketersediaan, biaya dan syarat pelepasan", {
            "written": "Ada ketentuan tertulis", "unverified": "Belum terverifikasi"}),
        "on": ("Tanggal dokumen jaminan", "date"),
    },
    "quote": {
        "bank": ("Kode bank penawaran", BANKS), "on": ("Tanggal penawaran", "date"),
        "until": ("Berlaku sampai", "date"),
        "basis": ("Sumber penawaran", {"document": "Dokumen KTA", "estimate": "Perkiraan saya"}),
        "need": ("Dana bersih yang dibutuhkan", "money"),
        "principal": ("Pokok pinjaman", "money"), "fees": ("Biaya di muka", "money"),
        "mode": ("Cara membayar biaya", {"DEDUCTED": "Dipotong di awal",
                                            "PAID_SEPARATELY": "Dibayar terpisah"}),
        "payment": ("Angsuran bulanan tercantum", "money"), "months": ("Tenor dalam bulan", "months"),
    },
}


def blank():
    return {group: dict.fromkeys(fields) for group, fields in FIELDS.items()}


def exact(value, keys, path):
    if type(value) is not dict or set(value) != set(keys):
        raise Invalid("BAD_SHAPE", path, "Struktur lembar tidak sesuai. Gunakan format asli.")


def valid_day(value):
    try:
        return type(value) is str and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def validate(draft):
    exact(draft, FIELDS, "draft")
    for group, fields in FIELDS.items():
        exact(draft[group], fields, group)
        for key, (label, kind) in fields.items():
            value = draft[group][key]
            if value is None:
                continue
            path = f"{group}.{key}"
            if isinstance(kind, dict):
                if type(value) is not str or value not in kind:
                    raise Invalid("BAD_OPTION", path, f"{label} harus sesuai pilihan yang tersedia.")
            elif kind == "date":
                if not valid_day(value):
                    raise Invalid("BAD_DATE", path, f"Periksa tanggal untuk {label.lower()}.")
            else:
                limit = 10**15 if kind == "money" else 10**6
                if type(value) is not int or not 0 <= value < limit:
                    raise Invalid("BAD_AMOUNT", path, f"{label} harus bilangan bulat 0–{limit - 1:,}.")
    day = draft["plan"]["as_of"]
    if not day:
        raise Invalid("MISSING_AS_OF", "plan.as_of", "Isi tanggal penilaian. Tanggal ini tidak ditebak.")
    # A future expiry or intended use is legitimate. A future observation is not.
    for group, fields in draft.items():
        for name, value in fields.items():
            if name in ("on", "ack_on", "sent_on", "statement_on") and value and value > day:
                raise Invalid("FUTURE_SOURCE", f"{group}.{name}",
                              "Tanggal bukti melewati tanggal penilaian. Periksa sumbernya.")
    filing = draft["filing"]
    if filing["stage"] == "no":
        if any(value for key, value in filing.items() if key != "stage") or any(
            draft[field][name] is not None for field in FACTS
            for name in ("submitted", "proof", "visible", "ack", "ack_on")
        ):
            raise Invalid("CONFLICTING_FILING", "filing.stage",
                          "Status belum dikirim bertentangan dengan bukti berkas. Periksa catatan.")
