# METAR Reader


A small Flask web app that turns airport weather reports (METARs) into plain English. This was a test to leverage Claude Code

Pilots and weather services use METARs, but they are hard to read:

```
METAR KSFO 012056Z 04003KT 10SM FEW006 BKN033 15/12 A2961 RMK AO2 SLP026 T01500117 58015
```

METAR Reader turns that into:

> Mostly cloudy, 59°F (15°C). Wind from the northeast at 3 mph. Visibility 10 miles or more.

## Features

- **Look up any airport** by its 4-letter ICAO code (`KSFO`, `EGLL`, `RJTT`). You can also use a 3-letter US code: `SFO` becomes `KSFO`.
- **Live data** from the [Aviation Weather Center](https://aviationweather.gov/data/api/). No API key needed.
- **Plain-English summary** plus a detailed breakdown: temperature, dew point, humidity, wind and gusts, visibility, weather (rain, snow, thunderstorms…), cloud layers and pressure.
- **JSON API** at `/api/metar/<code>` for scripts and other apps.
- **Responsive page** with light and dark themes.

## Requirements

- Python 3.10 or newer
- An internet connection (reports are fetched live)

## Installation

```bash
git clone https://github.com/jamesvnguyen/test-metar-reader.git
cd test-metar-reader

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

## Usage

Start the development server:

```bash
python app.py
```

Then open <http://127.0.0.1:8000>, type an airport code and press enter.

To turn on Flask's debug mode (auto-reload and in-browser tracebacks) while developing:

```bash
FLASK_DEBUG=1 python app.py
```


### JSON API

```bash
curl http://127.0.0.1:8000/api/metar/SFO
```

```json
{
  "station": "KSFO",
  "observed_time_utc": "20:56 UTC",
  "summary": "Mostly cloudy, 59°F (15°C). Wind from the northeast at 3 mph. Visibility 10 miles or more.",
  "temperature_c": 15.0,
  "temperature_f": 59,
  "humidity_percent": 81,
  "wind": { "direction": 40, "variable": false, "speed_kt": 3, "gust_kt": null },
  "clouds": [
    { "cover": "FEW", "height_ft": 600, "type": null },
    { "cover": "BKN", "height_ft": 3300, "type": null }
  ],
  "altimeter": { "inhg": 29.61, "hpa": 1003 },
  "...": "..."
}
```

Errors such as a bad code, an unknown airport or the weather service being down return HTTP 400 with a message:

```json
{ "error": "No weather report found for KZZZ. Check the airport code and try again." }
```

## Running the tests

The project uses [pytest](https://docs.pytest.org/). It's in `requirements.txt`, so it's already installed if you followed the steps above.

```bash
python -m pytest               # run all tests
python -m pytest -v            # list each test by name
python -m pytest test_app.py   # run one file
python -m pytest -k fog        # run tests whose name contains "fog"
```

The tests never call the real weather service. They replace `requests.get` with a fake that returns mock METAR readings, so they run offline in well under a second and give the same result every time. Faking only the network call means the app's real code still runs: cleaning up the airport code, picking the newest report, and handling errors.

### What's tested

**`test_app.py`** covers the Flask app:

| Area | What's checked |
|---|---|
| Airport codes | Lowercase and padded input, `SFO` → `KSFO`, codes with digits, and invalid input |
| Fetching reports | Sends the right code and timeout, picks the newest of several reports, unknown airport (empty 204 response), network errors, HTTP 404/500/503 |
| Decoding mock METARs | Clear skies, rain with gusts, freezing fog below 0°C, and a metric UK report, each checked against its exact plain-English summary |
| Web page (`/`) | Empty form, full report, error box, and user input is escaped so HTML can't be injected |
| JSON API (`/api/metar/<code>`) | All decoded fields, metric pressure conversion, and 400 errors with a message |

**`test_metar_decoder.py`** covers the decoder: precise temperatures from remarks, cloud layers, fractional visibility, gusts, variable wind, thunderstorms, international reports and automated stations.

### Adding a test case

To test a new kind of weather, add a mock METAR and the summary you expect to `test_lookup_interprets_mock_metars` in `test_app.py`:

```python
(
    "METAR KBOS 011754Z 05012KT 2SM SN OVC015 M01/M03 A3002",
    "Overcast with snow, 30°F (-1°C). Wind from the northeast at 14 mph. Visibility 2 miles.",
),
```

Work out the expected summary from the METAR yourself instead of copying the app's output. Otherwise the test only confirms what the code already does, not that it's right.

## Project structure

```
.
├── app.py                  # Flask routes, input checks and the weather-service call
├── metar_decoder.py        # Parses raw METARs and builds the plain-English text
├── templates/index.html    # Web page
├── test_app.py            # Tests for the Flask app (mocked weather service)
├── test_metar_decoder.py   # Tests for the METAR decoder
├── requirements.txt
└── LICENSE
```

## Deploying

`python app.py` runs Flask's debug server, which is for local development only. In production, use a WSGI server such as [gunicorn](https://gunicorn.org/):

```bash
pip install gunicorn
gunicorn -b 0.0.0.0:8000 app:app
```

## Disclaimer

This project is for learning and general information. It is **not** an official source of weather information and must not be used for flight planning or navigation.

## License

Released under the [MIT License](LICENSE).

## Acknowledgements

Weather data comes from the [NOAA Aviation Weather Center](https://aviationweather.gov/).
