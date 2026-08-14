"""Shared multi-step Claude workflow used by both the CLI (radar.py) and the
web app (app.py): research -> gap analysis -> structured JSON brief."""

import json
import re
from datetime import datetime, timezone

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


class RadarError(Exception):
    """Raised for any Claude API or parsing failure in the workflow."""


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
        raise RadarError("No text block found in Claude response")
    except anthropic.APIConnectionError as e:
        raise RadarError(f"could not connect to the Anthropic API ({e})") from e
    except anthropic.RateLimitError as e:
        raise RadarError(f"rate limited by the Anthropic API ({e})") from e
    except anthropic.APIStatusError as e:
        raise RadarError(f"Anthropic API returned an error (status {e.status_code}): {e.message}") from e
    except anthropic.APIError as e:
        raise RadarError(f"Anthropic API request failed ({e})") from e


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
    return call_claude(client, system, prompt, max_tokens=2000)


def extract_json(raw_text):
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def slugify(name):
    slug = re.sub(r"[^a-zA-Z0-9]+", "", name).lower()
    return slug or "competitor"


def run_workflow(client, competitor, segment):
    """Generator driving the full 3-step workflow.

    Yields ("step", step_number, status) at the start and end of each step,
    then finally yields ("complete", brief_dict, None). Used by both the CLI
    and the web app so progress reporting and the actual API calls share one
    code path.
    """
    yield ("step", 1, "start")
    research_notes = step_research(client, competitor, segment)
    yield ("step", 1, "done")

    yield ("step", 2, "start")
    gap_notes = step_gap_analysis(client, competitor, segment, research_notes)
    yield ("step", 2, "done")

    yield ("step", 3, "start")
    raw_brief = step_structured_brief(client, competitor, segment, research_notes, gap_notes)
    try:
        brief = extract_json(raw_brief)
    except json.JSONDecodeError:
        raw_brief = step_structured_brief(client, competitor, segment, research_notes, gap_notes)
        try:
            brief = extract_json(raw_brief)
        except json.JSONDecodeError as e:
            raise RadarError(f"could not parse structured brief as JSON after retry ({e})") from e
    yield ("step", 3, "done")

    brief["competitor"] = competitor
    brief["market_segment"] = segment
    brief["generated_at"] = datetime.now(timezone.utc).isoformat()
    brief = {field: brief.get(field) for field in SCHEMA_FIELDS}
    yield ("complete", brief, None)
