import { describe, expect, it } from "vitest";

import { complianceCheck, draftMessage } from "../api/outreach.ts";
import type { Lead } from "../api/types.ts";

const lead: Lead = {
  id: "id-1",
  first_name: "Jane",
  last_name: "Doe",
  email: "jane@example.com",
  linkedin_url: null,
  company: "Acme Capital",
  title: "Partner",
  location: "Portland, OR",
  investor_type: "angel",
  stage: "qualified",
  source: "OEN",
  is_accredited: true,
  is_passive_interest: true,
  sector_fit: true,
  typical_check_min: 50_000,
  typical_check_max: 100_000,
  notes: "",
  bio_snippet: "",
  fit_score: 9.0,
  score_reasoning: "",
  accreditation_verified: true,
  accreditation_method: "self-cert",
  consented_to_contact: true,
  created_at: "2024-01-01T00:00:00",
  updated_at: "2024-01-01T00:00:00",
  last_contacted_at: null,
};

describe("draftMessage", () => {
  it("renders all four templates without leaving placeholders", () => {
    for (const t of ["cold_email", "follow_up_1", "follow_up_2", "materials_intro"]) {
      const m = draftMessage(lead, t);
      expect(m.body).not.toMatch(/\{\{[^}]+\}\}/);
      expect(m.subject.length).toBeGreaterThan(0);
      expect(m.requires_human_review).toBe(true);
    }
  });

  it("substitutes lead first name", () => {
    const m = draftMessage(lead, "cold_email");
    expect(m.body).toContain("Jane");
  });

  it("throws on unknown template", () => {
    expect(() => draftMessage(lead, "nonexistent")).toThrow();
  });
});

describe("complianceCheck", () => {
  it("flags solicitation phrases", () => {
    expect(complianceCheck("This is a guaranteed return offer", "email")).toMatch(/guaranteed return/);
    expect(complianceCheck("Risk-free invest now!", "email")).toMatch(/risk-free/);
  });

  it("flags long LinkedIn messages", () => {
    const long = "x".repeat(400);
    expect(complianceCheck(long, "linkedin")).toMatch(/LinkedIn message is long/);
    expect(complianceCheck(long, "email")).toBe("");
  });

  it("returns empty when clean", () => {
    expect(complianceCheck("Quick intro about our raise.", "email")).toBe("");
  });
});
