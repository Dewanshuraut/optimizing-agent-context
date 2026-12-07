import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prefilter


class TestPrefilter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_search_skips_vendor_dirs_and_caps_minified_line(self) -> None:
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "dep.js").write_text("TOKEN_TARGET\n", encoding="utf-8")
        big_line = "TOKEN_TARGET " + ("x" * 500000)
        (self.root / "app.min.js").write_text(big_line + "\n", encoding="utf-8")
        out = prefilter.cmd_search(
            pattern="TOKEN_TARGET",
            path=str(self.root),
            max_matches=20,
            max_bytes=1024,
            max_lines=50,
        )
        self.assertNotIn("dep.js", out)
        self.assertIn("app.min.js:1:", out)
        self.assertLessEqual(len(out.encode("utf-8")), 1024)
        self.assertIn("[TRUNCATED:", out)

    def test_slice_returns_inclusive_1_based_lines(self) -> None:
        sample = self.root / "sample.py"
        sample.write_text("a\nb\nc\nd\n", encoding="utf-8")
        out = prefilter.cmd_slice(
            path=str(sample),
            start=2,
            end=3,
            max_bytes=4096,
            max_lines=20,
        )
        self.assertIn("2: b", out)
        self.assertIn("3: c", out)
        self.assertNotIn("1: a", out)
        self.assertNotIn("4: d", out)

    def test_json_extracts_path_keys_only_and_stdin(self) -> None:
        data_file = self.root / "payload.json"
        payload = {"items": [{"id": 1, "big": "z" * 5000}, {"id": 2}]}
        data_file.write_text(json.dumps(payload), encoding="utf-8")
        summary = prefilter.cmd_json(
            path=str(data_file),
            query="items",
            keys_only=True,
            max_items=5,
            max_bytes=1024,
            max_lines=40,
        )
        self.assertIn("list[2]", summary)
        self.assertIn("id", summary)
        item = prefilter.cmd_json(
            path="-",
            query="items.1.id",
            keys_only=False,
            max_items=5,
            max_bytes=1024,
            max_lines=40,
            stdin_text=json.dumps(payload),
        )
        self.assertIn("2", item)

    def test_summarize_log_collapses_duplicates_and_surfaces_errors(self) -> None:
        log_file = self.root / "run.log"
        lines = ["INFO heartbeat ok\n"] * 50 + [
            "ERROR failed connecting to db\n",
            "Traceback line 1\n",
        ]
        log_file.write_text("".join(lines), encoding="utf-8")
        out = prefilter.cmd_summarize_log(
            path=str(log_file),
            tail=10,
            errors_only=False,
            max_bytes=2048,
            max_lines=40,
        )
        self.assertIn("x50", out)
        self.assertIn("ERROR failed connecting to db", out)

    def test_budget_respects_max_lines_one_and_utf8_empty_hint(self) -> None:
        out = prefilter.enforce_output_budget(["line1", "line2", "line3"], max_bytes=256, max_lines=1)
        self.assertLessEqual(len(out.splitlines()), 1)
        self.assertIn("[TRUNCATED:", out)
        hint = prefilter.enforce_output_budget([], max_bytes=5, max_lines=10, omitted_hint="ééééé")
        self.assertLessEqual(len(hint.encode("utf-8")), 5)

    def test_cli_returns_clean_error_on_missing_path_or_bad_json(self) -> None:
        missing = str(self.root / "does_not_exist.txt")
        err_buf = io.StringIO()
        with mock.patch.object(sys, "stderr", err_buf):
            rc = prefilter.main(["search", "--pattern", "abc", "--path", missing])
        self.assertEqual(rc, 1)
        self.assertNotIn("Traceback", err_buf.getvalue())

        bad_json = self.root / "bad.json"
        bad_json.write_text("{broken", encoding="utf-8")
        err_buf2 = io.StringIO()
        with mock.patch.object(sys, "stderr", err_buf2):
            rc2 = prefilter.main(["json", "--path", str(bad_json)])
        self.assertEqual(rc2, 1)
        self.assertNotIn("Traceback", err_buf2.getvalue())

    def test_search_skips_junction_loop_and_binary_without_full_read(self) -> None:
        ws = self.root / "search_loop"
        ws.mkdir()
        (ws / "hit.txt").write_text("FINDME\n", encoding="utf-8")
        (ws / "blob.bin").write_bytes(b"\x00" * 10 + b"FINDME" * 50)
        link_path = ws / "self_link"
        if os.name == "nt":
            proc = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link_path), str(ws)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                self.skipTest(f"NTFS junction unavailable: {proc.stderr}")
        else:
            os.symlink(ws, link_path)

        out = prefilter.cmd_search(pattern="FINDME", path=str(ws), max_matches=10)
        self.assertIn("hit.txt:1: FINDME", out)
        self.assertIn("matches=1", out)
        self.assertNotIn("blob.bin", out)
