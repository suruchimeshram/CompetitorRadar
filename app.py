#!/usr/bin/env python3
"""CompetitorRadar web UI: a Flask app that streams the 3-step Claude
workflow's progress to the browser via Server-Sent Events."""

import json
import os
from datetime import datetime

import anthropic
from dotenv import load_dotenv
from flask import Flask, Response, render_template, request

from radar_core import RadarError, run_workflow, slugify

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__)

OUTPUT_DIR = os.path.join(BASE_DIR, "generated_briefs")


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate")
def api_generate():
    competitor = (request.args.get("competitor") or "").strip()
    segment = (request.args.get("segment") or "").strip()

    def error_stream(message):
        yield sse("error", {"message": message})

    if not competitor or not segment:
        return Response(
            error_stream("Both competitor name and market segment are required."),
            mimetype="text/event-stream",
        )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return Response(
            error_stream("ANTHROPIC_API_KEY is not set on the server. Add it to .env and restart."),
            mimetype="text/event-stream",
        )

    client = anthropic.Anthropic(api_key=api_key)

    def stream():
        try:
            for kind, a, b in run_workflow(client, competitor, segment):
                if kind == "step":
                    yield sse("step", {"step": a, "status": b})
                elif kind == "complete":
                    brief = a
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"radar_{slugify(competitor)}_{timestamp}.json"
                    os.makedirs(OUTPUT_DIR, exist_ok=True)
                    with open(os.path.join(OUTPUT_DIR, filename), "w") as f:
                        json.dump(brief, f, indent=2)
                    yield sse("complete", {"brief": brief, "filename": filename})
        except RadarError as e:
            yield sse("error", {"message": str(e)})
        except Exception as e:
            yield sse("error", {"message": f"Unexpected error: {e}"})

    return Response(stream(), mimetype="text/event-stream")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    app.run(host="127.0.0.1", port=port, debug=False)
