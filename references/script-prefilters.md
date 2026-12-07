# `.py` / Shell Scripts & Pre-Filters

Processing loops, log deduplication, regex filtering, and JSON projection inside code instead of the LLM window cuts tokens 77%–98% *and* collapses multi-turn round-trips into one command.

## OS-Adaptive Rule (Check `probe_context.py` `cli` First)

- **Never invoke `rg`, `jq`, `sg`, or `fd` unless `probe_context.py` reports `true`.** On Windows environments missing those binaries, calling them burns a turn on `CommandNotFoundException`.
- When missing (or for cross-platform safety), call `python "<skill>/scripts/prefilter.py"` directly.

## Bundled `prefilter.py` Commands (Hard-Capped `<=8192` bytes, `<=120` lines)

- **Search files or stdin (`-`):**
  `python "<skill>/scripts/prefilter.py" search --pattern "ERROR|Target" --path "<dir_or_file>" --max-matches 30`
- **Slice known line range (1-based inclusive):**
  `python "<skill>/scripts/prefilter.py" slice --path "<file>" --start 1240 --end 1310`
- **Inspect huge/minified JSON without reading the file:**
  `python "<skill>/scripts/prefilter.py" json --path "<file.json>" --query "items" --keys-only`
- **Summarize noisy logs (run-length collapses duplicates + surfaces errors + tail):**
  `python "<skill>/scripts/prefilter.py" summarize-log --path "<file.log>" --tail 15`
- **Custom Python one-liners:** For multi-step joins or aggregations (`python -c "..."`), always filter/aggregate in memory and print only the final compact summary (never `print(raw_blob)`).

## When NOT to Use

- Do not shell out to `prefilter.py` when `.codegraph/` exists and you are tracing symbol call graphs (`codegraph_explore` is faster and richer), or when an entire config file is already `<150` lines.
