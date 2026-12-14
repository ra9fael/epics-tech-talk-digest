import type { Lang, Thread } from "../types";

export interface FuzzyMatch {
  score: number;
  indices: number[];
}

const MATCH = 10;
const CONSECUTIVE = 30;
const WORD_BOUNDARY = 20;
const GAP = -1;

function isBoundary(text: string, i: number): boolean {
  return i === 0 || /[\s\-_/().:]/.test(text[i - 1]);
}

/** Best-alignment subsequence match (DP), per search.spec.md. */
export function fuzzyMatch(text: string, query: string): FuzzyMatch | null {
  const q = query.toLowerCase().replace(/\s+/g, "");
  if (!q) return { score: 0, indices: [] };
  const t = text.toLowerCase();
  const n = t.length, m = q.length;
  if (m > n) return null;
  // dp[j][i]: best score matching q[..j] ending with q[j-1] at t[i]
  const NEG = -Infinity;
  let prev = new Array<number>(n).fill(NEG);
  const parents: number[][] = [];
  for (let j = 0; j < m; j++) {
    const cur = new Array<number>(n).fill(NEG);
    const par = new Array<number>(n).fill(-1);
    let bestPrev = NEG, bestPrevIdx = -1;
    for (let i = 0; i < n; i++) {
      if (j > 0 && i > 0 && prev[i - 1] > bestPrev) {
        bestPrev = prev[i - 1];
        bestPrevIdx = i - 1;
      }
      if (t[i] !== q[j]) continue;
      // Boundary bonus only for the first query char, else spaced-out
      // letters ("m o t o r") would outscore a real substring.
      let base = MATCH + (j === 0 && isBoundary(t, i) ? WORD_BOUNDARY : 0);
      if (j === 0) {
        cur[i] = base + i * GAP;
      } else {
        // consecutive with previous char, or jump from best earlier match
        const consec = i > 0 && prev[i - 1] !== NEG
          ? prev[i - 1] + CONSECUTIVE : NEG;
        const jump = bestPrev !== NEG && bestPrevIdx < i - 1
          ? bestPrev + (i - bestPrevIdx - 1) * GAP : NEG;
        if (consec === NEG && jump === NEG) continue;
        if (consec >= jump) { cur[i] = base + consec; par[i] = i - 1; }
        else { cur[i] = base + jump; par[i] = bestPrevIdx; }
      }
    }
    parents.push(par);
    prev = cur;
  }
  let best = NEG, bestIdx = -1;
  for (let i = 0; i < n; i++) if (prev[i] > best) { best = prev[i]; bestIdx = i; }
  if (bestIdx < 0) return null;
  // Bounded span: a match scattered across a long paragraph is noise.
  // (Checked after reconstructing indices below.)
  const indices: number[] = [];
  for (let j = m - 1, i = bestIdx; j >= 0; j--) {
    indices.unshift(i);
    i = parents[j][i];
  }
  if (indices[indices.length - 1] - indices[0] + 1 > m * 4) return null;
  return { score: best, indices };
}

export interface SearchHit {
  thread: Thread;
  score: number;
  highlights: Record<string, number[]>;
}

interface Field { name: string; text: string; weight: number }

function fieldsOf(t: Thread, lang: Lang): Field[] {
  const ai = t.ai || {};
  const fields: Field[] = [
    { name: "title", text: ai.title?.[lang] || t.thread, weight: 3 },
    { name: "originalTitle", text: t.thread, weight: 3 },
    { name: "summary", text: ai.summary?.[lang] || "", weight: 2 },
  ];
  for (const m of t.messages || []) {
    fields.push({ name: `author:${m.id}`, text: m.author, weight: 2 });
    for (const tag of m.tags || [])
      fields.push({ name: `tag:${tag}`, text: tag, weight: 2 });
    const chain = ai.message_summaries?.[m.id]?.[lang];
    if (chain) fields.push({ name: `chain:${m.id}`, text: chain, weight: 1 });
  }
  return fields.filter((f) => f.text);
}

/** Per-field AND search with ranking, per search.spec.md. */
export function searchThreads(
  threads: Thread[], query: string, lang: Lang,
): SearchHit[] {
  const terms = query.trim().split(/\s+/).filter(Boolean);
  if (!terms.length)
    return threads.map((thread) => ({ thread, score: 0, highlights: {} }));
  const hits: SearchHit[] = [];
  for (const thread of threads) {
    const fields = fieldsOf(thread, lang);
    const highlights: Record<string, number[]> = {};
    let score = 0, ok = true;
    for (const term of terms) {
      let bestForTerm = 0, matched = false;
      for (const f of fields) {
        const m = fuzzyMatch(f.text, term);
        if (!m) continue;
        matched = true;
        bestForTerm = Math.max(bestForTerm, m.score * f.weight);
        highlights[f.name] = [...new Set([...(highlights[f.name] || []), ...m.indices])]
          .sort((a, b) => a - b);
      }
      if (!matched) { ok = false; break; }
      score += bestForTerm;
    }
    if (ok) hits.push({ thread, score, highlights });
  }
  return hits
    .map((hit, i) => ({ hit, i }))
    .sort((a, b) => b.hit.score - a.hit.score || a.i - b.i)
    .map(({ hit }) => hit);
}
