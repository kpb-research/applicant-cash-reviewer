# Applicant cash preparation | executable reviewer edition

This reviewer edition exposes a bounded part of Kukuh Pujo Basuki's AI-assisted applicant-side credit-preparation engineering. Its purpose is to show why the amount received after upfront costs and the monthly household cash remaining are distinct decisions. It does not predict approval, score an applicant, recommend a lender or provide lending advice.

## Try it

Python 3.10 or newer, standard library only.

```sh
python3 -B -m examples.reviewer --serve
```

Open http://127.0.0.1:8766. The first fictional offer has a principal of IDR 6,000,000, upfront fee of 180,000 and stated cash need of 5,750,000. Change the upfront fee from 180,000 to 350,000, leaving the monthly payment and all household costs unchanged. A funding surplus of 70,000 becomes a shortfall of 100,000; monthly cash remaining stays 450,000. Try 250,000 for the exact funding boundary. The application calls original calculation functions, and its new stateless reviewer adapter labels the restricted arithmetic outcome without suggesting credit approval.

```sh
python3 -B -m examples.reviewer --fee 250000
python3 -B -m unittest discover -s tests -v
sha256sum -c SHA256SUMS
```

On macOS use `shasum -a 256 -c SHA256SUMS`.

## What is original?

- `p2slice/current_scope.py` and `p2slice/wire.py`: unchanged source files from the exact frozen candidate.
- `p2slice/loan_math.py`: four exact source function ranges from `domains/applicant.py`, isolated with a new import scaffold.
- `examples/reviewer.py` and `tests/test_review.py`: new synthetic adapter and tests. No original private fixture, applicant data, hidden oracle, full product source or history is included.
- `SOURCES.json`: candidate pin, source path, source blob and exact range hashes. See [engineering lineage](PROVENANCE.md).

Twelve fresh test methods exercise correction, exact boundary, unchanged prior revision, stale and invalid input refusal, absent or unsupported evidence, scope and date mismatches, separate fee funding, duplicate JSON keys, nonfinite values and deterministic digest. The digest linking is a reviewer adapter behavior, not proof of the original durable store or full approved artifact path. The original local product had independent restart and saved-history evidence, which is separate from this edition's tests. No native ChatGPT host, human/applicant acceptance, issuer behavior or professional decision suitability is claimed.

This code is available for inspection. No additional redistribution license is granted here.
