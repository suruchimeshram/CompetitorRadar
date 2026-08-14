#!/usr/bin/env python3
"""CompetitorRadar: multi-step Claude workflow that produces a structured
competitive intelligence brief for a given competitor + market segment."""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
import anthropic

MODEL = "claude-sonnet-5"

SCHEMA_FIELDS = [
    "competitor",
    "market_segment",
    "generated_at",
    "positioning",
    "features",
    "target_market",
    "pricing",
    "strengths",
    "weaknesses",
    "market_gaps",
    "recommendations",
]


def call_claude(client, system, user_prompt, max_tokens=1500):
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user_prompt}],
        )
        for block in response.content:
            if block.type == "text":
                return block.text
        raise RuntimeError("No text block found in Claude response")
    except anthropic.APIConnectionError as e:
        print(f"Error: could not connect to the Anthropic API ({e})", file=sys.stderr)
        sys.exit(1)
    except anthropic.RateLimitError as e:
        print(f"Error: rate limited by the Anthropic API ({e})", file=sys.stderr)
        sys.exit(1)
    except anthropic.APIStatusError as e:
        print(f"Error: Anthropic API returned an error (status {e.status_code}): {e.message}", file=sys.stderr)
        sys.exit(1)
    except anthropic.APIError as e:
        print(f"Error: Anthropic API request failed ({e})", file=sys.stderr)
        sys.exit(1)


def step_research(client, competitor, segment):
    system = (
        "You are a market research analyst. Research the given company as it "
        "competes in the given market segment. Be specific and concrete; use "
        "your knowledge of the company's public positioning, product, and pricing."
    )
    prompt = (
        f"Competitor: {competitor}\n"
        f"Market segment: {segment}\n\n"
        "Provide a research brief covering:\n"
        "1. Positioning (how they present themselves in the market)\n"
        "2. Key product features relevant to this segment\n"
        "3. Target market / ideal customer profile\n"
        "4. Pricing model and tiers (as best known)\n\n"
        "Write in clear prose, organized under those four headings."
    )
    return call_claude(client, system, prompt)


def step_gap_analysis(client, competitor, segment, research_notes):
    system = (
        "You are a competitive strategy analyst. Given research notes on a "
        "competitor, evaluate them against what an ideal product in this "
        "market segment would offer."
    )
    prompt = (
        f"Competitor: {competitor}\n"
        f"Market segment: {segment}\n\n"
        f"Research notes:\n{research_notes}\n\n"
        "Analyze:\n"
        "1. Strengths relative to the ideal product in this segment\n"
        "2. Weaknesses relative to the ideal product in this segment\n"
        "3. Market gaps this competitor is not addressing\n\n"
        "Write in clear prose, organized under those three headings."
    )
    return call_claude(client, system, prompt)


def step_structured_brief(client, competitor, segment, research_notes, gap_notes):
    system = (
        "You produce structured competitive intelligence briefs. Respond with "
        "ONLY a single valid JSON object matching the requested schema — no "
        "markdown fences, no commentary, no leading or trailing text."
    )
    schema_example = {
        "competitor": "string",
        "market_segment": "string",
        "positioning": "string",
        "features": ["string", "..."],
        "target_market": "string",
        "pricing": "string",
        "strengths": ["string", "..."],
        "weaknesses": ["string", "..."],
        "market_gaps": ["string", "..."],
        "recommendations": ["string", "..."],
    }
    prompt = (
        f"Competitor: {competitor}\n"
        f"Market segment: {segment}\n\n"
        f"Research notes:\n{research_notes}\n\n"
        f"Gap analysis:\n{gap_notes}\n\n"
        "Synthesize the above into a single JSON object with exactly these keys "
        f"(types shown as example): {json.dumps(schema_example)}\n\n"
        "'recommendations' should be actionable suggestions for how a competing "
        "product could close the identified gaps. Return ONLY the JSON object."
    )
    raw = call_claude(client, system, prompt, max_tokens=2000)
    return raw


def extract_json(raw_text):
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def slugify(name):
    slug = re.sub(r"[^a-zA-Z0-9]+", "", name).lower()
    return slug or "competitor"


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

    print(f"[1/3] Researching {args.competitor} in the {args.segment} segment...")
    research_notes = step_research(client, args.competitor, args.segment)

    print("[2/3] Analyzing competitive gaps...")
    gap_notes = step_gap_analysis(client, args.competitor, args.segment, research_notes)

    print("[3/3] Generating structured brief...")
    raw_brief = step_structured_brief(client, args.competitor, args.segment, research_notes, gap_notes)

    try:
        brief = extract_json(raw_brief)
    except json.JSONDecodeError:
        print("Warning: first attempt returned invalid JSON, retrying once...", file=sys.stderr)
        raw_brief = step_structured_brief(client, args.competitor, args.segment, research_notes, gap_notes)
        try:
            brief = extract_json(raw_brief)
        except json.JSONDecodeError as e:
            print(f"Error: could not parse structured brief as JSON after retry ({e})", file=sys.stderr)
            print("Raw model output:\n" + raw_brief, file=sys.stderr)
            sys.exit(1)

    brief["competitor"] = args.competitor
    brief["market_segment"] = args.segment
    brief["generated_at"] = datetime.now(timezone.utc).isoformat()
    brief = {field: brief.get(field) for field in SCHEMA_FIELDS}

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
