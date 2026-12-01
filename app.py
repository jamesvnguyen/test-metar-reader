"""METAR Reader: a Flask app that fetches and decodes airport weather reports."""

from __future__ import annotations

import re

import requests
from flask import Flask, jsonify, render_template, request

from metar_decoder import MetarParseError, decode_metar

METAR_API_URL = "https://aviationweather.gov/api/data/metar"
REQUEST_TIMEOUT_SECONDS = 10
CODE_RE = re.compile(r"^[A-Z0-9]{3,4}$")

app = Flask(__name__)


class MetarLookupError(Exception):
    """A user-facing error while looking up a METAR."""


def normalize_code(code: str) -> str:
    """Uppercase and validate an airport code. 3-letter US codes get a 'K' prefix."""
    code = (code or "").strip().upper()
    if not CODE_RE.match(code):
        raise MetarLookupError("Please enter a 3 or 4 character airport code, like KHIO or SFO.")
    if len(code) == 3 and code.isalpha():
        code = "K" + code  # e.g. SFO -> KSFO (contiguous US ICAO codes)
    return code


def fetch_metar(code: str) -> str:
    """Fetch the latest raw METAR text for an ICAO airport code."""
    try:
        resp = requests.get(
            METAR_API_URL,
            params={"ids": code, "format": "raw"},
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": "metar-reader/1.0"},
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise MetarLookupError("Couldn't reach the weather service. Please try again in a moment.") from exc

    lines = [line.strip() for line in resp.text.splitlines() if line.strip()]
    if not lines:
        raise MetarLookupError(f"No weather report found for {code}. Check the airport code and try again.")
    return lines[0]


def lookup(code: str):
    icao = normalize_code(code)
    raw = fetch_metar(icao)
    try:
        return decode_metar(raw)
    except MetarParseError as exc:
        raise MetarLookupError(f"Got a report for {icao} but couldn't decode it: {exc}") from exc


@app.route("/")
def index():
    code = request.args.get("code", "").strip()
    report, error = None, None
    if code:
        try:
            report = lookup(code)
        except MetarLookupError as exc:
            error = str(exc)
    return render_template("index.html", code=code.upper(), report=report, error=error)


@app.route("/api/metar/<code>")
def api_metar(code: str):
    try:
        return jsonify(lookup(code).to_dict())
    except MetarLookupError as exc:
        return jsonify({"error": str(exc)}), 400


if __name__ == "__main__":
    # Port 5000 is taken by macOS AirPlay Receiver, which answers with HTTP 403.
    app.run(debug=True, port=8000)
