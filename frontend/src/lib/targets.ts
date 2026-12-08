import type { Target } from "../api/client";
import { fmtScore } from "./format";

/** Consecutive targets whose scores look the same at display precision (one decimal). */
export interface TieGroup {
  first: number; // rank of the first target in the group
  last: number;
  label: string; // the score as displayed
  exact: boolean; // true: identical API values; false: equal only after rounding
}

/** Groups of >= 2 consecutive targets that display the same score. Keeps the API order; computes no ranking. */
export function tieGroups(ts: Target[]): TieGroup[] {
  const out: TieGroup[] = [];
  for (let i = 0; i < ts.length; ) {
    let j = i;
    while (j + 1 < ts.length && fmtScore(ts[j + 1]!.score) === fmtScore(ts[i]!.score)) j++;
    if (j > i) {
      const run = ts.slice(i, j + 1);
      out.push({ first: run[0]!.rank, last: run.at(-1)!.rank, label: fmtScore(run[0]!.score),
        exact: run.every((t) => t.score === run[0]!.score) });
    }
    i = j + 1;
  }
  return out;
}

/** Plain-language tie note, or null when no two targets display the same score. */
export function tieNote(ts: Target[]): string | null {
  const groups = tieGroups(ts);
  if (groups.length === 0) return null;
  const parts = groups.map((g) => {
    const who = g.first === ts[0]!.rank && g.last === ts.at(-1)!.rank && groups.length === 1
      ? `All ${ts.length} targets`
      : `Targets ${g.first}–${g.last}`;
    return g.exact
      ? `${who} have the same score (${g.label}).`
      : `${who} show ${g.label} after rounding; their scores differ slightly.`;
  });
  return parts.join(" ");
}
