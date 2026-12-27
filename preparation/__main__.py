"""Run with python3 -B -m preparation --help."""
import argparse
import json
import sys
from pathlib import Path

from p2slice.wire import Invalid

from .fields import blank
from .sample import example
from .sheet import MAX_BYTES, correct, prepare, read_json, reopen


def load(name):
    if name == "-":
        return read_json(sys.stdin.buffer.read(MAX_BYTES + 1))
    with Path(name).open("rb") as stream:
        return read_json(stream.read(MAX_BYTES + 1))


def main():
    parser = argparse.ArgumentParser(description="Local synthetic applicant worksheet")
    commands = parser.add_subparsers(required=True, dest="command")
    serve = commands.add_parser("serve", help="Run the loopback-only worksheet")
    serve.add_argument("--port", type=int, default=8767)
    commands.add_parser("blank", help="Print an empty editable input")
    commands.add_parser("example", help="Print a fictional editable input")
    for name, help_text in (("review", "Start a worksheet from an input"),
                            ("open", "Validate and recompute an existing worksheet"),
                            ("correct", "Revise named fields with an explicit predecessor")):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("file", help="JSON path or - for stdin")
        if name == "correct":
            cmd.add_argument("--expect", required=True, help="Last version digest")
            cmd.add_argument("--set", required=True, help='JSON object, e.g. {"budget.cash": 3000000}')
    args = parser.parse_args()
    try:
        if args.command == "serve":
            from .server import run
            return run(args.port)
        if args.command in ("blank", "example"):
            value = blank() if args.command == "blank" else example()
        else:
            value = load(args.file)
            if args.command == "review":
                value = prepare(value)
            elif args.command == "open":
                value = reopen(value)
            else:
                value = correct(value, args.expect, read_json(args.set.encode("utf-8")))
        print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        error = exc.error if isinstance(exc, Invalid) else {"code": "INVALID_INPUT"}
        print(json.dumps({"state": "INVALID_RUN", "error": error}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
