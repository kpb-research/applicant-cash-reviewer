# Applicant cash preparation | executable reviewer edition

This reviewer edition exposes a bounded part of Kukuh Pujo Basuki's AI-assisted applicant-side credit-preparation engineering. Its purpose is to show why the amount received after upfront costs and the monthly household cash remaining are distinct decisions. It does not predict approval, score an applicant, recommend a lender or provide lending advice.

## Try it

Python 3.10 or newer, standard library only.

```sh
python3 -B -m examples.reviewer --serve
```

Open http://127.0.0.1:8766. Compare the amounts on the same fictional quote. The original stays visible as a reference. A change to either field withdraws the current assessment until you compare again. A blank amount means the evidence is missing. Enter zero only when confirmed.

The applicant needs Rp5,750,000 from a Rp6,000,000 loan. The fee comes out of the payout. The household has Rp5,800,000 monthly income, Rp2,800,000 living costs and a Rp350,000 reserve. The quoted payment stays Rp1,000,000 for eight months. Other obligations exclude this new payment.

| Upfront fee | Other monthly obligations | Cash at payout versus need | Monthly cash after costs |
| ---: | ---: | --- | --- |
| 180000 (original) | 1200000 | Rp70,000 surplus | Rp450,000 left |
| 350000 (first correction) | 1200000 | Rp100,000 short | Rp450,000 left |
| 250000 | 1200000 | Exact match | Rp450,000 left |
| 180000 | 1650001 | Rp70,000 surplus | Rp1 short |
| 250002 | 1650001 | Rp2 short | Rp1 short |

To check the fee boundary, leave other obligations at 1200000. Type 250002, clear the fee, enter 0, then enter 250000. Compare after each edit. Expect a Rp2 gap, no assessment, Rp250,000 surplus and an exact match. To see why the two balances matter, try 249999 with obligations of 1650001. The spare rupiah at payout cannot be counted as monthly income.

The local `/review` handler still accepts `{"fee":250000}` with the original obligations. The form sends both `fee` and `monthly_obligations` as whole IDR. An explicit empty or invalid correction is refused. Each comparison starts with the original evidence. A delayed reply cannot restore the prior assessment after an edit.

```sh
python3 -B -m examples.reviewer --fee 250000
python3 -B -m unittest discover -s tests -v
sha256sum -c SHA256SUMS
```

On macOS use `shasum -a 256 -c SHA256SUMS`.

## What is original?

- `p2slice/current_scope.py` and `p2slice/wire.py`: unchanged source files from the exact frozen candidate.
- `p2slice/loan_math.py`: four exact source function ranges from `domains/applicant.py`, isolated with a new import scaffold.
- `examples/reviewer.py`, `examples/browser_check.py` and `tests/`: new synthetic adapter and tests. No original private fixture, applicant data, hidden oracle, full product source or history is included.
- `SOURCES.json`: candidate pin, source path, source blob and exact range hashes. See [engineering lineage](PROVENANCE.md).

The standard-library tests cover calculation boundaries, unchanged evidence, digest linkage and invalid requests. The loopback checks require a local port. The separate keyboard regression uses Playwright Python 1.62.0 and sandboxed Chromium. Run `python3 -B -m examples.browser_check` with that dependency and browser installed. To use a trusted Chrome installation, set `KPB_TEST_BROWSER` to its absolute executable path. The test holds a real reply and also injects a late HTTP error.

The digest linking is a reviewer adapter behavior, not proof of the original durable store or full approved artifact path. The original local product had independent restart and saved-history evidence, which is separate from this edition's tests. No native ChatGPT host, human/applicant acceptance, issuer behavior or professional decision suitability is claimed.

This code is available for inspection. No additional redistribution license is granted here.
