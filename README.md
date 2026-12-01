# METAR Reader

A small Flask app that turns airport weather reports (METARs) into plain English.

```
KHIO 052253Z 00000KT 10SM CLR 27/11 A3005 RMK AO2 SLP172 T02670106
→ Clear skies, 80°F (27°C). Calm winds. Visibility 10 miles or more.
```

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py          # open http://127.0.0.1:8000
```

Enter a 4-letter ICAO code (`KHIO`, `EGLL`) or a 3-letter US code (`SFO` becomes `KSFO`).

## Files

- `app.py`: Flask routes. `/` is the web page and `/api/metar/<code>` returns JSON. Reports come from `https://aviationweather.gov/api/data/metar`.
- `metar_decoder.py`: the decoder. It reads wind, visibility, weather, clouds, temperature, dew point, pressure and the precise temperature in the remarks.
- `templates/index.html`: the page (light and dark themes, works on phones).
- `test_metar_decoder.py`: tests. Run them with `.venv/bin/python -m pytest`.
