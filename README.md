# optimizing-agent-context

A portable, zero-dependency agent skill (`SKILL.md` + `references/` + stdlib Python `scripts/`) for cutting **both token consumption and wall-clock latency** across coding, research, and MCP-orchestration sessions—with bounded, verification-gated self-learning.

## What It Covers

1. **Context-First Probing (`scripts/probe_context.py`)** — One `<200ms` check for OS/shell, installed CLIs (`python`, `git`, `uv`, `codegraph`, `rg`, `jq`, `sg`, `fd`), `.codegraph/` index presence, MCP server counts, and cached tool rules.
2. **Deferred / Lazy MCP Tool Loading** — Read only needed `<tool>.json` schemas on demand, batch via Code Mode, and keep prompt/KV-cache prefixes static.
3. **Code Graphs & LSP Symbols** — Prioritize `codegraph_explore`, LSP symbol tools, and Tree-sitter repo maps over sequential full-file reads.
4. **`.py` / Shell Scripts & Pre-Filters (`scripts/prefilter.py`)** — Cross-platform, output-capped (`<=8192` bytes, `<=120` lines) `search`, `slice`, `json`, and `summarize-log` helpers that work even on Windows machines missing `rg`/`jq`/`sg`/`fd`.
5. **RAG / Targeted Extraction** — `StartLine`/`EndLine` slicing for exact code ranges; hybrid RAG reserved for large unstructured docs/PDFs (and skipped on small/fresh code).
6. **Context Compaction, Masking & Subagent Isolation** — Deterministic observation masking + scratch offloading + block-level compaction (KV-cache safe) + subagent isolation.
7. **Playbooks / Skills & Zero-Feedback Self-Learning (`scripts/learned_cache.py`)** — Cache-miss web research + strict `exec:` or 2-source `docs:` verification gate before writing to `references/learned-tools.md` (`<=30` entries, `<=250` lines, keeping `SKILL.md` frozen).

## Install Into Any Workspace or Agent

### Option 1: Skills CLI (`skills.sh`)
```bash
npx skills add Dewanshuraut/optimizing-agent-context
```
*(Add `-g` to install globally instead of project-local.)*

### Option 2: Direct Workspace Install (`git clone` or copy)
Drop this directory into your agent's workspace skills folder:
- **Antigravity / Codex / Gemini CLI (project workspace):** `.agents/skills/optimizing-agent-context/`
- **Claude Code (project workspace):** `.claude/skills/optimizing-agent-context/`
- **Global user config:** `~/.gemini/config/skills/optimizing-agent-context/` or `~/.agents/skills/optimizing-agent-context/`

Example:
```bash
git clone https://github.com/Dewanshuraut/optimizing-agent-context.git .agents/skills/optimizing-agent-context
```

## Optional: Zero-Turn `SessionStart` Hook (Antigravity)

See [references/hooks-template.md](references/hooks-template.md) to auto-inject the environment probe at turn 0 via `.agents/hooks.json`.

## Verify Locally

Requires Python 3.10+ (standard library only, zero external packages):

```bash
python -m unittest discover -s tests -v
python scripts/learned_cache.py validate
python scripts/probe_context.py --target .
```
