import math
from dataclasses import dataclass
from datetime import datetime

ADJACENT_ZONES: dict[str, set[str]] = {
    "North Library": {"Library entrance", "West Hall"},
    "Library entrance": {"North Library", "West Hall"},
    "West Hall": {"North Library", "Library entrance", "Sports complex"},
    "Sports complex": {"West Hall"},
}


@dataclass(frozen=True)
class ScoreResult:
    semantic: float | None
    visual: float | None
    physical: float | None
    location: float | None
    time: float | None
    total: float
    coverage: float
    contradiction: str | None
    explanation: str
    status: str  # invited | retained | suppressed


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _norm_attr(val: str | None) -> str:
    v = (val or "").strip().lower()
    return "" if v in ("", "unknown", "none", "n/a") else v


def compute_match_score(
    *,
    lost_category: str,
    found_category: str,
    lost_zone: str,
    found_zone: str,
    lost_time: datetime,
    found_time: datetime,
    lost_obs: dict[str, str],
    found_obs: dict[str, str],
    lost_text: str,
    found_text: str,
    text_cosine: float | None,
    image_cosine: float | None,
) -> ScoreResult:
    contradictions: list[str] = []
    available_weight = 0.0
    weighted_sum = 0.0
    families = 0

    # 1. Semantic (0.30)
    semantic: float | None = None
    if text_cosine is not None:
        semantic = round(max(0.0, min(1.0, text_cosine)), 4)
        weighted_sum += 0.30 * semantic
        available_weight += 0.30
        families += 1

    # 2. Visual (0.30)
    visual: float | None = None
    if image_cosine is not None:
        visual = round(max(0.0, min(1.0, image_cosine)), 4)
        weighted_sum += 0.30 * visual
        available_weight += 0.30
        families += 1

    # 3. Physical (0.20)
    phys_scores: list[float] = []
    lc = (lost_category or "Other").strip().lower()
    fc = (found_category or "Other").strip().lower()
    if lc != "other" and fc != "other":
        if lc == fc:
            phys_scores.append(1.0)
        else:
            phys_scores.append(0.0)
            contradictions.append(f"Confirmed categories differ ({lost_category} vs {found_category}).")

    for field in ("colour", "material", "brand"):
        lv = _norm_attr(lost_obs.get(field))
        fv = _norm_attr(found_obs.get(field))
        if lv and fv:
            if lv == fv or lv in fv or fv in lv:
                phys_scores.append(1.0)
            else:
                phys_scores.append(0.0)
                if field in ("brand", "material"):
                    contradictions.append(f"Reported {field} differs ({lv} vs {fv}).")

    # Token overlap on item type/notes if structured fields were sparse
    l_words = {w for w in lost_text.lower().split() if len(w) >= 3}
    f_words = {w for w in found_text.lower().split() if len(w) >= 3}
    if l_words and f_words:
        jaccard = len(l_words & f_words) / len(l_words | f_words)
        phys_scores.append(min(1.0, jaccard * 2.0))

    physical: float | None = None
    if phys_scores:
        physical = round(sum(phys_scores) / len(phys_scores), 4)
        weighted_sum += 0.20 * physical
        available_weight += 0.20
        families += 1

    # 4. Location (0.10)
    location: float | None = None
    lz = (lost_zone or "").strip()
    fz = (found_zone or "").strip()
    if lz and fz:
        if lz == fz:
            location = 1.0
        elif fz in ADJACENT_ZONES.get(lz, set()):
            location = 0.7
        else:
            location = 0.25
        weighted_sum += 0.10 * location
        available_weight += 0.10

    # 5. Time (0.10)
    time_score: float | None = None
    delta_hours = (found_time - lost_time).total_seconds() / 3600.0
    if delta_hours < -0.5:
        time_score = 0.0
        contradictions.append("Found timestamp precedes the reported loss.")
    elif delta_hours <= 24.0:
        time_score = 1.0
    elif delta_hours <= 24.0 * 7:
        time_score = 0.7
    else:
        time_score = 0.3
    weighted_sum += 0.10 * time_score
    available_weight += 0.10

    penalty = min(0.40, 0.20 * len(contradictions))
    raw_total = (weighted_sum / available_weight) if available_weight > 0 else 0.0
    total = round(max(0.0, min(1.0, raw_total - penalty)), 4)

    impossible_order = delta_hours < -0.5
    incompatible_category = lc != "other" and fc != "other" and lc != fc

    if impossible_order or incompatible_category or families < 2 or available_weight < 0.40:
        status = "suppressed"
    elif total >= 0.78:
        status = "invited"
    elif total >= 0.60:
        status = "retained"
    else:
        status = "suppressed"

    reasons: list[str] = []
    if semantic is not None and semantic >= 0.55:
        reasons.append("Descriptions align semantically.")
    if visual is not None and visual >= 0.60:
        reasons.append("Approved images show visual similarity.")
    if physical is not None and physical >= 0.60:
        reasons.append("Category and physical attributes overlap.")
    if location == 1.0:
        reasons.append("Reported in the same campus zone.")
    elif location == 0.7:
        reasons.append("Reported in an adjacent campus zone.")
    if time_score == 1.0:
        reasons.append("Found within 24 hours after reported loss.")
    if contradictions:
        reasons.append(" ".join(contradictions))
    if not reasons:
        reasons.append("Limited overlapping evidence across available fields.")

    return ScoreResult(
        semantic=semantic,
        visual=visual,
        physical=physical,
        location=location,
        time=time_score,
        total=total,
        coverage=round(available_weight, 2),
        contradiction="; ".join(contradictions) if contradictions else None,
        explanation=" ".join(reasons),
        status=status,
    )
