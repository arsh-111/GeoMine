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

/** Plain-language tie note, or null when no two targets display the same score. Says "maximum" only when the
 * tied value is the top of the 0-100 scale; never implies a difference between exactly tied scores. */
export function tieNote(ts: Target[]): string | null {
  const groups = tieGroups(ts);
  if (groups.length === 0) return null;
  return groups.map((g) => {
    const all = groups.length === 1 && g.first === ts[0]!.rank && g.last === ts.at(-1)!.rank;
    const who = all ? `All ${ts.length} targets` : `Targets ${g.first}–${g.last}`;
    if (!g.exact) return `${who} show ${g.label} after rounding; their scores differ slightly.`;
    const what = g.label === "100.0" ? "the maximum prospectivity score" : "the same score";
    return `${who} share ${what} (${g.label}). Their order uses secondary ranking criteria.`;
  }).join(" ");
}
