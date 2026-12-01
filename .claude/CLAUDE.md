# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # one-time setup
.venv/bin/python -m pytest                       # all tests (offline, <1s)
.venv/bin/python -m pytest test_app.py -k fog    # one file / tests matching a name
.venv/bin/python app.py                          # http://127.0.0.1:8000
FLASK_DEBUG=1 .venv/bin/python app.py            # with debugger and auto-reload
```

No linter, formatter or type checker is configured. Python 3.10+ (uses `X | None` hints).

## Architecture

A Flask app that fetches the latest METAR for an airport from aviationweather.gov and decodes it into plain English.

- `app.py`: routes and the network call. `GET /` renders `templates/index.html`; `GET /api/metar/<code>` returns JSON. Both go through `lookup()` → `normalize_code()` → `fetch_metar()` → `decode_metar()`.
- `metar_decoder.py`: pure parsing with no I/O. `decode_metar()` returns a `DecodedMetar` dataclass with structured fields, a one-line `summary`, and `details` (label/value pairs shown on the page). `to_dict()` is the JSON API's shape.
- Errors: every failure the user can cause, or that the weather service can cause, becomes a `MetarLookupError`. Both routes show its message directly, so the message must be friendly and must not contain internal details. Decoder failures (`MetarParseError`) get wrapped in `lookup()`.

## Weather service behavior

- `https://aviationweather.gov/api/data/metar?ids=<ICAO>&format=raw`. Public, no key.
- Unknown airport: **HTTP 204 with an empty body**, not a 404.
- Several reports may come back, newest first. The app uses the first.
- Reports start with `METAR` or `SPECI`, and the decoder strips that prefix.

## Tests

- `test_app.py` replaces `requests.get` with a fake (the `fake_service` fixture). Tests must never call the real service.
- `test_metar_decoder.py` tests the decoder directly.
- When adding a mock METAR case, **work out the expected summary by hand** from the METAR codes. Don't paste the decoder's current output, or the test only confirms what the code already does.
- Unit conversions to check against: knots × 1.15078 → mph; °F = °C × 9/5 + 32; inHg × 33.8639 → hPa; compass points every 22.5°.

## Rules

- Keep `debug=True` out of the code. Debug mode stays opt-in through `FLASK_DEBUG=1`, because Werkzeug's debugger allows code execution.
- Keep the 10-second request timeout and the airport-code check (`^[A-Z0-9]{3,4}$`). They stop the app from being used to reach other URLs or hang.
- The app uses port 8000 because macOS AirPlay uses port 5000.
- Never commit `.env`, `secrets/` or `.venv/`.
- Update the README when routes, setup or test commands change.
- The project's Claude settings block `curl`. To check the running app, use Flask's test client or Python's `urllib`.
