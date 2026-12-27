"""Portable edits, with explicit predecessors and recomputation on every open."""
from copy import deepcopy
import json

from p2slice.wire import Invalid, decode, digest

from .fields import FIELDS, exact, validate
from .review import review

FORMAT = "applicant-sheet/1"
MAX_VERSIONS = 32
MAX_BYTES = 512 * 1024


def read_json(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise Invalid("SIZE", message="Gunakan berkas JSON tidak kosong hingga 512 KiB.")
    return decode(raw, binary64=False)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def changes(before, after):
    if before is None:
        return []
    return [{"field": f"{section}.{key}", "before": before[section][key],
             "after": after[section][key]}
            for section, fields in FIELDS.items() for key in fields
            if before[section][key] != after[section][key]]


def _entry(draft, prior):
    value = {"draft": deepcopy(draft), "previous": prior}
    return dict(value, digest=digest({"format": FORMAT, **value}))


def _assemble(versions):
    draft = versions[-1]["draft"]
    previous = versions[-2]["draft"] if len(versions) > 1 else None
    return {"format": FORMAT, "versions": versions, "result": review(draft),
            "changes": changes(previous, draft)}


def reopen(sheet):
    """A digest detects accidental changes. It cannot establish authorship."""
    exact(sheet, ("format", "versions", "result", "changes"), "sheet")
    versions = sheet["versions"]
    if (sheet["format"] != FORMAT or type(versions) is not list
            or not 1 <= len(versions) <= MAX_VERSIONS):
        raise Invalid("BAD_VERSION", message="Versi atau jumlah revisi tidak didukung.")
    prior = None
    restored = []
    for item in versions:
        exact(item, ("draft", "previous", "digest"), "versions")
        validate(item["draft"])
        fresh = _entry(item["draft"], prior)
        if fresh != item or (restored and restored[-1]["draft"] == fresh["draft"]):
            raise Invalid("BROKEN_LINK", message="Isi atau urutan revisi berubah. Gunakan lembar yang disimpan.")
        restored.append(fresh)
        prior = fresh["digest"]
    rebuilt = _assemble(restored)
    if encode(sheet) != encode(rebuilt):
        raise Invalid("STALE_RESULT", message="Hasil tidak sesuai dengan isian. Buka lembar asli.")
    return rebuilt


def prepare(draft, base=None, expected=None):
    validate(draft)
    versions = [] if base is None else reopen(base)["versions"]
    latest = versions[-1]["digest"] if versions else None
    if expected != latest:
        raise Invalid("STALE_REVISION", message="Revisi telah berubah. Periksa kembali berkas acuan.")
    if versions and versions[-1]["draft"] == draft:
        return _assemble(versions)
    if len(versions) == MAX_VERSIONS:
        raise Invalid("HISTORY_FULL", message="Batas 32 revisi. Simpan lembar dan mulai salinan baru.")
    return _assemble([*versions, _entry(draft, latest)])


def correct(sheet, expected, edits):
    """Apply only the named fields. All values pass the ordinary strict schema."""
    draft = deepcopy(reopen(sheet)["versions"][-1]["draft"])
    if type(edits) is not dict or not edits:
        raise Invalid("EMPTY_CORRECTION")
    for path, value in edits.items():
        group, _, key = path.partition(".")
        if group not in FIELDS or key not in FIELDS[group]:
            raise Invalid("UNKNOWN_FIELD")
        draft[group][key] = value
    return prepare(draft, sheet, expected)
