"""Deterministic validator, upserter, and cap-enforcing store for learned-tools.md."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ALLOWED_METHODS: tuple[str, ...] = (
    "deferred-mcp",
    "codegraph-lsp",
    "script-prefilter",
    "rag-extraction",
    "compaction-masking",
    "subagent-isolation",
    "skill-playbook",
)
ALLOWED_STATUSES: tuple[str, ...] = ("win", "anti-pattern")
TOOL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DEFAULT_CACHE_PATH = Path(__file__).resolve().parents[1] / "references" / "learned-tools.md"
CACHE_HEADER = (
    "# Learned Tool Efficiency Cache\n\n"
    "<!-- Managed by scripts/learned_cache.py. Hard caps: <=30 entries, <=250 lines. -->\n"
)


def _today_str(today: str | None = None) -> str:
    return today if today else dt.date.today().isoformat()


def is_stale(updated: str, stale_days: int = 60, today: str | None = None) -> bool:
    """Return True when updated ISO date is older than stale_days from today."""
    try:
        updated_date = dt.date.fromisoformat(updated.strip())
        ref_date = dt.date.fromisoformat(_today_str(today))
    except ValueError:
        return True
    return (ref_date - updated_date).days > stale_days


def _check_single_line(value: str, field_name: str, max_len: int) -> None:
    if "\n" in value or "\r" in value:
        raise ValueError(f"{field_name} must be single-line without newlines.")
    if len(value.strip()) == 0:
        raise ValueError(f"{field_name} must not be empty.")
    if len(value) > max_len:
        raise ValueError(f"{field_name} exceeds {max_len} characters ({len(value)}).")


def validate_entry_fields(
    tool_id: str,
    status: str,
    method: str,
    verification: str,
    rule: str,
    saved: str = "",
) -> None:
    """Validate all fields for a learned-tools entry before persistence."""
    if not TOOL_ID_RE.match(tool_id):
        raise ValueError(f"Invalid tool_id '{tool_id}'; expected lowercase alphanumeric/hyphen/underscore.")
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status '{status}'; allowed: {ALLOWED_STATUSES}.")
    if method not in ALLOWED_METHODS:
        raise ValueError(f"Invalid method '{method}'; allowed: {ALLOWED_METHODS}.")
    _check_single_line(verification, "verification", 240)
    if verification.startswith("exec:"):
        if not verification[5:].strip():
            raise ValueError("exec: verification requires a non-empty command or evidence string.")
    elif verification.startswith("docs:"):
        sources = [s.strip() for s in verification[5:].split(",") if s.strip()]
        if len(set(sources)) < 2:
            raise ValueError("docs: verification requires at least 2 distinct comma-separated sources.")
    else:
        raise ValueError("verification must start with 'exec:' or 'docs:'.")
    _check_single_line(rule, "rule", 240)
    if saved:
        _check_single_line(saved, "saved", 60)


def parse_cache(
    cache_path: Path,
    stale_days: int = 60,
    today: str | None = None,
) -> list[dict[str, Any]]:
    """Parse canonical entries from learned-tools.md without failing on missing files."""
    if not cache_path.exists():
        return []
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw_line in cache_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            if current is not None:
                current["stale"] = is_stale(current.get("updated", ""), stale_days, today)
                entries.append(current)
            current = {
                "tool_id": line[3:].strip(),
                "status": "",
                "method": "",
                "verification": "",
                "updated": "",
                "hits": 1,
                "saved": "",
                "rule": "",
            }
            continue
        if current is not None and line.startswith("- ") and ":" in line:
            key, val = line[2:].split(":", 1)
            k = key.strip()
            v = val.strip()
            if k == "hits":
                try:
                    current["hits"] = int(v)
                except ValueError:
                    current["hits"] = 0
            elif k in current:
                current[k] = v
    if current is not None:
        current["stale"] = is_stale(current.get("updated", ""), stale_days, today)
        entries.append(current)
    return entries


def _render_entry(entry: dict[str, Any]) -> str:
    lines = [
        f"## {entry['tool_id']}",
        f"- status: {entry['status']}",
        f"- method: {entry['method']}",
        f"- verification: {entry['verification']}",
        f"- updated: {entry['updated']}",
        f"- hits: {entry['hits']}",
    ]
    if entry.get("saved"):
        lines.append(f"- saved: {entry['saved']}")
    lines.append(f"- rule: {entry['rule']}")
    return "\n".join(lines)


def _render_cache(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return CACHE_HEADER
    body = "\n\n".join(_render_entry(e) for e in entries)
    return f"{CACHE_HEADER}\n{body}\n"


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def upsert_entry(
    cache_path: Path,
    tool_id: str,
    status: str,
    method: str,
    verification: str,
    rule: str,
    saved: str = "",
    max_entries: int = 30,
    max_lines: int = 250,
    today: str | None = None,
) -> dict[str, Any]:
    """Validate and upsert a tool entry, evicting lowest-utility entries when caps trigger."""
    validate_entry_fields(tool_id, status, method, verification, rule, saved)
    now_date = _today_str(today)
    entries = parse_cache(cache_path, today=now_date)
    by_id = {e["tool_id"]: e for e in entries}

    if tool_id in by_id:
        existing = by_id[tool_id]
        hits = int(existing.get("hits", 1)) + 1
        final_saved = saved or existing.get("saved", "")
    else:
        hits = 1
        final_saved = saved

    updated_entry: dict[str, Any] = {
        "tool_id": tool_id,
        "status": status,
        "method": method,
        "verification": verification,
        "updated": now_date,
        "hits": hits,
        "saved": final_saved,
        "rule": rule.strip(),
        "stale": False,
    }
    by_id[tool_id] = updated_entry
    merged = list(by_id.values())

    while len(merged) > max_entries or len(_render_cache(merged).splitlines()) > max_lines:
        evict_candidates = [e for e in merged if e["tool_id"] != tool_id]
        if not evict_candidates:
            raise ValueError("Cannot satisfy max_lines cap for a single entry.")
        victim = min(evict_candidates, key=lambda e: (int(e.get("hits", 1)), e.get("updated", "")))
        merged.remove(victim)

    merged.sort(key=lambda e: (-int(e.get("hits", 1)), e["tool_id"]))
    _atomic_write_text(cache_path, _render_cache(merged))
    return updated_entry


def validate_cache(
    cache_path: Path,
    max_entries: int = 30,
    max_lines: int = 250,
) -> tuple[bool, list[str]]:
    """Validate schema, uniqueness, verification gates, and size caps of cache_path."""
    errors: list[str] = []
    if not cache_path.exists():
        return False, [f"Cache file missing: {cache_path}"]
    raw_lines = cache_path.read_text(encoding="utf-8").splitlines()
    if len(raw_lines) > max_lines:
        errors.append(f"Line count {len(raw_lines)} exceeds max_lines={max_lines}.")
    entries = parse_cache(cache_path)
    if len(entries) > max_entries:
        errors.append(f"Entry count {len(entries)} exceeds max_entries={max_entries}.")
    seen: set[str] = set()
    for entry in entries:
        tid = entry["tool_id"]
        if tid in seen:
            errors.append(f"Duplicate tool_id: {tid}")
        seen.add(tid)
        if int(entry.get("hits", 0)) < 1:
            errors.append(f"{tid}: hits must be >= 1.")
        try:
            dt.date.fromisoformat(entry.get("updated", ""))
        except ValueError:
            errors.append(f"{tid}: invalid updated date '{entry.get('updated', '')}'.")
        try:
            validate_entry_fields(
                tid,
                entry.get("status", ""),
                entry.get("method", ""),
                entry.get("verification", ""),
                entry.get("rule", ""),
                entry.get("saved", ""),
            )
        except ValueError as exc:
            errors.append(f"{tid}: {exc}")
    return (len(errors) == 0), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage optimizing-agent-context learned tool cache.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list")
    p_list.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    p_list.add_argument("--stale-days", type=int, default=60)
    p_list.add_argument("--json", action="store_true")

    p_get = sub.add_parser("get")
    p_get.add_argument("--tool", required=True)
    p_get.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    p_get.add_argument("--stale-days", type=int, default=60)

    p_up = sub.add_parser("upsert")
    p_up.add_argument("--tool", required=True)
    p_up.add_argument("--status", choices=ALLOWED_STATUSES, required=True)
    p_up.add_argument("--method", choices=ALLOWED_METHODS, required=True)
    p_up.add_argument("--verification", required=True)
    p_up.add_argument("--rule", required=True)
    p_up.add_argument("--saved", default="")
    p_up.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    p_up.add_argument("--max-entries", type=int, default=30)
    p_up.add_argument("--max-lines", type=int, default=250)

    p_val = sub.add_parser("validate")
    p_val.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    p_val.add_argument("--max-entries", type=int, default=30)
    p_val.add_argument("--max-lines", type=int, default=250)

    args = parser.parse_args(argv)
    if args.cmd == "list":
        entries = parse_cache(args.cache, stale_days=args.stale_days)
        compact = [
            {"tool_id": e["tool_id"], "status": e["status"], "method": e["method"], "hits": e["hits"], "updated": e["updated"], "stale": e["stale"]}
            for e in entries
        ]
        if args.json:
            print(json.dumps(compact))
        else:
            for item in compact:
                stale_tag = " [STALE]" if item["stale"] else ""
                print(f"{item['tool_id']} ({item['status']}, {item['method']}, hits={item['hits']}){stale_tag}")
        return 0

    if args.cmd == "get":
        entries = parse_cache(args.cache, stale_days=args.stale_days)
        match = next((e for e in entries if e["tool_id"] == args.tool), None)
        if not match:
            print(f"Not found: {args.tool}", file=sys.stderr)
            return 1
        print(json.dumps(match))
        return 0

    if args.cmd == "upsert":
        try:
            saved_entry = upsert_entry(
                args.cache,
                args.tool,
                args.status,
                args.method,
                args.verification,
                args.rule,
                saved=args.saved,
                max_entries=args.max_entries,
                max_lines=args.max_lines,
            )
        except ValueError as exc:
            print(f"Validation error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(saved_entry))
        return 0

    ok, errors = validate_cache(args.cache, max_entries=args.max_entries, max_lines=args.max_lines)
    if ok:
        print("VALID")
        return 0
    for err in errors:
        print(f"INVALID: {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
