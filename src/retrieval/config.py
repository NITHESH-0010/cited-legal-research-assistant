"""Shared retrieval constants and calibrated thresholds."""

IT_ACT = "Information Technology Act, 2000"
DPDP_ACT = "Digital Personal Data Protection Act, 2023"

# Two-tier confidence gate calibrated on 25 in-scope + 12 paraphrase + 15 OOS queries
# for BAAI/bge-small-en-v1.5:
#   - Legitimate (in-scope + paraphrase) min vec_sim = 0.5842 -> HARD_LOW = 0.53 (+0.054 margin).
#   - Calibration in-scope min vec_sim = 0.7578 -> SOFT_LOW = 0.70 (+0.058 margin),
#     SOFT_LOW_OVERLAP_THRESHOLD = 0.35 (+0.15 margin below calibration min 0.50).
HARD_LOW_VEC_THRESHOLD = 0.53
SOFT_LOW_VEC_THRESHOLD = 0.70
SOFT_LOW_OVERLAP_THRESHOLD = 0.35

# Backwards-compatible aliases
LOW_CONFIDENCE_VEC_THRESHOLD = SOFT_LOW_VEC_THRESHOLD
LOW_CONFIDENCE_OVERLAP_THRESHOLD = SOFT_LOW_OVERLAP_THRESHOLD

RRF_K = 60
CANDIDATE_POOL_N = 20
