// Inlined outreach templates. Source-of-truth copies live in
// /cloudflare/templates/*.txt (and /templates/ at the repo root). When you
// edit a .txt template, paste the new contents into the matching entry below.
// This is necessary because Cloudflare Workers cannot read files at runtime.

export const TEMPLATES: Record<string, string> = {
  cold_email: `Subject: Quick intro — passive equity opportunity in AI + ag-automation (PNW)

Hi {{first_name}},

I came across your background{{source}} and wanted to reach out directly.

I'm {{founder_name}}, founder of {{company_name}} — we're building a vertically integrated AI + drone automation layer for precision agriculture in Oregon's Willamette Valley, with an adjacent SaaS platform (UnifyOne) serving rural and commercial operators.

We have early traction — first LOIs in place, a live beta, and a clear path to recurring revenue — and we're raising a small, purposeful round: {{raise_amount}} for {{equity_offered}} (silent / limited-partner style). No board seat, no operational involvement required.

I've kept this to a very short list of people with relevant experience and values. If this is even mildly interesting, I'd be happy to send over our two-page overview.

Would a 15-minute call make sense?

Best,
{{founder_name}}
{{company_name}}
{{email}}
{{calendar_url}}

---
This message is intended solely for accredited investors as defined under Rule 501 of Regulation D. This is not an offer to sell or solicitation to buy any security. Any offering will be conducted only pursuant to a private placement memorandum.
`,

  follow_up_1: `Subject: Following up — {{company_name}} passive equity opportunity

Hi {{first_name}},

I wanted to follow up briefly on my note from last week about the silent equity opportunity at {{company_name}}.

Quick context recap:
• Raise: {{raise_amount}} | {{equity_offered}}
• What we're building: AI + drone automation for precision ag (Oregon) + UnifyOne SaaS
• Traction: early LOIs, live beta, recurring-revenue path confirmed

If the timing isn't right or this isn't the right fit, no worries at all — just let me know and I'll keep you off future lists.

If there's any interest, I'm happy to send a two-page overview or jump on a quick call.

{{calendar_url}}

Best,
{{founder_name}}
{{email}}

---
This message is intended solely for accredited investors. Not an offer to sell or solicitation to buy any security.
`,

  follow_up_2: `Subject: Final note — {{company_name}} raise (closing this list soon)

Hi {{first_name}},

One final note — I'm wrapping up this small, targeted list and wanted to make sure I didn't miss anyone who might be a fit.

{{company_name}} summary:
• Building AI + drone automation for precision ag in Oregon's Willamette Valley
• UnifyOne: modular SaaS platform for rural + commercial operators
• Raise: {{raise_amount}} | {{equity_offered}} — silent / hands-off role
• Traction: confirmed LOIs, live beta, path to $XK MRR by Q[X]

If you've been on the fence, now is the right time to ask questions. Happy to send the one-pager or get on a short call.

{{one_pager_url}}
{{calendar_url}}

If this isn't a fit, just reply "not interested" and I'll remove you from this list — I'll never follow up again.

Thank you for your time either way.

Best,
{{founder_name}}
{{company_name}}
{{email}}

---
This message is intended solely for accredited investors. Not an offer to sell or solicitation to buy any security.
`,

  materials_intro: `Subject: Materials — {{company_name}} one-pager + next step

Hi {{first_name}},

Thank you for your interest in {{company_name}}! Attached below are the materials I mentioned:

📄 One-Pager: {{one_pager_url}}

Quick highlights:
• Raise: {{raise_amount}} for {{equity_offered}} (silent / LP-style)
• Business: AI + drone automation (Oregon ag) + UnifyOne SaaS
• Use of funds: drone operations setup, platform engineering, working capital
• Exit path: acquisition or revenue-share buyback (3–5 year horizon)

Next step: I'd love to schedule a 30-minute call to walk through the details and answer any questions. Feel free to grab a time that works for you:

{{calendar_url}}

If you'd like the full deck or have questions beforehand, just reply here.

Best,
{{founder_name}}
{{company_name}}
{{email}}

---
This communication is intended solely for accredited investors as defined under Rule 501 of Regulation D. This is not an offer to sell or a solicitation of an offer to buy any security. Any offering will be conducted only pursuant to a private placement memorandum or subscription agreement and only to verified accredited investors.
`,
};

export const TEMPLATE_NAMES = Object.keys(TEMPLATES);
