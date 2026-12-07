# Zero-Feedback Self-Learning Protocol

`SKILL.md` stays **frozen** forever. All autonomous learning goes through `scripts/learned_cache.py` into `references/learned-tools.md` (`<=30` entries, `<=250` lines).

## 1. Cache-Miss Online Research Trigger (Protect Latency)

Run web research (`search_web`) **only** when at least one holds:
1. An unfamiliar tool, MCP server, CLI, or framework causes a token/time bottleneck and is absent from `probe_context.py` `cached_tools`.
2. A matched cached entry is flagged `stale: true` (>60 days old) **and** you are actively using that tool now, or a cached recipe failed.
3. The user explicitly asks to refresh or benchmark methods.

**Never** trigger online research on routine known tasks—that adds 5–15s latency and wastes tokens. Target **primary sources** (official docs, specs, source repos) for batch flags, field selectors, code modes, or pagination limits.

## 2. Zero-Feedback Verification Gate

Without user feedback, you may save an entry **only** if ALL checks pass:
- **Proof (`--verification`):**
  - `exec:<cmd_or_evidence>` — real execution exited `0` and measurably reduced output bytes/lines or turns, OR
  - `docs:<url1>,<url2>` — corroborated by **2+ distinct** primary sources.
- **Scope (`--status` + `--rule`):**
  - `win` (verified optimization) OR `anti-pattern` (verified bloat/failure trap, e.g., missing Windows CLI or unbounded default dump).
  - Single-line rule (`<=240` chars, no `\n`/`\r`), explicitly scoped to the verified subcommand/version—never overgeneralize one passing subcommand into "Always pass X".
  - Optional `--saved` tag (`<=60` chars, e.g., `"~85% bytes / 4 turns"`).

## 3. Deterministic Upsert & Staleness

```bash
# Inspect one matched entry:
python "<skill>/scripts/learned_cache.py" get --tool <tool_id>

# Save verified win or anti-pattern (never edit SKILL.md or learned-tools.md by hand):
python "<skill>/scripts/learned_cache.py" upsert --tool "<tool_id>" --status win --method script-prefilter --verification "exec:tool --fields id --limit 10" --saved "~90% output bytes" --rule "Pass --fields id --limit 10 to avoid 50KB default JSON dump."
```

Entries exceeding `30` items or `250` lines auto-evict lowest `(hits, updated)`. Unverified tips stay in chat or scratch only—never append `# unverified` notes to `SKILL.md`, `AGENTS.md`, or `learned-tools.md`.
