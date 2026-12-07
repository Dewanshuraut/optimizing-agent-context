# Context Compaction, Observation Masking & Subagent Isolation

Long trajectories (15–50+ turns) degrade from **context rot** and rising input cost. Naive LLM summarization adds ~7% latency/cost and loses exact error details (JetBrains Research, *The Complexity Trap*).

## Core Rules

1. **Prevent raw payloads before they land (Scratch Offloading):**
   - Redirect verbose test/build logs to files (`> test.log 2>&1`) and inspect via `prefilter.py summarize-log` or `tail`. Keep only lightweight file pointers in chat.
2. **Prefer Deterministic Observation Masking over LLM Summarization:**
   - Replace stale raw tool observations outside a recent sliding window with compact placeholders (`[Observed <path>: 2 failures at lines 40, 88]`) while keeping reasoning and recent turns verbatim for format stability.
   - Example pattern: ephemeral turn-history managers collapse turn $t$ injected context chunks into `[Referenced: <source>#<section>]` before turn $t+1$.
3. **Preserve KV-Cache Prefixes (Block Compaction):**
   - Never rewrite/truncate earlier prefix turns on *every* single turn (that invalidates prompt caches and inflates TTFT). Compact only at **block thresholds** (e.g., when phase work completes or context exceeds ~60–70% capacity).
4. **Subagent Context Isolation (Anthropic / Antigravity Pattern):**
   - Delegate noisy multi-file sweeps, broad docs exploration, or parallel independent checks to `research` / `self` subagents (`invoke_subagent`) with a strict return contract (`<= 500` words + exact file:line citations).

## When NOT to Use

- Do not spawn a subagent for a single known-file read or 1–2 targeted commands (subagent startup overhead costs more time than doing it inline).
- Do not run LLM compaction over an active debugging stack trace you still need verbatim.
