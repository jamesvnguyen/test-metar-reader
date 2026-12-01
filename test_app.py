"""Unit tests for app.py.

The weather service is never called. ``requests.get`` is replaced with a fake
that returns mock METAR text, so these tests run offline and still cover the
real fetching, normalizing and error-handling code in app.py.
"""

import pytest
import requests

import app as app_module
from app import MetarLookupError, app, fetch_metar, lookup, normalize_code

KHIO_CLEAR = "METAR KHIO 052253Z 00000KT 10SM CLR 27/11 A3005 RMK AO2 SLP172 T02670106"
KSEA_RAIN = "METAR KSEA 011753Z 20018G28KT 3SM -RA BR OVC010 09/08 A2978"
KORD_FOG = "METAR KORD 011751Z 36005KT 1/4SM FZFG VV002 M03/M04 A3010"
EGLL_INTL = "METAR EGLL 011750Z 24010KT 9999 FEW030 12/08 Q1015 NOSIG"


class FakeResponse:
    """The parts of ``requests.Response`` that fetch_metar uses."""

    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


@pytest.fixture
def fake_service(monkeypatch):
    """Replace requests.get and record each call.

    Set ``fake.response`` to the FakeResponse to return, or ``fake.error`` to
    an exception to raise. ``fake.calls`` holds the kwargs of each call.
    """

    class Fake:
        response = FakeResponse()
        error = None
        calls = []

    def fake_get(url, **kwargs):
        Fake.calls.append({"url": url, **kwargs})
        if Fake.error:
            raise Fake.error
        return Fake.response

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    return Fake


@pytest.fixture
def client():
    return app.test_client()


# ---------------------------------------------------------------- normalize_code

@pytest.mark.parametrize(
    "typed, expected",
    [
        ("KSFO", "KSFO"),
        ("ksfo", "KSFO"),
        ("  egll ", "EGLL"),
        ("SFO", "KSFO"),   # 3-letter US code gets the K prefix
        ("sfo", "KSFO"),
        ("K1A", "K1A"),    # 3 characters with a digit is not a US airport code
        ("00AK", "00AK"),  # small airfields can have digits
    ],
)
def test_normalize_code_accepts_valid_codes(typed, expected):
    assert normalize_code(typed) == expected


@pytest.mark.parametrize("typed", ["", "   ", "KS", "KSFOX", "K-SF", "!!", "<b>", None])
def test_normalize_code_rejects_invalid_codes(typed):
    with pytest.raises(MetarLookupError, match="3 or 4 character airport code"):
        normalize_code(typed)


# ---------------------------------------------------------------- fetch_metar

def test_fetch_metar_calls_service_with_code_and_timeout(fake_service):
    fake_service.response = FakeResponse(KHIO_CLEAR + "\n")
    assert fetch_metar("KHIO") == KHIO_CLEAR

    (call,) = fake_service.calls
    assert call["url"] == app_module.METAR_API_URL
    assert call["params"] == {"ids": "KHIO", "format": "raw"}
    assert call["timeout"] == app_module.REQUEST_TIMEOUT_SECONDS


def test_fetch_metar_returns_first_report_when_several_are_sent(fake_service):
    older = "METAR KHIO 052153Z 00000KT 10SM CLR 25/11 A3006"
    fake_service.response = FakeResponse(f"\n  {KHIO_CLEAR}  \n{older}\n")
    assert fetch_metar("KHIO") == KHIO_CLEAR


@pytest.mark.parametrize("body", ["", "\n", "   \n  \n"])
def test_fetch_metar_unknown_airport(fake_service, body):
    # The service answers an unknown airport with an empty 204.
    fake_service.response = FakeResponse(body, status_code=204)
    with pytest.raises(MetarLookupError, match="No weather report found for KZZZ"):
        fetch_metar("KZZZ")


@pytest.mark.parametrize(
    "error",
    [requests.ConnectionError("down"), requests.Timeout("slow")],
)
def test_fetch_metar_network_failure(fake_service, error):
    fake_service.error = error
    with pytest.raises(MetarLookupError, match="Couldn't reach the weather service") as exc_info:
        fetch_metar("KHIO")
    assert exc_info.value.__cause__ is error  # original error kept for logs


@pytest.mark.parametrize("status", [404, 500, 503])
def test_fetch_metar_http_error(fake_service, status):
    fake_service.response = FakeResponse("Server error", status_code=status)
    with pytest.raises(MetarLookupError, match="Couldn't reach the weather service"):
        fetch_metar("KHIO")


# ---------------------------------------------------------------- lookup

@pytest.mark.parametrize(
    "metar, summary",
    [
        (
            KHIO_CLEAR,
            "Clear skies, 80°F (27°C). Calm winds. Visibility 10 miles or more.",
        ),
        (
            KSEA_RAIN,
            "Overcast with light rain, mist, 48°F (9°C). "
            "Wind from the south-southwest at 21 mph, gusting to 32 mph. Visibility 3 miles.",
        ),
        (
            KORD_FOG,
            "Sky obscured with freezing fog, 27°F (-3°C). "
            "Wind from the north at 6 mph. Visibility 1/4 mile.",
        ),
        (
            EGLL_INTL,
            "Mostly sunny, 54°F (12°C). Wind from the west-southwest at 12 mph. "
            "Visibility 10 km or more.",
        ),
    ],
    ids=["clear", "rain-and-gusts", "freezing-fog", "international"],
)
def test_lookup_interprets_mock_metars(fake_service, metar, summary):
    fake_service.response = FakeResponse(metar)
    report = lookup(metar.split()[1])
    assert report.summary == summary


def test_lookup_uses_normalized_code(fake_service):
    fake_service.response = FakeResponse(KHIO_CLEAR)
    lookup(" sfo ")
    assert fake_service.calls[0]["params"]["ids"] == "KSFO"


def test_lookup_rejects_bad_code_without_calling_service(fake_service):
    with pytest.raises(MetarLookupError):
        lookup("??")
    assert fake_service.calls == []


def test_lookup_wraps_decoder_errors(fake_service):
    # A report with no station identifier can't be decoded.
    fake_service.response = FakeResponse("METAR")
    with pytest.raises(MetarLookupError, match="Got a report for KHIO but couldn't decode it"):
        lookup("KHIO")


# ---------------------------------------------------------------- GET /

def test_index_without_code_shows_empty_form(client, fake_service):
    resp = client.get("/")
    assert resp.status_code == 200
    page = resp.get_data(as_text=True)
    assert '<form method="get" action="/">' in page
    assert 'role="alert"' not in page
    assert fake_service.calls == []


def test_index_shows_decoded_report(client, fake_service):
    fake_service.response = FakeResponse(KSEA_RAIN)
    resp = client.get("/?code=ksea")
    page = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert 'value="KSEA"' in page  # code is uppercased in the form
    assert "Overcast with light rain, mist, 48°F (9°C)." in page
    assert "<dt>Humidity</dt><dd>93%</dd>" in page  # 9°C temp, 8°C dew point
    assert "<dt>Pressure</dt><dd>29.78 inHg (1008 hPa)</dd>" in page
    assert KSEA_RAIN in page  # raw METAR is shown too


def test_index_shows_friendly_error(client, fake_service):
    fake_service.response = FakeResponse("", status_code=204)
    resp = client.get("/?code=KZZZ")
    page = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert 'role="alert"' in page
    assert "No weather report found for KZZZ" in page


def test_index_escapes_user_input(client, fake_service):
    resp = client.get("/?code=<script>")
    page = resp.get_data(as_text=True)
    assert "<script>" not in page
    assert "&lt;SCRIPT&gt;" in page


# ---------------------------------------------------------------- GET /api/metar/<code>

def test_api_returns_decoded_json(client, fake_service):
    fake_service.response = FakeResponse(KORD_FOG)
    resp = client.get("/api/metar/ord")
    data = resp.get_json()

    assert resp.status_code == 200
    assert fake_service.calls[0]["params"]["ids"] == "KORD"
    assert data["station"] == "KORD"
    assert data["raw"] == KORD_FOG
    assert data["temperature_c"] == -3
    assert data["temperature_f"] == 27
    assert data["wind"] == {"direction": 360, "variable": False, "speed_kt": 5, "gust_kt": None}
    assert data["visibility"]["text"] == "1/4 mile"
    assert data["weather"] == ["freezing fog"]
    assert data["clouds"] == [{"cover": "VV", "height_ft": 200, "type": None}]
    assert data["altimeter"] == {"inhg": 30.1, "hpa": 1019}
    assert {"label": "Weather", "value": "Freezing fog"} in data["details"]


def test_api_metric_units(client, fake_service):
    fake_service.response = FakeResponse(EGLL_INTL)
    data = client.get("/api/metar/EGLL").get_json()
    assert data["altimeter"] == {"inhg": 29.97, "hpa": 1015}
    assert data["visibility"]["text"] == "10 km or more"


@pytest.mark.parametrize(
    "setup, code, message",
    [
        (lambda f: None, "!!", "3 or 4 character airport code"),
        (lambda f: setattr(f, "response", FakeResponse("", 204)), "KZZZ", "No weather report found"),
        (lambda f: setattr(f, "error", requests.Timeout()), "KHIO", "Couldn't reach the weather service"),
    ],
    ids=["bad-code", "unknown-airport", "service-down"],
)
def test_api_errors_return_400_with_message(client, fake_service, setup, code, message):
    setup(fake_service)
    resp = client.get(f"/api/metar/{code}")
    assert resp.status_code == 400
    assert message in resp.get_json()["error"]
