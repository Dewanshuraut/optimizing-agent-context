# Playbooks / Skills (`SKILL.md`) for Context Savings

Repeatedly rediscovering multi-step CLI sequences, MCP tool chains, or repo conventions burns turns and tokens on every session. Packaging stable workflows into progressive-disclosure `SKILL.md` playbooks eliminates that repeat tax.

## When to Offload to a Skill vs. Stay Inline

- **Offload to `SKILL.md` + `references/` when:**
  - A multi-step workflow or domain check repeats across tasks or repositories.
  - Heavy reference manuals (`>100` lines) or reusable helper scripts (`scripts/`) are only needed on specific branches—disclose them behind pointers so they cost zero context on unrelated turns.
  - Use `disable-model-invocation: true` for manual-only workflows so even the skill's `description` spends zero always-on tokens.
- **Do NOT offload when:**
  - It is a one-off task quirk, a single command lookup (`--help` / `package.json`), or a single-tool optimization rule (record single-tool rules via `scripts/learned_cache.py` instead of creating new `SKILL.md` files).

## Authoring Standards (Cross-Referenced, Not Duplicated)

- **REQUIRED SUB-SKILL:** Use `writing-skills` (TDD baseline testing, SDO trigger-only `description`, word-count budgets, Red Flags).
- **REQUIRED BACKGROUND:** Use `writing-for-agents` (context load vs. cognitive load, information hierarchy, progressive disclosure, leading words, no-op pruning).
- **Never duplicate** those authoring guides inside operational playbooks, and never use `@` file embeds that force-load large manuals upfront.
