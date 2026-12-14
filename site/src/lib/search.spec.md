# Fuzzy search spec

## Matching (`fuzzyMatch(text, query) -> {score, indices} | null`)
- Empty/whitespace query matches everything with score 0, no indices.
- Case-insensitive; indices refer to positions in the original text.
- Query characters must appear as a subsequence, in order.
- Exact substring match scores higher than scattered subsequence match.
- Consecutive matched characters score higher than separated ones.
- Match at a word boundary (start, or after space/-/_//) scores higher
  than mid-word match.
- Returns the best-scoring alignment, not the greedy earliest one:
  query "ab" on "aab" highlights indices [1,2], not [0,2].
- CJK text matches by character subsequence the same way.

## Thread search (`searchThreads(threads, query, lang)`)
- Matching is per field: a term must match within one field
  (translated title, original title, summary, author, tag, chain
  summary). Characters may not be assembled across fields:
  query "ccdmark" must NOT match a thread whose title contains "CCD"
  and whose author is "Mark Rivers".
- Multi-term queries are AND: every term must match somewhere;
  different terms may match different fields.
- Field weights: title > summary > author/tag > chain summary.
- Results are ranked by score descending; ties keep input order
  (newest activity first). Empty query returns input order unchanged.
- Each result carries highlight indices per field for rendering.

## Highlighting (`HighlightText` component)
- Renders text with matched indices wrapped in <mark>.
- Adjacent indices merge into one mark segment.
- No query / no indices renders plain text.
- Text is rendered as text nodes only (no v-html), so mail content
  cannot inject markup.
- Match span is bounded: last index - first index + 1 must be at most
  4x the query length. Without this, any long summary matches almost
  any query as a scattered subsequence (e.g. "ccdmark" inside a
  paragraph mentioning CCD early and Mark much later).
