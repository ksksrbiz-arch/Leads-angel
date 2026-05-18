// TypeScript port of leads_angel/scorer.py. Kept structurally identical so
// the two implementations stay easy to diff and keep in sync.

import type { Lead } from "./types.ts";

export const SECTOR_FIT_WEIGHT = 3.0;
export const PASSIVE_ROLE_WEIGHT = 2.0;
export const ACCREDITED_WEIGHT = 2.0;
export const CHECK_SIZE_WEIGHT = 1.5;
export const SOURCE_QUALITY_WEIGHT = 1.0;
export const BIO_KEYWORDS_WEIGHT = 0.5;

export const MAX_SCORE =
  SECTOR_FIT_WEIGHT +
  PASSIVE_ROLE_WEIGHT +
  ACCREDITED_WEIGHT +
  CHECK_SIZE_WEIGHT +
  SOURCE_QUALITY_WEIGHT +
  BIO_KEYWORDS_WEIGHT;

export const SECTOR_KEYWORDS = [
  "agtech", "precision agriculture", "drone", "uas", "uav",
  "artificial intelligence", "machine learning", "automation",
  "oregon", "pacific northwest", "pnw", "willamette",
  "real estate tech", "proptech", "saas", "vertical saas",
];

export const PASSIVE_KEYWORDS = [
  "silent investor", "passive investor", "limited partner",
  "lp", "angel investor", "hands-off", "backing founders",
  "portfolio company", "syndicate", "family office",
  "passive income", "invest in founders",
];

export const WARM_SOURCES = new Set([
  "oen", "oregon angel fund", "portland angel network",
  "alliance of angels", "keiretsu forum nw", "keiretsu",
  "intro", "referral", "warm",
]);

export const RAISE_TARGET_MIN = 25_000;
export const RAISE_TARGET_MAX = 250_000;

export interface ScoringResult {
  score: number;
  reasoning: string[];
}

function keywordHit(text: string, keywords: string[]): string | null {
  const lower = text.toLowerCase();
  for (const kw of keywords) {
    if (lower.includes(kw)) return kw;
  }
  return null;
}

function fmt(n: number, digits = 1): string {
  return n.toFixed(digits);
}

function usd(n: number): string {
  return "$" + n.toLocaleString("en-US");
}

export function scoreLead(lead: Lead): ScoringResult {
  let points = 0.0;
  const reasoning: string[] = [];

  const combinedText = [lead.bio_snippet, lead.notes, lead.title, lead.company]
    .filter((s) => !!s)
    .join(" ");

  // 1. Sector fit
  if (lead.sector_fit === true) {
    points += SECTOR_FIT_WEIGHT;
    reasoning.push(`+${fmt(SECTOR_FIT_WEIGHT)} sector_fit flag set explicitly`);
  } else if (lead.sector_fit === null || lead.sector_fit === undefined) {
    const hit = keywordHit(combinedText, SECTOR_KEYWORDS);
    if (hit) {
      points += SECTOR_FIT_WEIGHT;
      reasoning.push(`+${fmt(SECTOR_FIT_WEIGHT)} sector keyword detected: '${hit}'`);
    } else {
      reasoning.push("0.0 no sector fit signal found");
    }
  } else {
    reasoning.push("0.0 sector_fit explicitly set to False");
  }

  // 2. Passive role
  if (lead.is_passive_interest === true) {
    points += PASSIVE_ROLE_WEIGHT;
    reasoning.push(`+${fmt(PASSIVE_ROLE_WEIGHT)} passive_interest flag set explicitly`);
  } else if (lead.is_passive_interest === null || lead.is_passive_interest === undefined) {
    const hit = keywordHit(combinedText, PASSIVE_KEYWORDS);
    if (hit) {
      points += PASSIVE_ROLE_WEIGHT;
      reasoning.push(`+${fmt(PASSIVE_ROLE_WEIGHT)} passive keyword detected: '${hit}'`);
    } else {
      reasoning.push("0.0 no passive-role signal found");
    }
  } else {
    reasoning.push("0.0 is_passive_interest explicitly set to False");
  }

  // 3. Accredited
  if (lead.is_accredited === true) {
    points += ACCREDITED_WEIGHT;
    reasoning.push(`+${fmt(ACCREDITED_WEIGHT)} accredited flag set`);
  } else if (lead.is_accredited === null || lead.is_accredited === undefined) {
    const accTitles = ["partner", "managing director", "md ", "ceo", "founder", "principal"];
    const hit = keywordHit((lead.title || "").toLowerCase(), accTitles);
    if (hit) {
      points += ACCREDITED_WEIGHT * 0.5;
      reasoning.push(
        `+${fmt(ACCREDITED_WEIGHT * 0.5)} title '${lead.title}' suggests likely accredited`,
      );
    } else {
      reasoning.push("0.0 accreditation status unknown");
    }
  } else {
    reasoning.push("0.0 explicitly marked non-accredited");
  }

  // 4. Check size
  const cMin = lead.typical_check_min;
  const cMax = lead.typical_check_max;
  if (cMin !== null && cMin !== undefined && cMax !== null && cMax !== undefined) {
    const overlapLow = Math.max(cMin, RAISE_TARGET_MIN);
    const overlapHigh = Math.min(cMax, RAISE_TARGET_MAX);
    if (overlapHigh >= overlapLow) {
      points += CHECK_SIZE_WEIGHT;
      reasoning.push(
        `+${fmt(CHECK_SIZE_WEIGHT)} check size ${usd(cMin)}–${usd(cMax)} overlaps target range`,
      );
    } else {
      reasoning.push(`0.0 check size ${usd(cMin)}–${usd(cMax)} outside target range`);
    }
  } else if (cMax !== null && cMax !== undefined && cMax >= RAISE_TARGET_MIN) {
    points += CHECK_SIZE_WEIGHT * 0.5;
    reasoning.push(
      `+${fmt(CHECK_SIZE_WEIGHT * 0.5)} partial check size signal (max ${usd(cMax)})`,
    );
  } else {
    reasoning.push("0.0 check size unknown");
  }

  // 5. Source quality
  const sourceLower = (lead.source || "").toLowerCase();
  let warm = false;
  for (const w of WARM_SOURCES) {
    if (sourceLower.includes(w)) {
      warm = true;
      break;
    }
  }
  if (warm) {
    points += SOURCE_QUALITY_WEIGHT;
    reasoning.push(`+${fmt(SOURCE_QUALITY_WEIGHT)} warm source: '${lead.source}'`);
  } else {
    points += SOURCE_QUALITY_WEIGHT * 0.3;
    reasoning.push(
      `+${fmt(SOURCE_QUALITY_WEIGHT * 0.3)} cold/unknown source: '${lead.source}'`,
    );
  }

  // 6. Bio keyword bonus
  const all = [...SECTOR_KEYWORDS, ...PASSIVE_KEYWORDS];
  const lower = combinedText.toLowerCase();
  const hits = all.filter((kw) => lower.includes(kw));
  if (hits.length >= 3) {
    points += BIO_KEYWORDS_WEIGHT;
    reasoning.push(`+${fmt(BIO_KEYWORDS_WEIGHT)} rich bio keywords (${hits.length} hits)`);
  } else if (hits.length >= 1) {
    points += BIO_KEYWORDS_WEIGHT * 0.5;
    reasoning.push(
      `+${fmt(BIO_KEYWORDS_WEIGHT * 0.5, 2)} some bio keywords (${hits.length} hits)`,
    );
  }

  const raw = (points / MAX_SCORE) * 10.0;
  const score = Math.max(1.0, Math.min(10.0, Math.round(raw * 10) / 10));
  return { score, reasoning };
}

export function applyScore(lead: Lead): Lead {
  const result = scoreLead(lead);
  lead.fit_score = result.score;
  lead.score_reasoning = result.reasoning.join(" | ");
  return lead;
}
