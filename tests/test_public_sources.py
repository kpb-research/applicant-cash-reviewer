"""Compare bytes with the published range catalog, without fetching any private source."""
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PublicSources(unittest.TestCase):
    def test_public_source_and_extracted_ranges(self):
        manifest = json.loads((ROOT / "SOURCES.json").read_bytes())
        self.assertEqual({item["file"] for item in manifest["source_files"]},
                         {"p2slice/current_scope.py", "p2slice/wire.py", "p2slice/loan_math.py"})
        for item in manifest["source_files"]:
            # Git checkouts may translate line endings. Compare tracked LF text.
            raw = (ROOT / item["file"]).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(sha256(raw).hexdigest(), item["sha256"])
            if item["mode"] == "exact_file":
                git_blob = f"blob {len(raw)}\0".encode() + raw
                self.assertEqual(sha1(git_blob, usedforsecurity=False).hexdigest(), item["origin_blob"])
                continue
            self.assertEqual(item["mode"], "exact_ranges_with_import_scaffold")
            lines = raw.splitlines(keepends=True)
            functions = {f.name: f for f in ast.parse(raw).body if isinstance(f, ast.FunctionDef)}
            self.assertEqual(set(functions), {"_amount", "_loan_math", "_usable", "_value"})
            self.assertEqual(set(functions), {row["name"] for row in item["ranges"]})
            for row in item["ranges"]:
                fn = functions[row["name"]]
                source = lines[fn.lineno - 1:fn.end_lineno]
                self.assertEqual(len(source), row["end"] - row["start"] + 1)
                self.assertEqual(sha256(b"".join(source)).hexdigest(), row["sha256"])
