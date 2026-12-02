"""Shared retrieval constants and calibrated thresholds."""

IT_ACT = "Information Technology Act, 2000"
DPDP_ACT = "Digital Personal Data Protection Act, 2023"

# Two-tier confidence gate calibrated on 25 in-scope + 12 paraphrase + 15 OOS queries:
#   - HARD_LOW: out-of-corpus Act OR vec_sim < 0.56 -> refuse without calling LLM
#     (0/37 in-scope false refusals; catches 14/15 OOS queries).
#   - SOFT_LOW: 0.56 <= vec_sim < 0.70 OR term_overlap < 0.35 -> borderline; let Day 3 LLM decide.
#   - HIGH: vec_sim >= 0.70 AND term_overlap >= 0.35.
HARD_LOW_VEC_THRESHOLD = 0.56
SOFT_LOW_VEC_THRESHOLD = 0.70
SOFT_LOW_OVERLAP_THRESHOLD = 0.35

# Backwards-compatible aliases
LOW_CONFIDENCE_VEC_THRESHOLD = SOFT_LOW_VEC_THRESHOLD
LOW_CONFIDENCE_OVERLAP_THRESHOLD = SOFT_LOW_OVERLAP_THRESHOLD

RRF_K = 60
CANDIDATE_POOL_N = 20
