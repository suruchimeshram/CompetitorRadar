#!/usr/bin/env python3
"""CompetitorRadar CLI: multi-step Claude workflow that produces a
structured competitive intelligence brief for a given competitor + market
segment. See app.py for the web UI version."""

import argparse
import json
import os
import sys
from datetime import datetime

from dotenv import load_dotenv
import anthropic

from radar_core import RadarError, run_workflow, slugify

STEP_LABELS = {
    1: "Researching",
    2: "Analyzing competitive gaps",
    3: "Generating structured brief",
}


def main():
    parser = argparse.ArgumentParser(
        description="Generate a competitive intelligence brief using a multi-step Claude workflow."
    )
    parser.add_argument("competitor", help="Competitor name, e.g. 'Salesforce'")
    parser.add_argument("segment", help="Market segment, e.g. 'CRM'")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(
            "Error: ANTHROPIC_API_KEY not set. Create a .env file (see .env.example) "
            "or export ANTHROPIC_API_KEY in your shell.",
            file=sys.stderr,
        )
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    try:
        brief = None
        for kind, a, b in run_workflow(client, args.competitor, args.segment):
            if kind == "step" and b == "start":
                print(f"[{a}/3] {STEP_LABELS[a]}...")
            elif kind == "complete":
                brief = a
    except RadarError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"radar_{slugify(args.competitor)}_{timestamp}.json"
    with open(filename, "w") as f:
        json.dump(brief, f, indent=2)

    print(f"\nDone. Brief saved to {filename}\n")
    print(f"Positioning: {brief.get('positioning')}")
    print(f"Strengths: {len(brief.get('strengths') or [])} found")
    print(f"Weaknesses: {len(brief.get('weaknesses') or [])} found")
    print(f"Market gaps: {len(brief.get('market_gaps') or [])} found")


if __name__ == "__main__":
    main()
