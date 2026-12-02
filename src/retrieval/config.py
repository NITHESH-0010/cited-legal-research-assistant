"""Shared retrieval constants and calibrated thresholds."""

IT_ACT = "Information Technology Act, 2000"
DPDP_ACT = "Digital Personal Data Protection Act, 2023"

# Calibrated on tests/calibration_queries.json (25 in-scope, 15 out-of-scope):
#   In-scope min vec_sim = 0.7599, min term_overlap = 0.5000.
#   T1=0.70, T2=0.35 gives 0/25 false refusals (+0.06 vec_sim margin) and
#   1/15 OOS misses (which Fix 3's out-of-corpus Act detector catches).
LOW_CONFIDENCE_VEC_THRESHOLD = 0.70
LOW_CONFIDENCE_OVERLAP_THRESHOLD = 0.35

RRF_K = 60
CANDIDATE_POOL_N = 20
