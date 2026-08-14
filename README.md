# CompetitorRadar

A tool that runs a **multi-step agentic workflow with the Claude API** to generate a structured competitive intelligence brief for a given competitor and market segment — available both as a polished web UI and a CLI.

Given a competitor name and a market segment, it:

1. **Researches** the competitor — positioning, key features, target market, pricing.
2. **Analyzes gaps** — strengths, weaknesses, and market gaps vs. an "ideal product" in that segment.
3. **Generates a structured JSON brief** synthesizing steps 1 and 2 into a fixed schema, ready to feed into a dashboard, spreadsheet, or further analysis.

Each step is a separate Claude API call, with each step's output passed as context into the next — a simple example of a chained/agentic LLM workflow. Both the web app and the CLI share the exact same workflow code in [`radar_core.py`](radar_core.py).

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# then edit .env and set ANTHROPIC_API_KEY=sk-ant-...
```

You'll need an Anthropic API key from [console.anthropic.com](https://console.anthropic.com/).

## Web UI

```bash
python app.py
```

Then open **http://localhost:5050**. Enter a competitor and market segment and watch the three-step workflow run live — each step lights up as it starts and completes, then the results render as a full competitive intelligence dashboard (positioning, target market, pricing, features, strengths/weaknesses/gaps, and recommendations), with a "Download JSON" button to save the brief.

The Flask backend streams step-by-step progress to the browser using **Server-Sent Events**, so the UI updates in real time rather than showing a single spinner for the whole 15-30 second workflow. Generated briefs are saved to `generated_briefs/` (gitignored).

## CLI

```bash
python radar.py "Salesforce" "CRM"
```

This prints progress for each of the three steps, then writes a timestamped JSON file to the current directory, e.g.:

```
radar_salesforce_20260814_143210.json
```

and prints a short summary to stdout.

## Output schema

```json
{
  "competitor": "string",
  "market_segment": "string",
  "generated_at": "ISO 8601 timestamp",
  "positioning": "string",
  "features": ["string", "..."],
  "target_market": "string",
  "pricing": "string",
  "strengths": ["string", "..."],
  "weaknesses": ["string", "..."],
  "market_gaps": ["string", "..."],
  "recommendations": ["string", "..."]
}
```

See [`sample_output/`](sample_output/) for full examples, including a real end-to-end run against the live API, without needing to run the tool yourself.

## How the workflow works

[`radar_core.py`](radar_core.py) drives three sequential calls to the Claude API (`claude-sonnet-5`):

- **Step 1 — Research**: a system prompt frames Claude as a market research analyst; the response is free-text research notes.
- **Step 2 — Gap analysis**: the research notes are passed back in as context, and Claude evaluates the competitor's strengths, weaknesses, and unaddressed market gaps.
- **Step 3 — Structured brief**: both prior outputs are passed in, and Claude is asked to return **only** a JSON object matching the schema above. If the response isn't valid JSON, the workflow retries the call once before failing with a clear error.

`radar.py` (CLI) and `app.py` (web) both call `run_workflow()` from `radar_core.py` — the CLI prints progress to stdout, the web app streams the same progress events to the browser as SSE.

## Error handling

The workflow handles and reports, with a non-zero exit code (CLI) or an error banner (web):
- Missing `ANTHROPIC_API_KEY`
- API connection failures
- Rate limiting
- Other Anthropic API errors
- Malformed JSON from the final step (one automatic retry, then a clear failure with the raw model output for debugging)

## Limitations

- Research is based on Claude's model knowledge at training time — this tool does **not** perform live web search. For live/up-to-date competitor data, you'd extend Step 1 to use a web-search or browsing tool.
- Output quality depends on how well-known the competitor is; niche or very new companies will produce thinner briefs.
- The web app is intended for local/demo use (`app.run` with Flask's built-in server) — it is not configured for production deployment.

## Project structure

```
CompetitorRadar/
├── radar_core.py            # shared 3-step Claude workflow (used by both CLI and web app)
├── radar.py                 # CLI entry point
├── app.py                   # Flask web app (SSE-streamed progress + results dashboard)
├── templates/
│   └── index.html
├── static/
│   ├── css/style.css
│   └── js/app.js
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── sample_output/
    ├── radar_salesforce_sample.json
    └── radar_salesforce_live_run_example.json
```
