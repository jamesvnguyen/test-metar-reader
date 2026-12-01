"""METAR Reader: a Flask app that fetches and decodes airport weather reports.

The user enters an airport code. The app downloads the latest METAR for that
airport from the Aviation Weather Center and decodes it into plain English
with ``metar_decoder``.

Routes:
    GET /                  HTML page with a search form and the decoded report.
    GET /api/metar/<code>  The decoded report as JSON.

Run locally with ``python app.py`` and open http://127.0.0.1:8000.
"""

from __future__ import annotations

import os
import re

import requests
from flask import Flask, jsonify, render_template, request

from metar_decoder import DecodedMetar, MetarParseError, decode_metar

# Public Aviation Weather Center API. With ``format=raw`` it returns plain
# METAR text, one report per line.
METAR_API_URL = "https://aviationweather.gov/api/data/metar"

# Wait this many seconds for the weather service, so a slow upstream can't
# hang a request.
REQUEST_TIMEOUT_SECONDS = 10

# Accepts a 3-character IATA code (e.g. SFO) or a 4-character ICAO code
# (e.g. KSFO, EGLL). Codes are uppercased before they are checked.
CODE_RE = re.compile(r"^[A-Z0-9]{3,4}$")

app = Flask(__name__)


class MetarLookupError(Exception):
    """An error whose message is safe to show to the user.

    Both routes catch this exception and show ``str(exc)`` to the user, so
    the message must be friendly and must not contain internal details.
    """


def normalize_code(code: str) -> str:
    """Clean up and validate an airport code the user typed.

    Removes whitespace and uppercases the code. A 3-letter code is assumed to
    be a contiguous-US airport and gets a ``K`` prefix to make it an ICAO
    code.

    Args:
        code: The code the user typed, e.g. ``" sfo "`` or ``"EGLL"``.

    Returns:
        The ICAO code, e.g. ``"KSFO"``.

    Raises:
        MetarLookupError: If the code is not 3 or 4 letters or digits.
    """
    code = (code or "").strip().upper()
    if not CODE_RE.match(code):
        raise MetarLookupError("Please enter a 3 or 4 character airport code, like KHIO or SFO.")
    if len(code) == 3 and code.isalpha():
        code = "K" + code  # e.g. SFO -> KSFO (contiguous US ICAO codes)
    return code


def fetch_metar(code: str) -> str:
    """Download the latest raw METAR for an airport.

    Args:
        code: A 4-character ICAO airport code, e.g. ``"KSFO"``.

    Returns:
        The raw METAR text, e.g. ``"METAR KSFO 052256Z 28012KT 10SM FEW008 ..."``.

    Raises:
        MetarLookupError: If the weather service can't be reached, returns
            an HTTP error, or has no report for this airport.
    """
    try:
        resp = requests.get(
            METAR_API_URL,
            params={"ids": code, "format": "raw"},
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": "metar-reader/1.0"},
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        # Keep the original error as the cause for logs, but show the user a
        # generic message.
        raise MetarLookupError("Couldn't reach the weather service. Please try again in a moment.") from exc

    # An unknown airport gives an empty 204 response, not a 404. If the
    # service returns more than one report, the first one is the newest.
    lines = [line.strip() for line in resp.text.splitlines() if line.strip()]
    if not lines:
        raise MetarLookupError(f"No weather report found for {code}. Check the airport code and try again.")
    return lines[0]


def lookup(code: str) -> DecodedMetar:
    """Normalize a code, download its METAR and decode it.

    Both routes call this function.

    Args:
        code: The airport code as the user typed it.

    Returns:
        The decoded report.

    Raises:
        MetarLookupError: If any step fails. Decoder errors are turned into
            this exception too, so callers only need to handle one type.
    """
    icao = normalize_code(code)
    raw = fetch_metar(icao)
    try:
        return decode_metar(raw)
    except MetarParseError as exc:
        raise MetarLookupError(f"Got a report for {icao} but couldn't decode it: {exc}") from exc


@app.route("/")
def index() -> str:
    """Show the search page, plus the report or an error if ``?code=`` is given."""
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
    """Return the decoded report as JSON.

    Returns:
        The report dictionary with status 200, or ``{"error": "..."}`` with
        status 400 if the lookup fails.
    """
    try:
        return jsonify(lookup(code).to_dict())
    except MetarLookupError as exc:
        return jsonify({"error": str(exc)}), 400


if __name__ == "__main__":
    # Port 5000 is taken by macOS AirPlay Receiver, which answers with HTTP 403.
    # Debug mode is off unless FLASK_DEBUG=1 is set, because the debugger lets
    # anyone who can reach the page run code. Use a production WSGI server such
    # as gunicorn when deploying.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=8000)
