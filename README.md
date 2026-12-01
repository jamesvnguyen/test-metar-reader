# METAR Reader

A small Flask web app that turns airport weather reports (METARs) into plain English.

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

> The app uses port 8000 because macOS AirPlay Receiver uses port 5000.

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

The tests use sample METARs and a mocked weather service, so they run offline.

```bash
python -m pytest
```

## Project structure

```
.
├── app.py                  # Flask routes, input checks and the weather-service call
├── metar_decoder.py        # Parses raw METARs and builds the plain-English text
├── templates/index.html    # Web page
├── test_metar_decoder.py   # pytest tests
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
