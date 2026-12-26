"""V2 JSON wire primitives. Legacy serialization stays in applicant_lane."""
from datetime import datetime
from hashlib import sha256
import json
import math


class Invalid(ValueError):
    def __init__(self, code, path="", message="Periksa format dan sumber isian ini."):
        super().__init__(code)
        self.code = code
        self.error = {"code": code, "path": path, "message": message}


def decode(raw, binary64=True):
    def pairs(entries):
        obj = dict(entries)
        if len(obj) != len(entries):
            raise Invalid("DUPLICATE_KEY")
        return obj

    def number(token):
        value = float(token)
        if not math.isfinite(value):
            raise Invalid("NONFINITE_NUMBER")
        return value

    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        result = json.loads(raw, object_pairs_hook=pairs, parse_float=number,
                            parse_int=number if binary64 else int, parse_constant=number)
        check_strings(result)
        return result
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise Invalid("MALFORMED_JSON") from exc


def check_strings(value):
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8")
            check_strings(item)
    elif isinstance(value, list):
        for item in value:
            check_strings(item)


def number_text(value):
    try:
        n = float(value)
    except OverflowError as exc:
        raise Invalid("NONFINITE_NUMBER") from exc
    if not math.isfinite(n):
        raise Invalid("NONFINITE_NUMBER")
    if n == 0:
        return "0"
    # CPython repr supplies shortest round-tripping binary64 digits. ECMAScript
    # uses fixed notation for exponents -6 through 20 and explicit + for >=21.
    sign = "-" if n < 0 else ""
    mantissa, _, exponent = repr(abs(n)).partition("e")
    whole, _, fraction = mantissa.partition(".")
    digits = whole + fraction
    point = len(whole) + int(exponent or 0)
    leading = len(digits) - len(digits.lstrip("0"))
    digits = digits[leading:].rstrip("0")
    point -= leading
    if -5 <= point <= 21:
        if point <= 0:
            return sign + "0." + "0" * -point + digits
        if point >= len(digits):
            return sign + digits + "0" * (point - len(digits))
        return sign + digits[:point] + "." + digits[point:]
    rest = "." + digits[1:] if len(digits) > 1 else ""
    return f"{sign}{digits[0]}{rest}e{point-1:+d}"


def canonical(value):
    def emit(v):
        if v is None:
            return "null"
        if type(v) is bool:
            return "true" if v else "false"
        if type(v) in (int, float):
            return number_text(v)
        if isinstance(v, str):
            return json.dumps(v, ensure_ascii=False)
        if isinstance(v, list):
            return "[" + ",".join(map(emit, v)) + "]"
        if isinstance(v, dict):
            keys = sorted(v, key=lambda s: s.encode("utf-16-be"))
            return "{" + ",".join(emit(k) + ":" + emit(v[k]) for k in keys) + "}"
        raise Invalid("BAD_TYPE")
    try:
        return emit(value).encode("utf-8")
    except (UnicodeError, RecursionError) as exc:
        raise Invalid("MALFORMED_JSON") from exc


def digest(value):
    return sha256(canonical(value)).hexdigest()


def normalize_projected(value):
    if type(value) is float and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: normalize_projected(v) for k, v in value.items()}
    if isinstance(value, list):
        return list(map(normalize_projected, value))
    return value


def instant(text):
    """Integer milliseconds from a fixed day origin, including extreme years."""
    dt = datetime.fromisoformat(text)
    offset = dt.utcoffset()
    if offset is None:
        raise Invalid("BAD_TIMESTAMP")
    seconds = dt.toordinal() * 86400 + dt.hour * 3600 + dt.minute * 60 + dt.second
    return seconds * 1000 + dt.microsecond // 1000 - (offset.days * 86400 + offset.seconds) * 1000
