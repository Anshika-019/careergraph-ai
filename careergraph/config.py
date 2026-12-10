"""Paths and settings. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: Committed, reproducible sample store (seeded by scripts/seed_sample_graph.py).
SAMPLE_STORE = Path(os.getenv("CAREERGRAPH_SAMPLE_STORE", PROJECT_ROOT / "data" / "sample_store" / "careergraph_sample.rl"))

#: Working store used by the app. Git-ignored so uploaded resumes never get committed.
#: Created on first run as a copy of SAMPLE_STORE.
WORK_STORE = Path(os.getenv("CAREERGRAPH_STORE", PROJECT_ROOT / "data" / "store" / "careergraph.rl"))

SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"

#: Upload limits (input validation).
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MIN_TEXT_CHARS = 80
MAX_TEXT_CHARS = 60_000

#: Scoring knobs, surfaced in the UI so the score is fully transparent.
IMPORTANCE_WEIGHT = {"required": 2.0, "preferred": 1.0}
CREDIT_DIRECT_WITH_EVIDENCE = 1.0   # listed AND used in a project / job
CREDIT_DIRECT_LISTED = 0.8          # only listed (e.g. in a skills section)
CREDIT_IMPLIED = 0.9                # a known technology BUILDS_ON the required one (MySQL => SQL)
CREDIT_INFERRED_SKILL = 0.85        # competency demonstrated by a technology the candidate knows
CREDIT_ADJACENT = 0.25              # shares a competency with something the candidate knows
GAP_THRESHOLD = 0.5                 # requirement credit below this => status 'gap'
UPSKILL_THRESHOLD = 0.8             # target credit below this => a SkillGap node (roadmap item) is created
