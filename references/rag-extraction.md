# RAG / Targeted Extraction

Use targeted extraction for exact spans; reserve semantic/hybrid RAG strictly for large unstructured corpora where structural or lexical tools fail.

## Rules

1. **Known spans -> Line-range extraction:**
   - Never open a full file (`>200` lines) with `read_file` without `StartLine`/`EndLine`.
   - Use `prefilter.py search` (or `codegraph_explore`) to locate exact lines first, then read only `[start, end]` (<150 lines) or `prefilter.py slice`.
2. **Large unstructured docs / PDFs / multi-doc KBs -> Hybrid RAG:**
   - Combine lexical BM25 + semantic embeddings + compact reranking (e.g., via a local `search_knowledge_base()` tool) and cap injected output (e.g., top 1–3 chunks, `<=800` tokens).
   - Store source/section anchors (`[Referenced: file#section]`) rather than full raw text across turns.

## When NOT to Use Vector RAG (Critical Latency & Accuracy Guard)

- **Never use Vector RAG on small/medium codebases or freshly edited code.** Vector indexes drift on recent edits, miss exact identifiers/error codes, and add embedding/indexing latency where `codegraph_explore` or `prefilter.py search` is instant and 100% fresh.
- **Never call `read_file` on single-line minified `.json`/`.js` files** (even lines `1-40` pulls up to 46 KB into context); inspect them with `prefilter.py json` or `prefilter.py search`.
