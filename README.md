# optimizing-agent-context

A portable, zero-dependency agent skill and stdlib Python toolkit for reducing **token consumption and wall-clock latency** across coding, research, and MCP-orchestration sessions—without breaking prompt/KV caches or polluting shared instructions.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)
![Dependencies: None](https://img.shields.io/badge/Dependencies-stdlib%20only-2EA44F.svg)

---

## Why This Exists

Coding and research agents routinely waste thousands of tokens and dozens of round-trips by:
- Eagerly loading every MCP tool schema across multiple servers (`30–60k+` tokens).
- Calling `rg`, `jq`, `sg`, or `fd` on environments (especially Windows) where those binaries are missing.
- Reading full files or minified single-line `.json`/`.js` bundles instead of targeted line ranges or structured projections.
- Rewriting earlier prompt prefixes mid-run, invalidating KV/prompt caches and inflating time-to-first-token (TTFT).
- Appending unverified tips directly into `SKILL.md`, growing always-on context over time.

`optimizing-agent-context` solves this with a frozen, progressive-disclosure `SKILL.md`, branch-loaded `references/*.md`, and three cross-platform Python 3.10+ standard-library scripts.

---

## Workflow Overview

```text
1. Probe (<200ms) ──▶ probe_context.py (OS, CLIs, .codegraph/, MCP counts, cached_tools)
        │
2. Cache Check    ──▶ learned_cache.py get --tool <id> (research online only on miss/stale)
        │
3. Route Method   ──▶ Load only the matching references/*.md branch; keep prefix static
        │
4. Self-Learn     ──▶ Verify via exec:<cmd> or 2+ docs:<urls> ──▶ learned_cache.py upsert
```

### Routing Matrix

| Condition | Action & Reference | Built-in Guard |
| :--- | :--- | :--- |
| Multi-tool MCP servers | [references/deferred-mcp.md](references/deferred-mcp.md) | Read only needed `<tool>.json`; batch via Code Mode; keep prefix static |
| `.codegraph/` or LSP refactors | [references/codegraph-lsp.md](references/codegraph-lsp.md) | Skip `codegraph_explore.json` when `has_codegraph_index` is `false` |
| Big logs, minified JSON, missing CLIs | [references/script-prefilters.md](references/script-prefilters.md) | Filter via `scripts/prefilter.py` (capped at `<=8192` bytes, `<=120` lines) |
| Known line spans or huge PDFs/docs | [references/rag-extraction.md](references/rag-extraction.md) | Skip Vector RAG on small or freshly edited code |
| `>15` turns or noisy exploration | [references/compaction-masking.md](references/compaction-masking.md) | Deterministic observation masking, block compaction & subagent isolation |
| Recurring multi-step workflows | [references/skill-playbooks.md](references/skill-playbooks.md) | Offload only repeatable workflows; keep single-tool rules in cache |
| Unfamiliar tool bottleneck / cache miss | [references/self-learning-protocol.md](references/self-learning-protocol.md) | `SKILL.md` stays frozen; `learned-tools.md` capped at `<=30` entries / `<=250` lines |

---

## Installation

### Option 1: Skills CLI (`skills.sh`)

Install into the current project workspace (or add `-g` to install globally):

```bash
npx skills add Dewanshuraut/optimizing-agent-context
```

### Option 2: Direct Workspace or Global Install (`git clone`)

Clone into the skills directory supported by your agent harness:

- **Antigravity / Codex / Gemini CLI (workspace):** `.agents/skills/optimizing-agent-context/`
- **Claude Code (workspace):** `.claude/skills/optimizing-agent-context/`
- **Global user config:** `~/.gemini/config/skills/optimizing-agent-context/` or `~/.agents/skills/optimizing-agent-context/`

```bash
git clone https://github.com/Dewanshuraut/optimizing-agent-context.git .agents/skills/optimizing-agent-context
```

### Optional: Zero-Turn `SessionStart` Hook (Antigravity)

To automatically inject the environment probe at turn 0 without spending an extra tool call, see [references/hooks-template.md](references/hooks-template.md) for a ready-to-use `.agents/hooks.json` configuration.

---

## Bundled Scripts & CLI Usage

All scripts require **Python 3.10+** and use the **standard library only**.

### 1. Environment & Index Probe (`scripts/probe_context.py`)

Collects OS, shell hint, CLI availability (`python`, `git`, `uv`, `codegraph`, `rg`, `jq`, `sg`, `fd`), `.codegraph/` and `.git` presence, bounded workspace file count, MCP server tool counts (without reading schemas), and `learned-tools.md` index state.

```bash
python scripts/probe_context.py --target .
```

Hook mode (reads `cwd` / `workspacePaths` JSON from `stdin` and outputs Antigravity `injectSteps` JSON):

```bash
python scripts/probe_context.py --hook-session-start
```

### 2. Cross-Platform Pre-Filter (`scripts/prefilter.py`)

Replaces unprobed `rg`/`jq`/`head` calls with deterministic, UTF-8 byte- and line-capped output (`--max-bytes 8192`, `--max-lines 120` by default) that safely skips vendor directories, binary files, symlinks, and NTFS junctions.

```bash
# Regex search across a directory or file (or `--path -` for stdin)
python scripts/prefilter.py search --pattern "ERROR|Timeout" --path . --max-matches 30

# Inclusive 1-based line slice
python scripts/prefilter.py slice --path scripts/prefilter.py --start 1 --end 80

# Inspect huge or minified JSON by dot/index path without reading the whole file
python scripts/prefilter.py json --path package.json --query "scripts" --keys-only

# Run-length collapse duplicate log lines, surface errors/warnings, and show tail
python scripts/prefilter.py summarize-log --path app.log --tail 20
```

### 3. Verification-Gated Self-Learning Cache (`scripts/learned_cache.py`)

Manages [references/learned-tools.md](references/learned-tools.md) deterministically while enforcing:
- Strict verification proof: `exec:<command_or_evidence>` or `docs:<url1>,<url2>` (at least 2 distinct sources).
- Single-line rule (`<=240` chars) and optional savings note (`<=60` chars).
- Hard bounds (`<=30` entries, `<=250` lines) with automatic eviction of lowest `(hits, updated)` entries.
- Automatic `>60`-day staleness flagging.

```bash
# List cached rules (add --json for machine-readable output)
python scripts/learned_cache.py list

# Fetch a single cached rule
python scripts/learned_cache.py get --tool codegraph-explore

# Upsert a verified optimization or anti-pattern
python scripts/learned_cache.py upsert \
  --tool "example-cli" \
  --status win \
  --method script-prefilter \
  --verification "exec:example-cli --fields id --limit 10" \
  --saved "~90% output bytes" \
  --rule "Pass --fields id --limit 10 on list subcommands to avoid unbounded JSON dumps."

# Validate cache schema and bounds
python scripts/learned_cache.py validate
```

---

## Repository Structure

```text
optimizing-agent-context/
├── SKILL.md                             # Frozen entrypoint & 4-phase routing table
├── README.md                            # Project documentation & CLI reference
├── LICENSE                              # MIT License
├── .gitignore
├── references/                          # On-demand branch guides & learned cache
│   ├── codegraph-lsp.md
│   ├── compaction-masking.md
│   ├── deferred-mcp.md
│   ├── hooks-template.md
│   ├── learned-tools.md                 # Bounded verified tool cache (<=30 entries)
│   ├── rag-extraction.md
│   ├── script-prefilters.md
│   ├── self-learning-protocol.md
│   └── skill-playbooks.md
├── scripts/                             # Zero-dependency Python 3.10+ stdlib tools
│   ├── learned_cache.py
│   ├── prefilter.py
│   └── probe_context.py
└── tests/                               # Standard-library unittest suite
    ├── test_learned_cache.py
    ├── test_prefilter.py
    └── test_probe_context.py
```

---

## Verification & Testing

Run the full test suite and script checks locally (with `python` or `uv run python`):

```bash
python -m unittest discover -s tests -v
python scripts/learned_cache.py validate
python scripts/probe_context.py --target .
```

---

## License

Copyright (c) 2026 Dewanshuraut — released under the [MIT License](LICENSE).

- **Permissions:** Free to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the software and documentation.
- **Condition:** Include the original copyright notice and permission notice in all copies or substantial portions of the software.
- **Warranty & Liability:** Provided "as is", without warranty of any kind, express or implied. See [LICENSE](LICENSE) for the full legal text.
