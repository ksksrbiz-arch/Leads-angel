"""
Lead qualification and scoring engine.

Scores leads on a 1–10 scale based on configurable criteria that signal a
high-fit *silent / passive* investor for 1Commerce LLC's Reg D raise.

The scoring is intentionally transparent: each criterion contributes a
maximum number of points, and the reasoning string is stored alongside the
score for human review.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from leads_angel.models import Lead

# ---------------------------------------------------------------------------
# Scoring criteria weights (total max = 10)
# ---------------------------------------------------------------------------

SECTOR_FIT_WEIGHT = 3.0      # AI / agtech / drone / PNW interest
PASSIVE_ROLE_WEIGHT = 2.0    # prefers hands-off / silent role
ACCREDITED_WEIGHT = 2.0      # accredited investor signal
CHECK_SIZE_WEIGHT = 1.5      # check size aligns with raise ($25k–$250k)
SOURCE_QUALITY_WEIGHT = 1.0  # warm intro vs. cold discovery
BIO_KEYWORDS_WEIGHT = 0.5    # bonus for strong keyword signals in bio

MAX_SCORE = (
    SECTOR_FIT_WEIGHT
    + PASSIVE_ROLE_WEIGHT
    + ACCREDITED_WEIGHT
    + CHECK_SIZE_WEIGHT
    + SOURCE_QUALITY_WEIGHT
    + BIO_KEYWORDS_WEIGHT
)  # = 10.0

# Keyword lists for bio signal detection (case-insensitive)
SECTOR_KEYWORDS = [
    "agtech", "precision agriculture", "drone", "uas", "uav",
    "artificial intelligence", "machine learning", "automation",
    "oregon", "pacific northwest", "pnw", "willamette",
    "real estate tech", "proptech", "saas", "vertical saas",
]
PASSIVE_KEYWORDS = [
    "silent investor", "passive investor", "limited partner",
    "lp", "angel investor", "hands-off", "backing founders",
    "portfolio company", "syndicate", "family office",
    "passive income", "invest in founders",
]

# Warm / trusted sources receive a full weight; cold sources get partial
WARM_SOURCES = {
    "oen", "oregon angel fund", "portland angel network",
    "alliance of angels", "keiretsu forum nw", "keiretsu",
    "intro", "referral", "warm",
}

# Target raise range (USD) — used to assess check-size fit
RAISE_TARGET_MIN = 25_000
RAISE_TARGET_MAX = 250_000


# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------


@dataclass
class ScoringResult:
    score: float          # 1–10
    reasoning: List[str]  # human-readable explanation per criterion


def _keyword_hit(text: str, keywords: List[str]) -> Optional[str]:
    """Return the first matching keyword found in *text*, or None."""
    lower = text.lower()
    for kw in keywords:
        if kw in lower:
            return kw
    return None


def score_lead(lead: Lead) -> ScoringResult:
    """Compute a 1–10 fit score for *lead* and return a :class:`ScoringResult`.

    The function is **pure** — it does not mutate the lead object.
    """
    points = 0.0
    reasoning: List[str] = []

    combined_text = " ".join(
        filter(None, [lead.bio_snippet, lead.notes, lead.title, lead.company])
    )

    # 1. Sector fit
    if lead.sector_fit is True:
        points += SECTOR_FIT_WEIGHT
        reasoning.append(
            f"+{SECTOR_FIT_WEIGHT:.1f} sector_fit flag set explicitly"
        )
    elif lead.sector_fit is None:
        hit = _keyword_hit(combined_text, SECTOR_KEYWORDS)
        if hit:
            points += SECTOR_FIT_WEIGHT
            reasoning.append(
                f"+{SECTOR_FIT_WEIGHT:.1f} sector keyword detected: '{hit}'"
            )
        else:
            reasoning.append("0.0 no sector fit signal found")
    else:
        reasoning.append("0.0 sector_fit explicitly set to False")

    # 2. Passive / silent role preference
    if lead.is_passive_interest is True:
        points += PASSIVE_ROLE_WEIGHT
        reasoning.append(
            f"+{PASSIVE_ROLE_WEIGHT:.1f} passive_interest flag set explicitly"
        )
    elif lead.is_passive_interest is None:
        hit = _keyword_hit(combined_text, PASSIVE_KEYWORDS)
        if hit:
            points += PASSIVE_ROLE_WEIGHT
            reasoning.append(
                f"+{PASSIVE_ROLE_WEIGHT:.1f} passive keyword detected: '{hit}'"
            )
        else:
            reasoning.append("0.0 no passive-role signal found")
    else:
        reasoning.append("0.0 is_passive_interest explicitly set to False")

    # 3. Accredited investor signal
    if lead.is_accredited is True:
        points += ACCREDITED_WEIGHT
        reasoning.append(
            f"+{ACCREDITED_WEIGHT:.1f} accredited flag set"
        )
    elif lead.is_accredited is None:
        # Partial credit: title signals suggest likely accredited
        acc_titles = ["partner", "managing director", "md ", "ceo", "founder", "principal"]
        hit = _keyword_hit((lead.title or "").lower(), acc_titles)
        if hit:
            points += ACCREDITED_WEIGHT * 0.5
            reasoning.append(
                f"+{ACCREDITED_WEIGHT * 0.5:.1f} title '{lead.title}' suggests likely accredited"
            )
        else:
            reasoning.append("0.0 accreditation status unknown")
    else:
        reasoning.append("0.0 explicitly marked non-accredited")

    # 4. Check size alignment
    check_min = lead.typical_check_min
    check_max = lead.typical_check_max
    if check_min is not None and check_max is not None:
        # Overlap with target raise range
        overlap_low = max(check_min, RAISE_TARGET_MIN)
        overlap_high = min(check_max, RAISE_TARGET_MAX)
        if overlap_high >= overlap_low:
            points += CHECK_SIZE_WEIGHT
            reasoning.append(
                f"+{CHECK_SIZE_WEIGHT:.1f} check size "
                f"${check_min:,}–${check_max:,} overlaps target range"
            )
        else:
            reasoning.append(
                f"0.0 check size ${check_min:,}–${check_max:,} outside target range"
            )
    elif check_max is not None and check_max >= RAISE_TARGET_MIN:
        points += CHECK_SIZE_WEIGHT * 0.5
        reasoning.append(
            f"+{CHECK_SIZE_WEIGHT * 0.5:.1f} partial check size signal (max ${check_max:,})"
        )
    else:
        reasoning.append("0.0 check size unknown")

    # 5. Source quality
    source_lower = (lead.source or "").lower()
    if any(warm in source_lower for warm in WARM_SOURCES):
        points += SOURCE_QUALITY_WEIGHT
        reasoning.append(
            f"+{SOURCE_QUALITY_WEIGHT:.1f} warm source: '{lead.source}'"
        )
    else:
        points += SOURCE_QUALITY_WEIGHT * 0.3
        reasoning.append(
            f"+{SOURCE_QUALITY_WEIGHT * 0.3:.1f} cold/unknown source: '{lead.source}'"
        )

    # 6. Bio keyword bonus
    bio_hits = [
        kw for kw in SECTOR_KEYWORDS + PASSIVE_KEYWORDS
        if kw in combined_text.lower()
    ]
    if len(bio_hits) >= 3:
        points += BIO_KEYWORDS_WEIGHT
        reasoning.append(
            f"+{BIO_KEYWORDS_WEIGHT:.1f} rich bio keywords ({len(bio_hits)} hits)"
        )
    elif len(bio_hits) >= 1:
        points += BIO_KEYWORDS_WEIGHT * 0.5
        reasoning.append(
            f"+{BIO_KEYWORDS_WEIGHT * 0.5:.2f} some bio keywords ({len(bio_hits)} hits)"
        )

    # Clamp to [1, 10]
    raw_score = points / MAX_SCORE * 10.0
    score = max(1.0, min(10.0, round(raw_score, 1)))

    return ScoringResult(score=score, reasoning=reasoning)


def apply_score(lead: Lead) -> Lead:
    """Score *lead* in-place and return it (for chaining convenience)."""
    result = score_lead(lead)
    lead.fit_score = result.score
    lead.score_reasoning = " | ".join(result.reasoning)
    return lead


def filter_qualified(
    leads: List[Lead],
    min_score: float = 6.0,
) -> List[Lead]:
    """Return *leads* with a fit score >= *min_score*, sorted descending."""
    return sorted(
        [l for l in leads if (l.fit_score or 0.0) >= min_score],
        key=lambda l: l.fit_score or 0.0,
        reverse=True,
    )
