"""One-shot <200ms environment, MCP, and learned-cache probe."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
from collections import deque
from pathlib import Path
from typing import Any, TextIO

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import learned_cache
import prefilter

CLI_TOOLS: tuple[str, ...] = ("python", "git", "uv", "codegraph", "rg", "jq", "sg", "fd")
SKIP_DIRS: frozenset[str] = prefilter.SKIP_DIRS | {".codegraph"}
DEFAULT_MCP_DIR = Path.home() / ".gemini" / "antigravity" / "mcp"


def _safe_scandir(path: Path) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(path) as it:
            return list(it)
    except OSError:
        return []


def _safe_exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _sample_workspace(target: Path, file_cap: int = 1000) -> dict[str, Any]:
    if not _safe_exists(target):
        return {
            "root": str(target),
            "exists": False,
            "has_codegraph_index": False,
            "has_git": False,
            "file_count_sample": 0,
            "capped": False,
        }
    has_codegraph = _safe_is_dir(target / ".codegraph")
    has_git = _safe_exists(target / ".git")
    if _safe_is_file(target):
        return {
            "root": str(target),
            "exists": True,
            "has_codegraph_index": False,
            "has_git": False,
            "file_count_sample": 1,
            "capped": False,
        }

    count = 0
    capped = False
    visited: set[tuple[int, int]] = set()
    root_id = prefilter._dir_identity(target)
    if root_id is not None:
        visited.add(root_id)
    queue: deque[Path] = deque([target])
    while queue and not capped:
        current = queue.popleft()
        for entry in _safe_scandir(current):
            name = entry.name
            entry_path = Path(entry.path)
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if name in SKIP_DIRS or prefilter._is_link_or_junction(entry_path):
                    continue
                ident = prefilter._dir_identity(entry_path)
                if ident is not None:
                    if ident in visited:
                        continue
                    visited.add(ident)
                queue.append(entry_path)
            else:
                count += 1
                if count >= file_cap:
                    capped = True
                    break

    return {
        "root": str(target.resolve()),
        "exists": True,
        "has_codegraph_index": has_codegraph,
        "has_git": has_git,
        "file_count_sample": count,
        "capped": capped,
    }


def _scan_mcp_servers(mcp_dir: Path | None) -> list[dict[str, Any]]:
    if mcp_dir is None or not _safe_is_dir(mcp_dir):
        return []
    servers: list[dict[str, Any]] = []
    for entry in sorted(_safe_scandir(mcp_dir), key=lambda e: e.name):
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        json_count = sum(
            1 for child in _safe_scandir(Path(entry.path)) if child.name.endswith(".json")
        )
        servers.append({"name": entry.name, "tool_count": json_count})
    return servers


def probe(
    target: Path,
    cache_path: Path,
    mcp_dir: Path | None = None,
    file_cap: int = 1000,
    stale_days: int = 60,
) -> dict[str, Any]:
    """Collect OS, CLI, workspace, MCP catalog, and cached-tool index without reading schemas."""
    sys_name = platform.system().lower()
    shell_hint = "powershell" if sys_name == "windows" else "posix"
    cli = {name: bool(shutil.which(name)) for name in CLI_TOOLS}
    cached_entries = learned_cache.parse_cache(cache_path, stale_days=stale_days)
    cached_index = [
        {"tool_id": e["tool_id"], "status": e["status"], "stale": bool(e["stale"])}
        for e in cached_entries
    ]
    return {
        "os": sys_name,
        "shell_hint": shell_hint,
        "cli": cli,
        "workspace": _sample_workspace(target, file_cap=file_cap),
        "mcp_servers": _scan_mcp_servers(mcp_dir),
        "cached_tools": cached_index,
    }


def format_session_start_hook(probe_data: dict[str, Any]) -> dict[str, Any]:
    """Wrap probe output as an Antigravity SessionStart injectSteps systemMessage."""
    compact = json.dumps(probe_data, separators=(",", ":"))
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": f"[optimizing-agent-context probe] {compact}"
                }
            }
        ]
    }


def _resolve_target(
    cli_target: Path | None,
    hook_mode: bool,
    stdin_stream: TextIO | None = None,
) -> Path:
    if cli_target is not None:
        return cli_target
    stream = stdin_stream if stdin_stream is not None else sys.stdin
    if hook_mode and stream is not None and not getattr(stream, "isatty", lambda: True)():
        try:
            raw = stream.read()
        except OSError:
            raw = ""
        if raw.strip():
            try:
                payload = json.loads(raw)
                if isinstance(payload, dict):
                    cwd_val = payload.get("cwd")
                    if isinstance(cwd_val, str) and cwd_val.strip():
                        return Path(cwd_val)
                    ws_paths = payload.get("workspacePaths")
                    if isinstance(ws_paths, list) and ws_paths and isinstance(ws_paths[0], str) and ws_paths[0].strip():
                        return Path(ws_paths[0])
            except json.JSONDecodeError:
                pass
    return Path(".")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe runtime context for optimizing-agent-context.")
    parser.add_argument("--target", type=Path, default=None)
    parser.add_argument("--cache", type=Path, default=learned_cache.DEFAULT_CACHE_PATH)
    parser.add_argument("--mcp-dir", type=Path, default=DEFAULT_MCP_DIR)
    parser.add_argument("--file-cap", type=int, default=1000)
    parser.add_argument("--stale-days", type=int, default=60)
    parser.add_argument("--hook-session-start", action="store_true")
    args = parser.parse_args(argv)

    target = _resolve_target(args.target, args.hook_session_start)
    data = probe(
        target=target,
        cache_path=args.cache,
        mcp_dir=args.mcp_dir,
        file_cap=args.file_cap,
        stale_days=args.stale_days,
    )
    if args.hook_session_start:
        print(json.dumps(format_session_start_hook(data)))
    else:
        print(json.dumps(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
