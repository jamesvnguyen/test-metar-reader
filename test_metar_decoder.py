import pytest

from app import MetarLookupError, app, normalize_code
from metar_decoder import decode_metar


def test_example_from_screenshot():
    r = decode_metar("KHIO 052253Z 00000KT 10SM CLR 27/11 A3005 RMK AO2 SLP172 T02670106")
    assert r.station == "KHIO"
    assert r.temperature_c == 26.7  # precise value from the T group in remarks
    assert r.temperature_f == 80
    assert r.summary == "Clear skies, 80°F (27°C). Calm winds. Visibility 10 miles or more."
    assert dict(r.details)["Pressure"] == "30.05 inHg (1018 hPa)"


def test_live_format_with_prefix_and_layers():
    r = decode_metar("METAR KHIO 011853Z 00000KT 10SM SCT005 BKN035 09/07 A2990 RMK AO2 SLP126 T00890072 $")
    assert r.report_type == "METAR"
    assert r.summary.startswith("Mostly cloudy, 48°F (9°C).")
    assert "Scattered clouds at 500 ft; mostly cloudy at 3,500 ft" == dict(r.details)["Clouds"]


def test_wind_gusts_weather_and_negative_temps():
    r = decode_metar("KDEN 011753Z 18015G25KT 1 1/2SM -SN BR OVC008 M02/M05 A2992")
    assert r.temperature_c == -2
    assert r.visibility["text"] == "1 1/2 miles"
    assert r.weather == ["light snow", "mist"]
    assert "Wind from the south at 17 mph, gusting to 29 mph" in r.summary
    assert r.summary.startswith("Overcast with light snow, mist, 28°F")


def test_variable_wind_and_thunderstorm():
    r = decode_metar("KMIA 011753Z VRB04KT 3SM +TSRA FEW020CB BKN040 30/24 A2995")
    assert "Light and variable wind at 5 mph" in r.summary
    assert r.weather == ["heavy thunderstorm with rain"]
    assert "thunderstorm clouds" in r.summary


def test_international_metar():
    r = decode_metar("EGLL 011750Z 24010KT 9999 FEW030 12/08 Q1015 NOSIG")
    assert r.visibility["text"] == "10 km or more"
    assert r.altimeter["hpa"] == 1015
    assert "Wind from the west-southwest at 12 mph" in r.summary


def test_automated_station_flag():
    assert decode_metar("KHIO 052253Z 00000KT 10SM CLR 27/11 A3005 RMK AO2").automated
    assert decode_metar("KHIO 052253Z AUTO 00000KT 10SM CLR 27/11 A3005").automated
    r = decode_metar("EGLL 011750Z 24010KT 9999 FEW030 12/08 Q1015 NOSIG")
    assert not r.automated
    assert dict(r.details)["Station type"] == "Staffed / not specified"


def test_normalize_code():
    assert normalize_code(" sfo ") == "KSFO"
    assert normalize_code("egll") == "EGLL"
    with pytest.raises(MetarLookupError):
        normalize_code("not-a-code")


def test_index_page_renders_report(monkeypatch):
    monkeypatch.setattr("app.fetch_metar", lambda code: "KHIO 052253Z 00000KT 10SM CLR 27/11 A3005")
    resp = app.test_client().get("/?code=khio")
    assert resp.status_code == 200
    assert "Clear skies, 81°F (27°C)" in resp.get_data(as_text=True)


def test_api_error_for_bad_code():
    resp = app.test_client().get("/api/metar/!!")
    assert resp.status_code == 400
    assert "error" in resp.get_json()
