# Code Graphs & LSP Symbols

Structural symbol navigation replaces 10–20 sequential grep-and-read turns with 1–2 targeted calls.

## Priority Order

1. **CodeGraph first (when `.codegraph/` exists):**
   - Antigravity MCP: read `codegraph_explore.json` once, then call `codegraph_explore` (pass `projectPath` for monorepo/nested projects).
   - CLI fallback: `codegraph explore "<symbol or question>"`.
   - Returns verbatim line-numbered symbol source + call paths + blast radius in one round-trip.
2. **Alignment with `codegraph_priority.md`:**
   - Check `probe_context.py` `workspace.has_codegraph_index` first.
   - If `has_codegraph_index` is `false`, **subagents MUST explicitly report the missing `.codegraph/` index** to the orchestrator and use bounded `prefilter.py` / `StartLine`–`EndLine` slicing as controlled fallback (never run `codegraph init` unprompted).
3. **LSP & AST RepoMaps (cross-harness):**
   - Prefer semantic LSP tools (`find_symbol`, references, definitions, `rename_symbol` as in Serena) over fragile regex search-and-replace on multi-file refactors.
   - For broad architectural orientation in huge repos without CodeGraph, use a Tree-sitter + PageRank repo map (~1k token budget, Aider pattern) rather than reading directory trees file by file.

## When NOT to Use

- Do not call `codegraph_explore` blindly when `probe_context` already reported `has_codegraph_index: false` and no external `projectPath` applies.
- Do not use symbol lookups for unstructured text, JSON telemetry payloads, or log files—route those to `references/script-prefilters.md`.
