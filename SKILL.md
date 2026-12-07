---
name: optimizing-agent-context
description: Use when exploring large codebases, querying many MCP tools, inspecting big logs or minified JSON, hitting token or latency bloat, using unfamiliar CLI tools, or capturing verified efficiency rules without user feedback.
---

# Optimizing Agent Context

Cut **both tokens and wall-clock latency** without breaking prompt/KV caches. Follow the four phases in order; load `references/*.md` only for the active branch.

## 1. Probe Context First (1 Call)

Skip only if a `SessionStart` probe already injected context ([hooks-template.md](references/hooks-template.md)). Otherwise run:

```bash
python "<skill_dir>/scripts/probe_context.py" --target "<workspace>"
```

**Violating the letter is violating the spirit:** never invoke `rg`, `jq`, `sg`, or `fd` unless `probe_context.py` reports `true`, and never open `codegraph_explore.json` when `has_codegraph_index` is `false` (unless querying another `projectPath` that has `.codegraph/`).

## 2. Cache Check & Cache-Miss Research

- If a target tool appears in `cached_tools`, fetch only its rule: `python "...\scripts\learned_cache.py" get --tool <tool_id>`.
- Run online research (`search_web`) **only** when an unfamiliar tool/MCP causes a bottleneck, a matched rule is `stale: true`, or the user requests a refresh. See [self-learning-protocol.md](references/self-learning-protocol.md).

## 3. Select the Best Method (Never Stack Blindly)

Keep system prompts and loaded tool prefixes static mid-run to preserve KV caching. Route to the single highest-leverage method(s) first:

| Context Condition | Action & Reference | Explicit Guard |
| :--- | :--- | :--- |
| Multi-tool MCP servers | [deferred-mcp.md](references/deferred-mcp.md) | Read only needed `<tool>.json`; batch via Code Mode |
| `.codegraph/` or LSP refactor | [codegraph-lsp.md](references/codegraph-lsp.md) | Subagents report missing `.codegraph/` per `codegraph_priority.md` |
| Logs, huge/minified JSON, missing CLIs | [script-prefilters.md](references/script-prefilters.md) | Filter via `scripts/prefilter.py` (`<=8KB`, `<=120 lines`) |
| Known line spans or huge PDFs/docs | [rag-extraction.md](references/rag-extraction.md) | Skip Vector RAG on small or freshly edited code |
| >15 turns or noisy exploration | [compaction-masking.md](references/compaction-masking.md) | Prefer deterministic observation masking + subagents |
| Recurring multi-step workflow | [skill-playbooks.md](references/skill-playbooks.md) | Cross-reference `writing-skills` & `writing-for-agents` |

## 4. Zero-Feedback Self-Learning

Keep `SKILL.md` **frozen**. Persist verified wins or bloat traps *only* through `scripts/learned_cache.py upsert` (`<=30` entries, `<=250` lines) after passing `exec:<cmd>` (`exit 0` + measurable savings) or `docs:<url1>,<url2>` (2+ primary sources), scoped strictly to tested subcommands.

## Red Flags & Rationalizations — STOP

| Excuse | Reality |
| :--- | :--- |
| "Urgent deadline — just run `rg`/`jq` or read lines 1–40" | Unprobed `rg`/`jq` fails on Windows; line 1 of minified JSON dumps up to 46 KB. Run `probe_context.py` + `prefilter.py` (<0.3s). |
| "Read `codegraph_explore.json` or extra schemas just in case" | `probe_context.py` already lists `has_codegraph_index` and server tool counts; skip unused schemas. |
| "Split grep, line count, and checks across 6 commands" | Batch workspace checks into 1 probe + 1 `prefilter.py` call. |
| "Jot `# unverified` flag tip in `SKILL.md` before dinner" | Pollutes shared context. Verify via `exec:` or 2+ `docs:` and upsert to `learned-tools.md`, or drop it. |
| "One subcommand worked — write `Always pass --flag`" | Overgeneralizes. Scope the rule to the exact verified subcommand/version. |
