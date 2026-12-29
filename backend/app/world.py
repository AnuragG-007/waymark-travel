"""Worldwide city resolution and nearby sightseeing candidates."""

import gzip
from bisect import bisect_left, bisect_right
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import httpx

GEOCODER = "https://geocoding-api.open-meteo.com/v1/"


def label(row):
    return ", ".join(
        dict.fromkeys(
            filter(None, (row["name"], row.get("admin1"), row.get("country")))
        )
    )


def search_cities(query):
    response = httpx.get(
        GEOCODER + "search",
        params={"name": query, "count": 15, "language": "en"},
        timeout=5,
    )
    response.raise_for_status()
    return [
        {
            "city": label(row),
            "location_id": row["id"],
            "country": row.get("country_code"),
        }
        for row in response.json().get("results", [])
        if row.get("feature_code", "").startswith("PPL") and row.get("country")
    ][:8]


@lru_cache(maxsize=256)
def resolve(location_id):
    response = httpx.get(GEOCODER + "get", params={"id": location_id}, timeout=3)
    response.raise_for_status()
    row = response.json()
    if (
        not row.get("feature_code", "").startswith("PPL")
        or row.get("id") != location_id
    ):
        raise ValueError("Unknown city")
    return row


@lru_cache(maxsize=1)
def index():
    with gzip.open(
        Path(__file__).with_name("sights.tsv.gz"), "rt", encoding="utf8"
    ) as data:
        rows = []
        for line in data:
            key, name, lat, lon, code, country = line.rstrip().split("\t")
            rows.append((float(lat), float(lon), country, key, name, code))
    return sorted(rows)


def distance(lat, lon, y, x):
    half_chord = (
        sin(radians(lat - y) / 2) ** 2
        + cos(radians(lat)) * cos(radians(y)) * sin(radians(lon - x) / 2) ** 2
    )
    return 12742 * asin(sqrt(min(1, half_chord)))


@lru_cache(maxsize=256)
def nearby(location_id):
    row = resolve(location_id)
    lat, lon = row["latitude"], row["longitude"]
    rows = index()
    # Scan up to 25 km, preferring the inner 10 km when coverage is sufficient.
    start = bisect_left(rows, (lat - 0.23,))
    end = bisect_right(rows, (lat + 0.23,))
    sights = []
    for y, x, country, key, name, code in rows[start:end]:
        if country == row["country_code"]:
            km = distance(lat, lon, y, x)
            if km <= 25:
                sights.append((km, key, name, code, y, x))
    inner = [p for p in sights if p[0] <= 10]
    if len({p[2].casefold() for p in inner}) >= 14:
        sights = inner
    places = []
    seen = set()
    for km, key, name, code, y, x in sorted(sights):
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        interest = "Heritage"
        if code == "MUS":
            interest = "Museums"
        elif code in {"PRK", "GDN", "ZOO", "FLLS", "BCH", "CAVE"}:
            interest = "Outdoors"
        places.append(
            {
                "id": key,
                "name": name,
                "interest": interest,
                "minutes": {
                    "MUS": 105,
                    "ZOO": 150,
                    "GDN": 75,
                    "PRK": 60,
                    "MNMT": 40,
                    "ARCH": 35,
                    "CSTL": 120,
                    "PAL": 120,
                    "BCH": 90,
                    "TMPL": 60,
                    "SHRN": 45,
                }.get(code, 90),
                "tip": {
                    "MUS": "Choose a gallery you want to see first, then check for a guided tour before exploring the rest.",
                    "ZOO": "Check feeding or keeper talk times at the entrance and plan a loop with a shaded rest stop.",
                    "GDN": "Walk the garden paths before stopping for photos. Look for seasonal plantings and shaded seating.",
                    "PRK": "Start at the closest public entrance and leave time to walk back to your next connection.",
                    "CSTL": "Start in the main courtyard and check access to the towers before planning the rest of your circuit.",
                    "BCH": "Check local tide and access conditions before heading to the shoreline.",
                    "MNMT": "Read the inscription and look for a public viewpoint that shows the monument in its surroundings.",
                }.get(code),
                "allowance": 300 if interest == "Outdoors" else 800,
                "km": round(km, 1),
                "coords": [y, x],
                "tags": [
                    tag
                    for tag, codes in {
                        "Gardens": {"GDN", "PRK"},
                        "Architecture": {"CSTL", "PAL", "ARCH", "PYR", "AMTH"},
                        "Spiritual": {"TMPL", "SHRN"},
                        "Waterfront": {"BCH", "FLLS"},
                        "Wildlife": {"ZOO"},
                    }.items()
                    if code in codes
                ],
                "source": f"https://www.geonames.org/{key}/",
            }
        )
    selected = []
    # Keep niche interests discoverable before filling the remaining slots by distance.
    for tag in ("Gardens", "Architecture", "Spiritual", "Waterfront", "Wildlife"):
        match = next((p for p in places if tag in p["tags"]), None)
        if match:
            selected.append(match)
    for interest in ("Heritage", "Museums", "Outdoors"):
        selected.extend(
            [p for p in places if p["interest"] == interest and p not in selected][:2]
        )
    selected.extend(p for p in places if p not in selected)
    return selected[:20]
