# Learned Tool Efficiency Cache

<!-- Managed by scripts/learned_cache.py. Hard caps: <=30 entries, <=250 lines. -->

## codegraph-explore
- status: win
- method: codegraph-lsp
- verification: exec:codegraph --help
- updated: 2026-12-07
- hits: 1
- saved: ~10-20 file reads -> 1 call
- rule: Query codegraph_explore or codegraph explore first when .codegraph exists; report missing indexes explicitly per codegraph_priority.md.

## windows-shell-cli
- status: anti-pattern
- method: script-prefilter
- verification: exec:python scripts/probe_context.py
- updated: 2026-12-07
- hits: 1
- saved: avoids failed turns
- rule: Never invoke rg, jq, sg, or fd unless probe_context reports them true; default to python scripts/prefilter.py on Windows.
