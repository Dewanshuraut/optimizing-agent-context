# Deferred / Lazy MCP Tool Loading

Eagerly loading all MCP schemas across multiple servers (e.g., 30–60k+ tokens across GitHub, Slack, KiCad, DevTools) wastes context and degrades tool-selection accuracy once active tools pass ~30–50.

## Rules

1. **List names before reading schemas.** Use `probe_context.py` or a directory listing (`mcp/<server>/`) to see tool filenames without opening JSON payloads.
2. **Read only the target `<tool>.json`.** Load the 1–3 tool schemas required for the current step, never all sibling tools in a server directory.
3. **Skip empty schema reads.** If `probe_context.py` shows `.codegraph/` is `false` for the target workspace, do not read `codegraph_explore.json` unless passing another `projectPath` that has `.codegraph/`.
4. **Batch via Code Mode / Programmatic Tool Calling.** When chaining 3+ tool operations, pagination, or filtering (Anthropic PTC / Cloudflare Code Mode), execute a single script/sandbox batch rather than ping-ponging large JSON payloads through chat turns.
5. **Protect the KV-cache prefix.** Keep system prompts and top-level tool declarations static during a run; deleting or rewriting tool schemas mid-session invalidates prefix caching and multiplies TTFT latency and cost (Manus).

## Harness Mapping

- **Antigravity:** Read `<appDataDir>\mcp\<serverName>\<toolName>.json` (and `instructions.md` if present) on demand right before `call_mcp_tool`.
- **Custom Python Agents:** Use a lightweight BM25/semantic `search_tools()` retriever instead of injecting every tool schema into the static prompt.

## When NOT to Use

- Do not add a search round-trip if the exact tool schema is already in your context or only 1–2 small built-in tools exist.
