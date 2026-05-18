import { describe, expect, it } from "vitest";

import { applyScore, scoreLead, MAX_SCORE } from "../api/scorer.ts";
import type { Lead } from "../api/types.ts";

function blank(overrides: Partial<Lead> = {}): Lead {
  return {
    id: "test",
    first_name: "Jane",
    last_name: "Doe",
    email: null,
    linkedin_url: null,
    company: null,
    title: null,
    location: null,
    investor_type: "unknown",
    stage: "seed",
    source: "",
    is_accredited: null,
    is_passive_interest: null,
    sector_fit: null,
    typical_check_min: null,
    typical_check_max: null,
    notes: "",
    bio_snippet: "",
    fit_score: null,
    score_reasoning: "",
    accreditation_verified: false,
    accreditation_method: "",
    consented_to_contact: false,
    created_at: "2024-01-01T00:00:00",
    updated_at: "2024-01-01T00:00:00",
    last_contacted_at: null,
    ...overrides,
  };
}

describe("scoreLead", () => {
  it("max score is 10", () => {
    expect(MAX_SCORE).toBe(10);
  });

  it("low-info lead falls back to floor of 1.0", () => {
    const r = scoreLead(blank());
    expect(r.score).toBeGreaterThanOrEqual(1.0);
    expect(r.score).toBeLessThanOrEqual(10.0);
  });

  it("scores high for an ideal accredited PNW agtech angel from warm intro", () => {
    const lead = blank({
      is_accredited: true,
      is_passive_interest: true,
      sector_fit: true,
      typical_check_min: 50_000,
      typical_check_max: 150_000,
      source: "OEN",
      bio_snippet: "Oregon-based angel investor in agtech, drone, AI automation. Backing founders, passive investor.",
    });
    const r = scoreLead(lead);
    expect(r.score).toBeGreaterThanOrEqual(9.5);
  });

  it("disqualifies leads with sector_fit=false and no other signals", () => {
    const lead = blank({
      sector_fit: false,
      is_passive_interest: false,
      is_accredited: false,
      source: "cold",
    });
    const r = scoreLead(lead);
    expect(r.score).toBeLessThan(2.5);
  });

  it("detects sector keyword from bio when sector_fit is null", () => {
    const lead = blank({ bio_snippet: "Focused on precision agriculture and drone tech in the Willamette Valley." });
    const r = scoreLead(lead);
    expect(r.reasoning.join(" ")).toMatch(/sector keyword detected/);
  });

  it("gives partial accredited credit based on title", () => {
    const lead = blank({ title: "Managing Director, Family Office" });
    const r = scoreLead(lead);
    expect(r.reasoning.join(" ")).toMatch(/title.*likely accredited/i);
  });

  it("flags check-size outside the target range", () => {
    const lead = blank({ typical_check_min: 1_000_000, typical_check_max: 5_000_000 });
    const r = scoreLead(lead);
    expect(r.reasoning.join(" ")).toMatch(/outside target range/);
  });

  it("warm source gets full source-quality credit", () => {
    // Give the lead some baseline points so the score isn't clamped to 1.0.
    const base = { is_accredited: true as const, sector_fit: true as const };
    const warm = scoreLead(blank({ ...base, source: "referral" }));
    const cold = scoreLead(blank({ ...base, source: "linkedin scrape" }));
    expect(warm.score).toBeGreaterThan(cold.score);
  });

  it("applyScore mutates the lead", () => {
    const lead = blank({ is_accredited: true });
    applyScore(lead);
    expect(lead.fit_score).not.toBeNull();
    expect(lead.score_reasoning).not.toBe("");
  });
});
