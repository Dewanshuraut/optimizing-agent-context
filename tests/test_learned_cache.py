import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import learned_cache


class TestLearnedCache(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cache_path = Path(self.tmp.name) / "learned-tools.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rejects_unverified_single_doc_empty_exec_and_newline_rule(self) -> None:
        with self.assertRaises(ValueError):
            learned_cache.upsert_entry(
                self.cache_path,
                "ripgrep",
                "win",
                "script-prefilter",
                "docs:https://only-one.example",
                "Use rg --json.",
            )
        with self.assertRaises(ValueError):
            learned_cache.upsert_entry(
                self.cache_path,
                "ripgrep",
                "win",
                "script-prefilter",
                "exec:   ",
                "Use rg --json.",
            )
        with self.assertRaises(ValueError):
            learned_cache.upsert_entry(
                self.cache_path,
                "ripgrep",
                "win",
                "script-prefilter",
                "exec:rg --version",
                "Line1\nLine2",
            )
        with self.assertRaises(ValueError):
            learned_cache.upsert_entry(
                self.cache_path,
                "ripgrep",
                "win",
                "unknown-method",
                "exec:rg --version",
                "Valid single line.",
            )
        with self.assertRaises(ValueError):
            learned_cache.upsert_entry(
                self.cache_path,
                "ripgrep",
                "win",
                "script-prefilter",
                "exec:rg --version",
                "x" * 241,
            )

    def test_upsert_deduplicates_increments_hits_and_detects_staleness(self) -> None:
        learned_cache.upsert_entry(
            self.cache_path,
            "codegraph-mcp",
            "win",
            "codegraph-lsp",
            "docs:https://a.example,https://b.example",
            "Prefer codegraph_explore before file reads when .codegraph exists.",
            today="2026-12-01",
        )
        learned_cache.upsert_entry(
            self.cache_path,
            "codegraph-mcp",
            "win",
            "codegraph-lsp",
            "exec:codegraph explore Auth",
            "Pass projectPath when workspace has nested .codegraph.",
            saved="~85% turns",
            today="2026-12-07",
        )
        entries = learned_cache.parse_cache(
            self.cache_path, stale_days=60, today="2026-12-07"
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["hits"], 2)
        self.assertFalse(entries[0]["stale"])
        self.assertEqual(entries[0]["saved"], "~85% turns")
        self.assertIn("projectPath", entries[0]["rule"])
        ok, errors = learned_cache.validate_cache(self.cache_path)
        self.assertTrue(ok, errors)

        learned_cache.upsert_entry(
            self.cache_path,
            "old-tool",
            "win",
            "deferred-mcp",
            "exec:echo ok",
            "Old entry",
            saved="~85% tokens",
            today="2026-09-01",
        )
        refreshed = {
            e["tool_id"]: e
            for e in learned_cache.parse_cache(
                self.cache_path, stale_days=60, today="2026-12-07"
            )
        }
        self.assertTrue(refreshed["old-tool"]["stale"])
        self.assertEqual(refreshed["old-tool"]["saved"], "~85% tokens")

    def test_evicts_lowest_hits_then_oldest_at_cap(self) -> None:
        base = dt.date(2026, 11, 1)
        for i in range(30):
            learned_cache.upsert_entry(
                self.cache_path,
                f"tool-{i:02d}",
                "win",
                "script-prefilter",
                "exec:python -V",
                f"Rule {i}",
                today=(base + dt.timedelta(days=i)).isoformat(),
            )
        # Boost tool-00 so tool-01 becomes lowest (hits=1, oldest)
        learned_cache.upsert_entry(
            self.cache_path,
            "tool-00",
            "win",
            "script-prefilter",
            "exec:python -V",
            "Rule 0 boosted",
            today="2026-12-02",
        )
        learned_cache.upsert_entry(
            self.cache_path,
            "tool-new",
            "anti-pattern",
            "rag-extraction",
            "docs:https://a.example,https://b.example",
            "Skip vector RAG on tiny unindexed repos.",
            today="2026-12-07",
        )
        entries = learned_cache.parse_cache(self.cache_path)
        ids = {e["tool_id"] for e in entries}
        self.assertEqual(len(entries), 30)
        self.assertIn("tool-00", ids)
        self.assertIn("tool-new", ids)
        self.assertNotIn("tool-01", ids)
        ok, errors = learned_cache.validate_cache(
            self.cache_path, max_entries=30, max_lines=250
        )
        self.assertTrue(ok, errors)
        for j in range(5):
            learned_cache.upsert_entry(
                self.cache_path,
                f"linecap-{j}",
                "win",
                "script-prefilter",
                "exec:python -V",
                f"Cap test {j}",
                max_entries=30,
                max_lines=25,
                today="2026-12-08",
            )
        self.assertLessEqual(
            len(self.cache_path.read_text(encoding="utf-8").splitlines()), 25
        )
