"""Decode raw METAR weather reports into plain English.

A METAR looks like:
    KHIO 052253Z 00000KT 10SM CLR 27/11 A3005 RMK AO2 SLP172 T02670106

decode_metar() turns that into a structured dict plus a friendly summary such as
"Clear skies, 81°F (27°C). Calm winds. Visibility 10 miles."
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

COMPASS_POINTS = [
    "north", "north-northeast", "northeast", "east-northeast",
    "east", "east-southeast", "southeast", "south-southeast",
    "south", "south-southwest", "southwest", "west-southwest",
    "west", "west-northwest", "northwest", "north-northwest",
]

SKY_COVER = {
    "SKC": "clear skies",
    "CLR": "clear skies",
    "NSC": "no significant clouds",
    "NCD": "no clouds detected",
    "FEW": "a few clouds",
    "SCT": "scattered clouds",
    "BKN": "mostly cloudy",
    "OVC": "overcast",
    "VV": "sky obscured",
}

# Higher number = more cloud cover; used to pick the headline condition.
SKY_RANK = {"SKC": 0, "CLR": 0, "NSC": 0, "NCD": 0, "FEW": 1, "SCT": 2, "BKN": 3, "OVC": 4, "VV": 5}

SKY_HEADLINE = {
    0: "Clear skies",
    1: "Mostly sunny",
    2: "Partly cloudy",
    3: "Mostly cloudy",
    4: "Overcast",
    5: "Sky obscured",
}

WX_DESCRIPTORS = {
    "MI": "shallow", "PR": "partial", "BC": "patchy", "DR": "low drifting",
    "BL": "blowing", "SH": "showers of", "TS": "thunderstorm", "FZ": "freezing",
}

WX_PHENOMENA = {
    "DZ": "drizzle", "RA": "rain", "SN": "snow", "SG": "snow grains",
    "IC": "ice crystals", "PL": "ice pellets", "GR": "hail", "GS": "small hail",
    "UP": "unknown precipitation", "BR": "mist", "FG": "fog", "FU": "smoke",
    "VA": "volcanic ash", "DU": "dust", "SA": "sand", "HZ": "haze",
    "PY": "spray", "PO": "dust whirls", "SQ": "squalls", "FC": "funnel cloud",
    "SS": "sandstorm", "DS": "duststorm",
}

WIND_RE = re.compile(r"^(?P<dir>\d{3}|VRB)(?P<speed>\d{2,3})(?:G(?P<gust>\d{2,3}))?(?P<unit>KT|MPS|KMH)$")
WIND_VAR_RE = re.compile(r"^(?P<from>\d{3})V(?P<to>\d{3})$")
TIME_RE = re.compile(r"^(?P<day>\d{2})(?P<hour>\d{2})(?P<minute>\d{2})Z$")
VIS_SM_RE = re.compile(r"^(?P<mod>[MP])?(?P<value>\d+|\d+/\d+)SM$")
VIS_M_RE = re.compile(r"^\d{4}$")
SKY_RE = re.compile(r"^(?P<cover>FEW|SCT|BKN|OVC|VV)(?P<height>\d{3}|///)(?P<type>CB|TCU)?$")
TEMP_RE = re.compile(r"^(?P<temp>M?\d{2})/(?P<dew>M?\d{2})?$")
ALT_RE = re.compile(r"^(?P<unit>[AQ])(?P<value>\d{4})$")
WX_RE = re.compile(
    r"^(?P<intensity>[-+]|VC)?"
    r"(?P<descriptor>MI|PR|BC|DR|BL|SH|TS|FZ)?"
    r"(?P<phenomena>(?:DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS)*)$"
)
RMK_TEMP_RE = re.compile(r"\bT(?P<ts>[01])(?P<t>\d{3})(?P<ds>[01])(?P<d>\d{3})\b")


class MetarParseError(ValueError):
    """Raised when a METAR string cannot be decoded."""


@dataclass
class DecodedMetar:
    raw: str
    station: str = ""
    report_type: str = "METAR"
    observed_day: int | None = None
    observed_time_utc: str | None = None
    automated: bool = False
    wind: dict | None = None
    visibility: dict | None = None
    weather: list[str] = field(default_factory=list)
    clouds: list[dict] = field(default_factory=list)
    temperature_c: float | None = None
    dewpoint_c: float | None = None
    altimeter: dict | None = None
    remarks: str = ""
    summary: str = ""
    details: list[tuple[str, str]] = field(default_factory=list)

    @property
    def temperature_f(self) -> int | None:
        return None if self.temperature_c is None else round(c_to_f(self.temperature_c))

    @property
    def humidity(self) -> int | None:
        if self.temperature_c is None or self.dewpoint_c is None:
            return None
        return round(relative_humidity(self.temperature_c, self.dewpoint_c))

    def to_dict(self) -> dict:
        return {
            "raw": self.raw,
            "station": self.station,
            "report_type": self.report_type,
            "observed_time_utc": self.observed_time_utc,
            "automated": self.automated,
            "wind": self.wind,
            "visibility": self.visibility,
            "weather": self.weather,
            "clouds": self.clouds,
            "temperature_c": self.temperature_c,
            "temperature_f": self.temperature_f,
            "dewpoint_c": self.dewpoint_c,
            "humidity_percent": self.humidity,
            "altimeter": self.altimeter,
            "remarks": self.remarks,
            "summary": self.summary,
            "details": [{"label": k, "value": v} for k, v in self.details],
        }


# ---------------------------------------------------------------- helpers

def c_to_f(celsius: float) -> float:
    return celsius * 9 / 5 + 32


def knots_to_mph(knots: float) -> int:
    return round(knots * 1.15078)


def relative_humidity(temp_c: float, dew_c: float) -> float:
    """Magnus approximation of relative humidity."""
    a, b = 17.625, 243.04
    rh = 100 * math.exp((a * dew_c) / (b + dew_c)) / math.exp((a * temp_c) / (b + temp_c))
    return max(0.0, min(100.0, rh))


def degrees_to_compass(degrees: int) -> str:
    return COMPASS_POINTS[round(degrees / 22.5) % 16]


def _parse_metar_temp(value: str) -> int:
    return -int(value[1:]) if value.startswith("M") else int(value)


def _describe_weather(token: str) -> str | None:
    match = WX_RE.match(token)
    if not match or not (match["descriptor"] or match["phenomena"]):
        return None
    phenomena_codes = [match["phenomena"][i:i + 2] for i in range(0, len(match["phenomena"]), 2)]
    phenomena = " and ".join(WX_PHENOMENA[c] for c in phenomena_codes)
    descriptor = match["descriptor"]
    intensity = match["intensity"]

    if descriptor == "TS":
        text = "thunderstorm" + (f" with {phenomena}" if phenomena else "")
    elif descriptor == "SH":
        text = f"{phenomena} showers" if phenomena else "showers"
    elif descriptor:
        text = f"{WX_DESCRIPTORS[descriptor]} {phenomena}".strip()
    else:
        text = phenomena

    if intensity == "-":
        text = f"light {text}"
    elif intensity == "+":
        text = f"heavy {text}"
    elif intensity == "VC":
        text = f"{text} in the vicinity"
    return text


def _format_visibility_miles(miles: float) -> str:
    if miles == int(miles):
        n = int(miles)
        return f"{n} mile" if n == 1 else f"{n} miles"
    frac = Fraction(miles).limit_denominator(16)
    whole, rem = divmod(frac.numerator, frac.denominator)
    rem_txt = f"{rem}/{frac.denominator}"
    return f"{whole} {rem_txt} miles" if whole else f"{rem_txt} mile"


# ---------------------------------------------------------------- parsing

def decode_metar(raw: str) -> DecodedMetar:
    raw = " ".join(raw.split())
    if not raw:
        raise MetarParseError("Empty METAR report.")

    body, _, remarks = raw.partition(" RMK ")
    if raw.endswith(" RMK"):
        body, remarks = raw[:-4], ""
    tokens = body.split()
    report = DecodedMetar(raw=raw, remarks=remarks)

    if tokens and tokens[0] in ("METAR", "SPECI"):
        report.report_type = tokens.pop(0)
    if not tokens:
        raise MetarParseError("METAR is missing a station identifier.")
    report.station = tokens.pop(0)

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""

        if m := TIME_RE.match(tok):
            report.observed_day = int(m["day"])
            report.observed_time_utc = f"{m['hour']}:{m['minute']} UTC"
        elif tok == "AUTO":
            report.automated = True
        elif tok in ("COR", "NOSIG", "$") or tok.startswith(("BECMG", "TEMPO")):
            if tok.startswith(("BECMG", "TEMPO")):
                break  # trend forecast follows; not part of current conditions
        elif m := WIND_RE.match(tok):
            speed = int(m["speed"])
            unit = m["unit"]
            to_knots = {"KT": 1, "MPS": 1.94384, "KMH": 0.539957}[unit]
            report.wind = {
                "direction": None if m["dir"] == "VRB" else int(m["dir"]),
                "variable": m["dir"] == "VRB",
                "speed_kt": round(speed * to_knots),
                "gust_kt": round(int(m["gust"]) * to_knots) if m["gust"] else None,
            }
        elif (m := WIND_VAR_RE.match(tok)) and report.wind:
            report.wind["varying_between"] = [int(m["from"]), int(m["to"])]
        elif tok == "CAVOK":
            report.visibility = {"miles": 6.2, "text": "10 km or more", "plus": True}
            report.clouds.append({"cover": "NSC", "height_ft": None, "type": None})
        elif tok.isdigit() and len(tok) <= 2 and (m := VIS_SM_RE.match(nxt)) and "/" in m["value"]:
            # Mixed fraction such as "1 1/2SM"
            miles = int(tok) + float(Fraction(m["value"]))
            report.visibility = {"miles": miles, "text": _format_visibility_miles(miles), "plus": False}
            i += 1
        elif m := VIS_SM_RE.match(tok):
            miles = float(Fraction(m["value"]))
            text = _format_visibility_miles(miles)
            if m["mod"] == "M":
                text = f"less than {text}"
            elif m["mod"] == "P" or miles >= 10:
                text = f"{text} or more"
            report.visibility = {"miles": miles, "text": text, "plus": m["mod"] == "P" or miles >= 10}
        elif VIS_M_RE.match(tok) and report.visibility is None and not report.clouds:
            meters = int(tok)
            if meters == 9999:
                text, plus = "10 km or more", True
            else:
                text, plus = f"{meters / 1000:g} km", False
            report.visibility = {"miles": meters / 1609.34, "text": text, "plus": plus}
        elif tok.startswith("R") and "/" in tok and tok[1:3].isdigit():
            pass  # runway visual range; too technical for a friendly summary
        elif tok in ("SKC", "CLR", "NSC", "NCD"):
            report.clouds.append({"cover": tok, "height_ft": None, "type": None})
        elif m := SKY_RE.match(tok):
            height = None if m["height"] == "///" else int(m["height"]) * 100
            report.clouds.append({"cover": m["cover"], "height_ft": height, "type": m["type"]})
        elif m := TEMP_RE.match(tok):
            report.temperature_c = _parse_metar_temp(m["temp"])
            if m["dew"]:
                report.dewpoint_c = _parse_metar_temp(m["dew"])
        elif m := ALT_RE.match(tok):
            value = int(m["value"])
            if m["unit"] == "A":
                report.altimeter = {"inhg": value / 100, "hpa": round(value / 100 * 33.8639)}
            else:
                report.altimeter = {"inhg": round(value / 33.8639, 2), "hpa": value}
        elif desc := _describe_weather(tok):
            report.weather.append(desc)
        i += 1

    # The remarks "T" group gives temperature to a tenth of a degree.
    if m := RMK_TEMP_RE.search(remarks):
        sign_t = -1 if m["ts"] == "1" else 1
        sign_d = -1 if m["ds"] == "1" else 1
        report.temperature_c = sign_t * int(m["t"]) / 10
        report.dewpoint_c = sign_d * int(m["d"]) / 10

    # AO1/AO2 in the remarks also mark an automated station.
    if {"AO1", "AO2"} & set(remarks.split()):
        report.automated = True

    report.summary = _build_summary(report)
    report.details = _build_details(report)
    return report


# ---------------------------------------------------------------- output

def _describe_wind(wind: dict | None) -> str:
    if not wind:
        return "Wind not reported"
    if wind["speed_kt"] == 0:
        return "Calm winds"
    mph = knots_to_mph(wind["speed_kt"])
    if wind["variable"]:
        text = f"Light and variable wind at {mph} mph"
    else:
        text = f"Wind from the {degrees_to_compass(wind['direction'])} at {mph} mph"
    if wind.get("gust_kt"):
        text += f", gusting to {knots_to_mph(wind['gust_kt'])} mph"
    return text


def _describe_sky(clouds: list[dict]) -> str:
    if not clouds:
        return "Sky condition not reported"
    worst = max(clouds, key=lambda c: SKY_RANK[c["cover"]])
    headline = SKY_HEADLINE[SKY_RANK[worst["cover"]]]
    if any(c["type"] == "CB" for c in clouds):
        headline += " with thunderstorm clouds nearby"
    return headline


def _temperature_text(report: DecodedMetar) -> str | None:
    if report.temperature_c is None:
        return None
    return f"{report.temperature_f}°F ({round(report.temperature_c)}°C)"


def _build_summary(report: DecodedMetar) -> str:
    sky = _describe_sky(report.clouds)
    if report.weather:
        sky = f"{sky} with {', '.join(report.weather)}"
    first = sky
    if temp := _temperature_text(report):
        first += f", {temp}"
    parts = [first + "."]
    parts.append(_describe_wind(report.wind) + ".")
    if report.visibility:
        parts.append(f"Visibility {report.visibility['text']}.")
    return " ".join(parts)


def _build_details(report: DecodedMetar) -> list[tuple[str, str]]:
    details: list[tuple[str, str]] = []
    if report.observed_time_utc:
        day = f"day {report.observed_day} of the month, " if report.observed_day else ""
        details.append(("Observed", f"{day}{report.observed_time_utc}"))
    if temp := _temperature_text(report):
        details.append(("Temperature", temp))
    if report.dewpoint_c is not None:
        details.append(("Dew point", f"{round(c_to_f(report.dewpoint_c))}°F ({round(report.dewpoint_c)}°C)"))
    if report.humidity is not None:
        details.append(("Humidity", f"{report.humidity}%"))

    wind = _describe_wind(report.wind)
    if report.wind and report.wind.get("varying_between"):
        a, b = report.wind["varying_between"]
        wind += f" (shifting between {degrees_to_compass(a)} and {degrees_to_compass(b)})"
    details.append(("Wind", wind))

    if report.visibility:
        details.append(("Visibility", report.visibility["text"].capitalize()))
    if report.weather:
        details.append(("Weather", ", ".join(report.weather).capitalize()))

    if report.clouds:
        layers = []
        for c in report.clouds:
            text = SKY_COVER[c["cover"]]
            if c["height_ft"] is not None:
                text += f" at {c['height_ft']:,} ft"
            if c["type"] == "CB":
                text += " (thunderstorm clouds)"
            elif c["type"] == "TCU":
                text += " (towering cumulus)"
            layers.append(text)
        details.append(("Clouds", "; ".join(layers).capitalize()))

    if report.altimeter:
        details.append(("Pressure", f"{report.altimeter['inhg']:.2f} inHg ({report.altimeter['hpa']} hPa)"))
    details.append(("Station type", "Automated" if report.automated else "Staffed / not specified"))
    return details
