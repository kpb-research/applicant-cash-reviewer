"""Derive purpose from the applicant's choices, never from a spend category."""
from .fields import CHANNELS, FACTS, PRODUCTS, ROUTES

QUESTIONS = {
    "plain": "Apa yang perlu saya periksa untuk kartu pertama langsung di bank?",
    "partner": "Apa peran mitra dan bank dalam pengajuan kartu pertama saya?",
    "reference": "Apa yang bisa saya tunjukkan dari kartu acuan kepada penerbit lain?",
    "temporary": "Bagaimana saya menutup kebutuhan sesaat sebelum limit kembali?",
    "permanent": "Bagaimana saya memeriksa kebutuhan berulang pada kartu yang sama?",
    "secured": "Berapa dana yang masih bebas setelah deposito diblokir?",
    "loan": "Apakah pencairan bersih cukup dan angsuran muat di anggaran saya?",
}
# These are checks the applicant controls, never issuer requirements.
ACTIONS = {
    "plain": "Cocokkan nama kartu biasa, iuran dan tanggal jatuh tempo langsung di kanal resmi bank. "
             "Belanja di marketplace tidak menjadikannya co-brand. Jalur ini tidak memakai kartu acuan.",
    "partner": "Cocokkan nama produk co-brand, biaya, pihak yang menerima dokumen dan "
               "bukti yang diteruskan mitra ke bank. Bukti dari mitra belum memastikan isi yang dilihat bank.",
    "reference": "Siapkan tagihan bertanggal, usia kartu, fasilitas dan riwayat pembayaran. "
                 "Tanyakan ke penerbit lain apakah dan bagaimana kartu acuan dipakai.",
    "temporary": "Konfirmasi tanggal mulai, akhir, biaya dan limit setelah masa sementara. "
                 "Bandingkan tagihan yang masih ada dengan fasilitas permanen sebelum menambah belanja.",
    "permanent": "Pisahkan kebutuhan berulang dari fasilitas sementara. Minta konfirmasi "
                 "perubahan permanen secara terpisah dan cek kemampuan melunasi tiap bulan.",
    "secured": "Cek ketersediaan produk, besaran blokir, biaya dan syarat pelepasan tertulis. "
               "Dana yang dijaminkan tidak tersedia untuk melunasi tagihan.",
    "loan": "Cocokkan pencairan, potongan, biaya terpisah, tenor dan jadwal angsuran dengan penawaran tertulis.",
}
ALTERNATIVES = {
    "plain": "Bandingkan biaya kartu biasa dengan co-brand bila manfaat mitra memang terpakai.",
    "partner": "Bandingkan dengan kartu biasa langsung di bank tanpa syarat manfaat mitra.",
    "reference": "Tanyakan jalur lain tanpa kartu acuan jika riwayatnya belum jelas.",
    "temporary": "Pertimbangkan menunda belanja sampai tagihan turun atau membayar tanpa tambahan limit.",
    "permanent": "Untuk kebutuhan sekali saja, bandingkan dengan menunda atau opsi sementara yang jelas akhirnya.",
    "secured": "Bandingkan dengan menunggu sambil menjaga dana tetap cair.",
    "loan": "Bandingkan kebutuhan yang lebih kecil atau jadwal lain dengan penawaran tertulis baru.",
}


def identify(plan, flag):
    goal = plan["goal"]
    product = None
    route = None
    if goal == "first":
        product = plan["first"]
        if not product:
            flag("FIRST_KIND", "plan.first", "Cek nama produk. Kartu biasa atau co-brand?")
    elif goal == "existing":
        if plan["relation"] == "different":
            product = "reference"
        elif plan["relation"] == "same":
            route = "R4"
            product = plan["increase"]
            if not product:
                flag("DURATION", "plan.increase", "Pastikan apakah kenaikan sementara atau permanen.")
        else:
            flag("RELATION", "plan.relation", "Cek apakah tujuannya penerbit yang sama atau berbeda.")
    elif goal:
        product = goal
    else:
        flag("GOAL", "plan.goal", "Pilih tujuan sebelum membandingkan.")
    route = ROUTES.get(product, route)
    channel = plan["channel"]
    if channel in (None, "other"):
        flag("CHANNEL", "plan.channel", "Pastikan kanal resmi dan pihak penerima dokumen.")
    if not plan["bank"]:
        flag("ISSUER", "plan.bank", "Tandai bank tujuan dengan kode rekaan agar berkas tidak tertukar.")
    if product == "plain" and channel == "partner":
        flag("CHANNEL_PRODUCT", "plan.channel",
             "Cek apakah mitra hanya perantara atau produknya co-brand. Jangan ubah jenis kartu dari kanal saja.")
    if plan["when"] and plan["when"] < plan["as_of"]:
        flag("PAST_NEED", "plan.when", "Tanggal kebutuhan sudah lewat. Cek apakah kebutuhan masih ada.")
    return {
        "route": route, "product": product, "label": PRODUCTS.get(product, "Tujuan perlu diperjelas"),
        "question": QUESTIONS.get(product, "Permintaan mana yang ingin saya siapkan?"),
        "bank": plan["bank"], "channel": channel, "channel_label": CHANNELS.get(channel, "Belum diketahui"),
        "as_of": plan["as_of"], "when": plan["when"], "use": plan["use"],
        "action": ACTIONS.get(product, "Cek produk, penerbit dan jenis permintaan pada formulir."),
        "alternative": ALTERNATIVES.get(product, "Tunda sampai jenis permintaan jelas."),
        "choice": plan["choice"],
    }


def match_filing(target, filing, flag):
    if filing["stage"] == "no":
        return "NOT_SENT"
    if filing["stage"] is None:
        flag("STAGE", "filing.stage", "Cek apakah berkas benar-benar terkirim. Jangan kirim ulang tanpa kepastian.")
        return "UNKNOWN"
    flag("NO_DUPLICATE", "filing.stage",
         "Simpan bukti pengiriman. Periksa status lewat kanal resmi sebelum membuat permohonan lain.", "note")
    if not filing["sent_on"]:
        flag("SENT_DATE", "filing.sent_on", "Tanggal kirim belum jelas. Urutan kejadian belum bisa dipastikan.")
    for name in ("product", "bank", "channel"):
        if filing[name] and target[name] and filing[name] != target[name]:
            flag("OTHER_FILE", f"filing.{name}",
                 "Berkas berasal dari tujuan atau kanal lain. Pertahankan catatan asal dan periksa berkas tujuan ini.")
            return "OTHER_FILE"
    if not all(filing[name] and target[name] for name in ("product", "bank", "channel")) or filing["channel"] == "other":
        flag("FILE_SCOPE", "filing.product", "Cocokkan produk, bank dan kanal pengiriman dengan tujuan ini.")
        return "UNKNOWN"
    return "MATCHED"


def question_for_channel(target, scope, checks):
    """A conversation starter. The tool sends nothing."""
    if scope == "OTHER_FILE":
        return "Kanal mana yang menangani produk ini, dan bagaimana saya memastikan berkasnya terpisah?"
    if scope == "MATCHED":
        for issue in checks:
            if issue["code"] in ("SUBMITTED_DIFFERS", "ISSUER_DIFFERS"):
                key = issue["field"].split(".")[0]
                return (f"Bisakah saya memeriksa angka {FACTS[key].lower()} dan periode yang tercatat? "
                        "Bila perlu koreksi, bagaimana caranya tanpa mengirim permohonan kedua?")
        if target["route"] in ("R1", "R2"):
            return ("Bagaimana saya memeriksa status berkas ini dan memastikan angka penghasilan serta "
                    "kewajiban mana yang diterima bank tanpa mengirim ulang?")
    return {
        "plain": "Untuk kartu pertama biasa, bukti penghasilan apa yang bisa saya gunakan dan "
                 "bagaimana cara mengecek iuran serta jadwal pelunasan penuh?",
        "partner": "Bagian mana yang ditangani mitra, dan bagaimana saya bisa mengecek apa yang diterima bank?",
        "reference": "Apakah kartu acuan saya relevan, dan periode tagihan mana yang perlu saya siapkan?",
        "temporary": "Kapan kenaikan berakhir dan limit apa yang berlaku kembali saat itu?",
        "permanent": "Bagaimana saya memastikan perubahan ini permanen dan terpisah dari kenaikan sementara?",
        "secured": "Berapa dana yang diblokir, kapan bisa dilepas, dan biaya apa yang tetap berjalan?",
        "loan": "Berapa pencairan bersih, biaya yang dibayar terpisah dan jadwal pembayaran tertulis?",
    }.get(target["product"], "Produk dan kanal resmi mana yang sesuai dengan tujuan ini?")
