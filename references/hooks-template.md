# Opt-In Antigravity Hooks Template (`hooks.json`)

Use this optional configuration to save an extra round-trip on every new session by running `probe_context.py` automatically at `SessionStart`, and optionally guarding against missing Windows binaries (`rg`/`jq`) or blind full-file reads.

> **Important:** Antigravity hooks run synchronously (`cmd /c` on Windows, `sh -c` on POSIX). Only enable this if `probe_context.py` runs quickly (`<250ms`) on your target workspaces. Add to `.agents/hooks.json` (workspace) or `~/.gemini/config/hooks.json` (global) only when desired.

## Ready-to-Use Template (Workspace-Relative / Cross-Platform)

```json
{
  "optimizing-agent-context": {
    "enabled": true,
    "SessionStart": [
      {
        "type": "command",
        "command": "python .agents/skills/optimizing-agent-context/scripts/probe_context.py --hook-session-start",
        "timeout": 5
      }
    ]
  }
}
```

## Notes on Extending with `PreToolUse`

- Per `agy-customizations` `hooks.md`, `PreToolUse` receives JSON on `stdin` (`toolCall.name`, `toolCall.args`) and can return `{"decision": "deny", "reason": "..."}` (e.g., blocking `rg`/`jq` commands when missing on Windows and suggesting `prefilter.py`).
- Keep `SessionStart` payloads deterministic and compact so the injected `systemMessage` stays fixed inside the initial prompt prefix and preserves KV/prompt caching across all later turns.
