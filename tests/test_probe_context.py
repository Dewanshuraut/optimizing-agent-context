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
import learned_cache
import probe_context


class TestProbeContext(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_probe_detects_codegraph_mcp_and_cached_tools_without_reading_schemas(self) -> None:
        ws = self.root / "repo"
        (ws / ".codegraph").mkdir(parents=True)
        (ws / "node_modules" / "pkg").mkdir(parents=True)
        (ws / "node_modules" / "pkg" / "x.js").write_text("1", encoding="utf-8")
        (ws / "main.py").write_text("print(1)\n", encoding="utf-8")

        mcp_dir = self.root / "mcp"
        (mcp_dir / "codegraph").mkdir(parents=True)
        (mcp_dir / "codegraph" / "codegraph_explore.json").write_text('{"big": true}', encoding="utf-8")

        cache_file = self.root / "learned-tools.md"
        learned_cache.upsert_entry(
            cache_file,
            "codegraph-explore",
            "win",
            "codegraph-lsp",
            "exec:codegraph --version",
            "Use codegraph_explore first.",
        )

        result = probe_context.probe(target=ws, cache_path=cache_file, mcp_dir=mcp_dir, file_cap=100)
        self.assertTrue(result["workspace"]["has_codegraph_index"])
        self.assertEqual(result["workspace"]["file_count_sample"], 1)
        self.assertEqual(result["mcp_servers"], [{"name": "codegraph", "tool_count": 1}])
        self.assertEqual(
            result["cached_tools"],
            [{"tool_id": "codegraph-explore", "status": "win", "stale": False}],
        )
        self.assertIn("python", result["cli"])

        hook_payload = probe_context.format_session_start_hook(result)
        self.assertIn("injectSteps", hook_payload)
        self.assertIn("systemMessage", hook_payload["injectSteps"][0])

    def test_probe_caps_large_tree_and_survives_permission_errors(self) -> None:
        ws = self.root / "huge"
        (ws / "locked").mkdir(parents=True)
        for i in range(15):
            (ws / f"f{i}.txt").write_text("x", encoding="utf-8")
        orig = probe_context._safe_scandir

        def flaky_scandir(p: Path):
            if p.name == "locked":
                return []
            return orig(p)

        with mock.patch("os.scandir", side_effect=PermissionError("denied")) as mocked:
            res_err = probe_context._safe_scandir(ws / "locked")
            self.assertEqual(res_err, [])
            self.assertTrue(mocked.called)

        with mock.patch.object(probe_context, "_safe_scandir", side_effect=flaky_scandir):
            result = probe_context.probe(
                target=ws,
                cache_path=self.root / "missing.md",
                mcp_dir=None,
                file_cap=5,
            )
        self.assertEqual(result["workspace"]["file_count_sample"], 5)
        self.assertTrue(result["workspace"]["capped"])

    def test_probe_ignores_junction_or_symlink_loop(self) -> None:
        ws = self.root / "loop_repo"
        ws.mkdir()
        (ws / "only.py").write_text("print(1)\n", encoding="utf-8")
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

        result = probe_context.probe(
            target=ws, cache_path=self.root / "missing.md", mcp_dir=None, file_cap=100
        )
        self.assertEqual(result["workspace"]["file_count_sample"], 1)
        self.assertFalse(result["workspace"]["capped"])

    def test_hook_session_start_reads_cwd_from_stdin_when_target_omitted(self) -> None:
        ws = self.root / "hook_ws"
        (ws / ".codegraph").mkdir(parents=True)
        (ws / "app.py").write_text("x = 1\n", encoding="utf-8")
        stdin_payload = json.dumps({"cwd": str(ws), "workspacePaths": [str(ws)]})
        out_buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(stdin_payload)), mock.patch.object(
            sys, "stdout", out_buf
        ):
            rc = probe_context.main(
                [
                    "--hook-session-start",
                    "--cache",
                    str(self.root / "missing.md"),
                    "--mcp-dir",
                    str(self.root / "no_mcp"),
                ]
            )
        self.assertEqual(rc, 0)
        payload = json.loads(out_buf.getvalue())
        msg = payload["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("hook_ws", msg)
        self.assertIn('"has_codegraph_index":true', msg)

    def test_scan_mcp_servers_survives_permission_error(self) -> None:
        locked_mcp = self.root / "locked_mcp"
        locked_mcp.mkdir()
        with mock.patch.object(Path, "is_dir", side_effect=PermissionError("denied")):
            self.assertEqual(probe_context._scan_mcp_servers(locked_mcp), [])
