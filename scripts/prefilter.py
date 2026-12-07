"""Cross-platform, output-capped Python pre-filter for search, slice, JSON, and logs."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from collections import deque
from pathlib import Path
from typing import Any, Iterator

SKIP_DIRS: frozenset[str] = frozenset(
    {".git", "node_modules", "__pycache__", "site-packages", ".venv", "venv", ".tox", "dist", "build"}
)
ERROR_LINE_RE = re.compile(r"\b(ERROR|FATAL|CRITICAL|WARN|WARNING|FAIL|FAILED|Exception|Traceback)\b")


def _clip_utf8_bytes(text: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    if max_bytes <= 3:
        return raw[:max_bytes].decode("utf-8", errors="ignore")
    trimmed = raw[: max_bytes - 3].decode("utf-8", errors="ignore")
    return f"{trimmed}..."


def enforce_output_budget(
    lines: list[str],
    max_bytes: int = 8192,
    max_lines: int = 120,
    omitted_hint: str = "",
) -> str:
    """Bound rendered output strictly within max_bytes and max_lines, noting truncation."""
    if max_bytes <= 0 or max_lines <= 0:
        return ""
    if not lines:
        return _clip_utf8_bytes(omitted_hint, max_bytes) if omitted_hint else ""

    suffix = f" ({omitted_hint})" if omitted_hint else ""
    probe_footer = f"[TRUNCATED: showed {len(lines)}/{len(lines)} lines{suffix}]"
    footer_budget = len(probe_footer.encode("utf-8")) + 1
    content_line_cap = max(1, max_lines - 1) if len(lines) > max_lines else max_lines

    kept: list[str] = []
    used_bytes = 0
    clipped_any = False

    for idx, raw_line in enumerate(lines):
        if len(kept) >= content_line_cap:
            break
        line = raw_line.rstrip("\r\n")
        remaining_bytes = max_bytes - used_bytes - (1 if kept else 0)
        needs_footer_room = (idx < len(lines) - 1) or (len(line.encode("utf-8")) > remaining_bytes)
        reserve = footer_budget if needs_footer_room else 0
        avail = remaining_bytes - reserve
        if avail <= 16:
            break
        encoded = line.encode("utf-8")
        if len(encoded) > avail:
            line = _clip_utf8_bytes(line, avail)
            clipped_any = True
        line_bytes = len(line.encode("utf-8")) + (1 if kept else 0)
        if used_bytes + line_bytes + reserve > max_bytes:
            break
        kept.append(line)
        used_bytes += line_bytes

    truncated = clipped_any or (len(kept) < len(lines))
    if truncated:
        while len(kept) >= max_lines and kept:
            kept.pop()
        footer = f"[TRUNCATED: showed {len(kept)}/{len(lines)} lines{suffix}]"
        while len(kept) > 1 and len(("\n".join(kept + [footer])).encode("utf-8")) > max_bytes:
            kept.pop()
            footer = f"[TRUNCATED: showed {len(kept)}/{len(lines)} lines{suffix}]"
        if len(kept) == 1 and len(("\n".join(kept + [footer])).encode("utf-8")) > max_bytes:
            avail_single = max_bytes - len(footer.encode("utf-8")) - 1
            if avail_single > 8 and max_lines >= 2:
                kept[0] = _clip_utf8_bytes(kept[0], avail_single)
            else:
                kept.pop()
                footer = f"[TRUNCATED: showed 0/{len(lines)} lines{suffix}]"
        if len(footer.encode("utf-8")) > max_bytes:
            footer = _clip_utf8_bytes(footer, max_bytes)
        kept.append(footer)
    elif omitted_hint:
        note = f"[{omitted_hint}]"
        if len(("\n".join(kept + [note])).encode("utf-8")) <= max_bytes and len(kept) < max_lines:
            kept.append(note)

    return "\n".join(kept)


def _is_link_or_junction(path: Path) -> bool:
    is_junc = getattr(os.path, "isjunction", None)
    if callable(is_junc) and is_junc(path):
        return True
    try:
        st = path.lstat()
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    tag = getattr(st, "st_reparse_tag", 0)
    return tag in (
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
    )


def _dir_identity(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    if st.st_dev and st.st_ino:
        return (st.st_dev, st.st_ino)
    return None


def _iter_files(root: Path) -> Iterator[Path]:
    if not root.exists():
        raise FileNotFoundError(f"Path not found: {root}")
    if root.is_file():
        yield root
        return
    visited: set[tuple[int, int]] = set()
    root_id = _dir_identity(root)
    if root_id is not None:
        visited.add(root_id)
    queue: deque[Path] = deque([root])
    while queue:
        current = queue.popleft()
        try:
            with os.scandir(current) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError:
            continue
        subdirs: list[Path] = []
        for entry in entries:
            entry_path = Path(entry.path)
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if entry.name in SKIP_DIRS or _is_link_or_junction(entry_path):
                    continue
                ident = _dir_identity(entry_path)
                if ident is not None:
                    if ident in visited:
                        continue
                    visited.add(ident)
                subdirs.append(entry_path)
            else:
                yield entry_path
        for sub in subdirs:
            queue.append(sub)


def _is_binary_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def cmd_search(
    pattern: str,
    path: str = ".",
    ignore_case: bool = False,
    context_lines: int = 0,
    max_matches: int = 50,
    max_bytes: int = 8192,
    max_lines: int = 120,
    stdin_text: str | None = None,
) -> str:
    """Regex search across a file, directory tree, or stdin with bounded output."""
    flags = re.IGNORECASE if ignore_case else 0
    regex = re.compile(pattern, flags)
    out_lines: list[str] = []
    match_count = 0
    hit_limit = False

    def scan_text(label: str, text: str) -> None:
        nonlocal match_count, hit_limit
        lines = text.splitlines()
        emitted_idx: set[int] = set()
        for i, line in enumerate(lines):
            if regex.search(line):
                match_count += 1
                lo = max(0, i - context_lines)
                hi = min(len(lines), i + context_lines + 1)
                for k in range(lo, hi):
                    if k not in emitted_idx:
                        emitted_idx.add(k)
                        sep = ":" if k == i else "-"
                        out_lines.append(f"{label}{sep}{k + 1}{sep} {lines[k]}")
                if match_count >= max_matches:
                    hit_limit = True
                    return

    if path == "-":
        text = stdin_text if stdin_text is not None else sys.stdin.read()
        scan_text("<stdin>", text)
    else:
        target = Path(path)
        for file_path in _iter_files(target):
            if hit_limit:
                break
            try:
                with file_path.open("rb") as handle:
                    head = handle.read(4096)
                    if _is_binary_bytes(head):
                        continue
                    raw = head + handle.read()
            except OSError:
                continue
            label = file_path.name if target.is_file() else str(file_path.relative_to(target))
            scan_text(label, raw.decode("utf-8", errors="replace"))

    if not out_lines:
        return "No matches."
    hint = f"matched>={match_count}" if hit_limit else f"matches={match_count}"
    return enforce_output_budget(out_lines, max_bytes=max_bytes, max_lines=max_lines, omitted_hint=hint)


def cmd_slice(
    path: str,
    start: int,
    end: int,
    max_bytes: int = 8192,
    max_lines: int = 120,
) -> str:
    """Return 1-based inclusive numbered lines from path within budget."""
    if start < 1 or end < start:
        raise ValueError("Require 1 <= start <= end.")
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    end_idx = min(len(lines), end)
    sliced = [f"{idx}: {lines[idx - 1]}" for idx in range(start, end_idx + 1)]
    if not sliced:
        return "Empty slice."
    return enforce_output_budget(
        sliced,
        max_bytes=max_bytes,
        max_lines=max_lines,
        omitted_hint=f"total_file_lines={len(lines)}",
    )


def _resolve_json_query(data: Any, query: str) -> Any:
    if not query:
        return data
    cur = data
    for part in query.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            cur = cur[part]
        else:
            raise KeyError(f"Cannot traverse '{part}' into {type(cur).__name__}")
    return cur


def _describe_value(val: Any) -> str:
    if isinstance(val, dict):
        return f"dict[{len(val)}]"
    if isinstance(val, list):
        return f"list[{len(val)}]"
    if isinstance(val, str):
        return f"str[{len(val)}]"
    return type(val).__name__


def cmd_json(
    path: str,
    query: str = "",
    keys_only: bool = False,
    max_items: int = 20,
    max_bytes: int = 8192,
    max_lines: int = 120,
    stdin_text: str | None = None,
) -> str:
    """Extract a JSON path or compact structural summary without dumping full payloads."""
    raw_text = (
        stdin_text if (path == "-" and stdin_text is not None)
        else sys.stdin.read() if path == "-"
        else Path(path).read_text(encoding="utf-8", errors="replace")
    )
    data = json.loads(raw_text)
    target = _resolve_json_query(data, query)

    lines: list[str] = []
    if keys_only:
        lines.append(f"type: {_describe_value(target)}")
        if isinstance(target, dict):
            for k in list(target.keys())[:max_items]:
                lines.append(f"- {k}: {_describe_value(target[k])}")
        elif isinstance(target, list):
            for idx, item in enumerate(target[:max_items]):
                if isinstance(item, dict):
                    key_desc = ", ".join(f"{k}:{_describe_value(v)}" for k, v in list(item.items())[:10])
                    lines.append(f"[{idx}] {{{key_desc}}}")
                else:
                    lines.append(f"[{idx}] {_describe_value(item)}")
        else:
            lines.append(json.dumps(target))
    else:
        if isinstance(target, list):
            lines = [json.dumps(item, ensure_ascii=False) for item in target[:max_items]]
            if len(target) > max_items:
                lines.append(f"... ({len(target) - max_items} more items)")
        elif isinstance(target, dict):
            lines = json.dumps(target, indent=2, ensure_ascii=False).splitlines()
        else:
            lines = [json.dumps(target, ensure_ascii=False)]

    return enforce_output_budget(lines, max_bytes=max_bytes, max_lines=max_lines)


def cmd_summarize_log(
    path: str,
    tail: int = 20,
    errors_only: bool = False,
    max_bytes: int = 8192,
    max_lines: int = 120,
    stdin_text: str | None = None,
) -> str:
    """Collapse repeated log lines, extract error signals, and include tail within budget."""
    raw_text = (
        stdin_text if (path == "-" and stdin_text is not None)
        else sys.stdin.read() if path == "-"
        else Path(path).read_text(encoding="utf-8", errors="replace")
    )
    raw_lines = [ln.rstrip("\r\n") for ln in raw_text.splitlines() if ln.strip()]
    if not raw_lines:
        return "Empty log."

    collapsed: list[str] = []
    prev: str | None = None
    run_len = 0
    for ln in raw_lines:
        if ln == prev:
            run_len += 1
        else:
            if prev is not None:
                collapsed.append(f"(x{run_len}) {prev}" if run_len > 1 else prev)
            prev = ln
            run_len = 1
    if prev is not None:
        collapsed.append(f"(x{run_len}) {prev}" if run_len > 1 else prev)

    error_hits = [ln for ln in collapsed if ERROR_LINE_RE.search(ln)]
    if errors_only:
        out_lines = [f"[LOG SUMMARY] total={len(raw_lines)} collapsed={len(collapsed)} errors={len(error_hits)}"]
        out_lines.extend(error_hits or ["No error/warning lines matched."])
    else:
        out_lines = [f"[LOG SUMMARY] total={len(raw_lines)} collapsed={len(collapsed)} errors={len(error_hits)}"]
        if error_hits:
            out_lines.append("-- Errors/Warnings --")
            out_lines.extend(error_hits)
        if tail > 0:
            out_lines.append(f"-- Tail ({min(tail, len(collapsed))}) --")
            out_lines.extend(collapsed[-tail:])

    return enforce_output_budget(out_lines, max_bytes=max_bytes, max_lines=max_lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Output-capped pre-filter for agent context savings.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search")
    p_search.add_argument("--pattern", required=True)
    p_search.add_argument("--path", default=".")
    p_search.add_argument("--ignore-case", action="store_true")
    p_search.add_argument("--context-lines", type=int, default=0)
    p_search.add_argument("--max-matches", type=int, default=50)
    p_search.add_argument("--max-bytes", type=int, default=8192)
    p_search.add_argument("--max-lines", type=int, default=120)

    p_slice = sub.add_parser("slice")
    p_slice.add_argument("--path", required=True)
    p_slice.add_argument("--start", type=int, required=True)
    p_slice.add_argument("--end", type=int, required=True)
    p_slice.add_argument("--max-bytes", type=int, default=8192)
    p_slice.add_argument("--max-lines", type=int, default=120)

    p_json = sub.add_parser("json")
    p_json.add_argument("--path", default="-")
    p_json.add_argument("--query", default="")
    p_json.add_argument("--keys-only", action="store_true")
    p_json.add_argument("--max-items", type=int, default=20)
    p_json.add_argument("--max-bytes", type=int, default=8192)
    p_json.add_argument("--max-lines", type=int, default=120)

    p_log = sub.add_parser("summarize-log")
    p_log.add_argument("--path", default="-")
    p_log.add_argument("--tail", type=int, default=20)
    p_log.add_argument("--errors-only", action="store_true")
    p_log.add_argument("--max-bytes", type=int, default=8192)
    p_log.add_argument("--max-lines", type=int, default=120)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "search":
            print(cmd_search(args.pattern, args.path, args.ignore_case, args.context_lines, args.max_matches, args.max_bytes, args.max_lines))
        elif args.cmd == "slice":
            print(cmd_slice(args.path, args.start, args.end, args.max_bytes, args.max_lines))
        elif args.cmd == "json":
            print(cmd_json(args.path, args.query, args.keys_only, args.max_items, args.max_bytes, args.max_lines))
        else:
            print(cmd_summarize_log(args.path, args.tail, args.errors_only, args.max_bytes, args.max_lines))
    except (FileNotFoundError, OSError, json.JSONDecodeError, KeyError, IndexError, ValueError, re.error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
