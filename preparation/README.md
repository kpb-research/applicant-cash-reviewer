# Applicant worksheet

This local, synthetic tool helps someone decide what to check, what to change and when to wait. It uses the same Python review for the Indonesian browser and the command line. No bank service, model call, scoring, application submission or credential is involved. Use only synthetic facts. The output is a preparation record, never a lender response.

## Choose a request

Run `python3 -B -m preparation serve` from the repository root using Python 3.10 or newer. Open http://127.0.0.1:8767. The browser starts blank. **Coba contoh kartu pertama** loads an optional fictional case. **Lembar baru** starts another file. **Buka lembar** checks a downloaded JSON file and reopens its latest editable revision.

| Applicant question | What to select in Tujuan | What the worksheet checks |
|---|---|---|
| R2. My first ordinary bank card | Kartu kredit pertama → Kartu pertama biasa | Compare the direct channel, copy of the form and personal records. Shopping on a marketplace does not determine the product. |
| R1. My first co-branded card | Kartu kredit pertama → Kartu pertama co-brand | Check the roles of the partner and the bank. A partner receipt alone cannot establish the bank's view. |
| R3. A reference card at another issuer | Saya sudah punya kartu → Berbeda | Check a dated statement, card age, payment history, outstanding balance and arrears. The other issuer's preferences are unknown. |
| R4. A higher limit on this card | Saya sudah punya kartu → Sama → Sementara or Permanen | Compare the recorded permanent line and temporary total without adding them. Check the end date, remaining debt and risk of reversion. An unknown duration stays unresolved. |
| R5. A deposit-secured card | Kartu dengan jaminan deposito | Verify availability, amount blocked and release terms. Deduct the new pledge once from liquid funds. |
| R6. An unsecured loan | Pinjaman tanpa agunan (KTA) | Check a dated offer, issuer, net proceeds, separate fees, tenor, payment and monthly balance. |

Enter an explicit assessment date. Use a fictional bank code consistently. Under **Anggaran**, enter whole rupiah without separators. Under **Bukti**, distinguish the actual filing from the intended product and channel. **Fasilitas** appears for existing cards, deposits or a loan. Use **Periksa lembar** to see the result. A blank monetary input is unknown. Enter zero only when established.

**Periksa isian** jumps to the relevant field. Read the original before correcting a transcription. If the actual form differs, keep it accurate and use the suggested question with the official channel. The tool makes no contact. Choose your own next step under **Keputusan saya**. The choice is recorded separately from the checks.

## Interpret the result

* `REVIEW_REQUIRED` asks for evidence or clarification, including when a favorable balance depends on an undated cash record. `WAIT_IMPROVE` marks a shortfall, zero cushion or an outstanding problem. A discrepancy can take precedence over a shortfall. Both reasons remain visible.
* `ABSTAIN` means the request is unresolved. `PROCEED_WITH_ACTIONS` means continue preparing, subject to the listed checks. It never signals approval. Invalid data produces `INVALID_RUN` without a worksheet.
* `facts` keeps the recorded value, source, date and status at each layer. `for_target` contains only the usable values for this request. A missing submitted amount cannot be filled from an observed amount. A memory of submission and a generic receipt do not prove the corresponding field.
* A field-specific acknowledgement reported for the same filing can support that field only. The worksheet checks the stated bank, product, channel and dates. Same-day order is uncertain. A confirmation before submission cannot establish visibility for that filing. Marking a source does not independently authenticate it. Unknowns stay unknown.
* Switching the intended product keeps the old evidence with its original file. Changes cannot silently move existing proof to a different filing. Use a fresh worksheet for a different filing. The user controls whether to clarify, wait, improve inputs or compare an alternative.
* The assessment date is the supplied local scenario date. Opening a file later reproduces that dated review. Update the date and supporting facts to review a new day. No clock, application date, reporting lag, eligibility rule or future income is inferred.

## Compare money without double counting

Monthly room before the new payment is observed net income less existing obligations and combined living costs including reserves. Reported and issuer-visible values never replace missing observed cash inputs.

For cards, the funding margin is current free cash less any new blocked deposit and the planned full repayment. Keep free cash outside committed costs and reserves. Include known costs in the repayment, and exclude this same spend from living costs. The monthly margin deducts the new recurring repayment once. A one-off purchase affects only the payment month, which is shown separately. Neither a credit line nor a future salary increases liquid cash. This exercise does not model carried balances, rates, a minimum payment or unprovided fees.

For KTA, the worksheet calls the unchanged public scope and loan functions. It separates the amount actually received from fees due separately. Net funding margin equals principal less fees and cash need. The monthly margin subtracts combined household costs from income after existing commitments and the quoted payment. The original reviewer reports its gap in the opposite direction, need less net. The worksheet uses a positive sign for money left on both axes. The two balances must never be added.

## Edit through the CLI

From the repository root in a POSIX shell, use new output filenames to keep the originals.

```sh
python3 -B -m preparation blank > blank.json
python3 -B -m preparation example > demo-input.json
python3 -B -m preparation review demo-input.json > demo-first.json
python3 -B -m preparation open demo-first.json > demo-checked.json
head_digest=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["versions"][-1]["digest"])' < demo-checked.json)
python3 -B -m preparation correct demo-first.json --expect "$head_digest" \
  --set '{"income.submitted":7820000}' > demo-corrected.json
python3 -B -m preparation open demo-corrected.json
```

The CLI accepts `-` for standard input. Edit a blank input with the keys and allowed choices in [fields.py](fields.py) or use the browser. `review` consumes an editable input. `open` and `correct` consume a complete worksheet. Use the browser or `correct` to change a worksheet. Directly changing a stored result or a linked input invalidates the file. Input errors return exit code 2, an error record on stderr and no worksheet on stdout.

## File and trust boundary

**Unduh JSON** requests a local download. Check that the file exists before closing the tab. It contains every revision and all inputs including inactive fields. It is plaintext. Keep it local. There is no autosave, encryption, remote account or shared latest-file registry. **Cetak catatan** prints the visible review and cannot substitute for the editable file.

A worksheet holds up to 32 revisions, with an input size limit of 512 KiB. Each revision links to its predecessor using the existing public canonical JSON digest. Unchanged inputs create no new revision. At the limit, save the current file first and use **Salin sebagai lembar baru** to start another history. Every open validates the schema and links, recomputes the latest result and verifies the reported difference. A mismatch is refused. Digest checks detect edits, without proving authenticity, ownership or that this is the newest copy in another tab. Preserve the matching code version with the files.

## Verify

```sh
python3 -B -m unittest discover -s tests -v
sha256sum -c SHA256SUMS
python3 -B -m examples.browser_check
python3 -B -m preparation.browser_check
```

Only the browser checks need Playwright Python 1.62.0 and sandboxed Chromium. `KPB_TEST_BROWSER` may point at a trusted local Chromium executable. They use temporary profiles and allow page requests only to the selected loopback server. Do not disable the browser sandbox to obtain a pass.

This is an additional adapter on the public reviewer. [SOURCES.json](../SOURCES.json) describes the original public extracts. The route workflow, file format, new interface and tests are new work. The [original cash comparison](../README.md#try-the-original-cash-reviewer) retains its own endpoint and stateless behavior. No native platform, real applicant, issuer or release acceptance follows from these synthetic checks.
