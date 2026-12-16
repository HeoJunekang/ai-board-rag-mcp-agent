"""Default to an offline report. Only --run may create data or contact Gemini."""

import argparse
import os
import subprocess
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--run", action="store_true", help="Prepare the board, then run two questions once at five stages"
    )
    mode.add_argument("--report", action="store_true", help="Read saved observations only (default)")
    args = p.parse_args()
    os.environ.update(STUDY_MODEL="gemini-3.1-flash-lite", STUDY_API="generateContent", STUDY_RPM="15")
    if args.run:
        if not all(os.getenv(k) for k in ("MONGODB_URI", "GEMINI_API_KEY")):
            p.error("MONGODB_URI와 GEMINI_API_KEY를 설정하세요.")
        for name in ("dataset", "top_k", "compare", "replay"):
            subprocess.run([sys.executable, "-u", "-m", "experiments." + name], check=True)
    from experiments.report import main as report

    report(fresh=args.run)


if __name__ == "__main__":
    main()
