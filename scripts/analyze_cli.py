"""Analyze a resume against a job description from the terminal (no UI needed).

    python scripts/analyze_cli.py --resume data/samples/resumes/asha_verma_java_fullstack.txt ^
                                  --job data/samples/jobs/senior_backend_engineer_nimbus.txt

Accepts .txt or .pdf resumes. Results are written to the working Relate store.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):  # Windows consoles/pipes may default to cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from careergraph import service  # noqa: E402
from careergraph.parsing import InputError, read_upload  # noqa: E402
from careergraph.roadmap import build_roadmap, summarize  # noqa: E402
from careergraph.store import GraphStore  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--resume", required=True, type=Path)
    ap.add_argument("--job", required=True, type=Path)
    ap.add_argument("--name", help="display name override")
    ap.add_argument("--hours-per-week", type=int, default=8)
    args = ap.parse_args()

    try:
        resume = read_upload(args.resume.name, args.resume.read_bytes())
        job_text = args.job.read_text(encoding="utf-8")
        store = GraphStore()
        res = service.analyze(store, resume, job_text, args.name)
    except (InputError, FileNotFoundError) as exc:
        sys.exit(f"Error: {exc}")

    rep = res.report
    print(f"\n{rep.candidate['name']} → {rep.job['title']} ({rep.job.get('company', '')})")
    print(f"Graph score {rep.score}%   keyword-only {rep.keyword_score}%   "
          f"uplift {rep.score - rep.keyword_score:+.1f} pts   met {rep.met}/{len(rep.requirements)}\n")
    for r in rep.requirements:
        print(f"[{r.status.upper():7}] ({r.importance}) {r.text}")
        for t in r.targets:
            line = t.best.path if t.best else "no path -> SkillGap"
            print(f"     {t.tier:<12} {t.credit:.2f}  {t.name:<22} {line}")
    steps = build_roadmap(store, res.candidate_id, res.job_id, args.hours_per_week)
    s = summarize(steps)
    print(f"\nRoadmap: {s['steps']} steps, ~{s['hours']:.0f} h, ~{s['weeks']} weeks at {args.hours_per_week} h/week")
    for i, st in enumerate(steps, 1):
        extra = f" | {st.bridge}" if st.bridge else ""
        extra += f" | foundation: {', '.join(st.known_foundations)}" if st.known_foundations else ""
        print(f"  {i:>2}. W{st.week_start}-{st.week_end} {st.name:<18} [{st.severity}] {st.reason}{extra}")


if __name__ == "__main__":
    main()
