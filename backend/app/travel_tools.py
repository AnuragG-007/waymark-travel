"""Read-only MCP tools for the worldwide city-break planner."""

from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from math import ceil
from time import monotonic
from typing import Annotated, Any, Literal

import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, model_validator

from app import guides, jaipur, kolkata, mumbai
from app.alternatives import (
    generate,
    local_choices,
    stay_base,
    transfer,
    visiting_hours,
)
from app.journeys import Origin, city_data, journeys
from app.world import label, nearby, resolve

City = Annotated[str, Field(min_length=1, max_length=180)]
COORDS = {
    "Mumbai": (19.076, 72.8777),
    "Jaipur": (26.91, 75.79),
    "Udaipur": (24.59, 73.68),
    "Kochi": (9.97, 76.24),
    "Srinagar": (34.08, 74.8),
    "Kolkata": (22.57, 88.36),
}
Interest = Literal[
    "Heritage",
    "Museums",
    "Outdoors",
    "Architecture",
    "Gardens",
    "Spiritual",
    "Waterfront",
    "Wildlife",
]
TAGS = {
    "Architecture": "hawa jantar amber palace pari victoria howrah mattancherry albert",
    "Waterfront": "dal nets beach pichola fateh howrah",
    "Gardens": "nishat shalimar saheli ram jawahar maidan",
    "Spiritual": "francis santa jagdish",
}
# Coordinates matched to named entries in the bundled GeoNames extract.
POINTS = {
    "hawa": [26.92389, 75.82667],
    "amber": [26.9859, 75.8507],
    "albert": [26.91216, 75.81927],
    "jawahar": [26.83901, 75.80069],
    "palace": [24.576, 73.683],
    "mattancherry": [9.95833, 76.25931],
}


class PersonalStop(BaseModel, extra="forbid"):
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    minutes: int = Field(ge=15, le=480)
    allowance: int = Field(ge=0, le=100000)


mcp = FastMCP("Waymark travel tools")
# Amounts are planning allowances in INR per person, never quoted ticket prices.
PLACES = {
    "Mumbai": [],
    "Srinagar": [
        ("dal", "Dal Lake shoreline", "Outdoors", 75, 150),
        ("nishat", "Nishat Bagh", "Outdoors", 75, 250),
        ("shalimar", "Shalimar Bagh", "Heritage", 75, 250),
        ("pari", "Pari Mahal", "Heritage", 60, 250),
        ("sps", "Sri Pratap Singh Museum", "Museums", 90, 400),
    ],
    "Kochi": [
        ("nets", "Chinese fishing nets", "Outdoors", 60, 150),
        ("francis", "St. Francis Church", "Heritage", 45, 150),
        ("mattancherry", "Mattancherry Palace", "Museums", 90, 400),
        ("santa", "Santa Cruz Basilica", "Heritage", 45, 150),
        ("beach", "Fort Kochi Beach", "Outdoors", 60, 150),
    ],
    "Kolkata": [row[:5] for row in kolkata.SIGHTS],
    "Jaipur": [
        *jaipur.EXTRA,
        ("hawa", "Hawa Mahal", "Heritage", 75, 350),
        ("jantar", "Jantar Mantar", "Heritage", 90, 350),
        ("albert", "Albert Hall Museum", "Museums", 90, 400),
        ("ram", "Ram Niwas Garden", "Outdoors", 60, 150),
        ("amber", "Amber Fort", "Heritage", 150, 700),
        ("jawahar", "Jawahar Circle", "Outdoors", 60, 200),
    ],
    "Udaipur": [
        ("palace", "City Palace", "Heritage", 150, 800),
        ("pichola", "Lake Pichola shoreline", "Outdoors", 75, 150),
        ("bagore", "Bagore ki Haveli", "Museums", 90, 400),
        ("saheli", "Saheliyon ki Bari", "Outdoors", 75, 250),
        ("jagdish", "Jagdish Temple", "Heritage", 60, 100),
        ("fateh", "Fateh Sagar Lake", "Outdoors", 90, 150),
    ],
}


class Brief(BaseModel, extra="forbid"):
    city: City
    refresh_revision: int | None = Field(default=None, ge=1, le=100)
    origin: Origin | None = None
    preferred_mode: Literal[
        "Auto", "Bus / metro", "Cab", "Coach", "Train", "Flight", "Scheduled transit"
    ] = "Auto"
    skip: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=40
    )
    depart_hour: int = Field(default=6, ge=0, le=23)
    return_hour: int = Field(default=22, ge=0, le=23)
    meals: int = Field(default=500, ge=0, le=100000)
    nightly: int = Field(default=1500, ge=0, le=100000)
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    location_id: int | None = Field(default=None, gt=0, le=2147483647)

    @model_validator(mode="after")
    def check_city(self):
        if (
            self.origin
            and not self.origin.location_id
            and self.origin.city not in PLACES
        ):
            raise ValueError("Unknown origin")
        if not self.location_id and self.city not in PLACES:
            raise ValueError("Select a city from search")
        if len({p.name.strip().casefold() for p in self.personal}) != len(
            self.personal
        ):
            raise ValueError("Duplicate personal stop")
        return self

    start: date = Field(ge=date(2000, 1, 1), le=date(2099, 12, 25))
    days: int = Field(ge=1, le=7)
    arrival: int = Field(ge=8, le=20)
    budget: int = Field(ge=0, le=1000000)
    interest: Interest = "Heritage"
    interests: list[Interest] = Field(default_factory=list, max_length=8)
    personal: list[PersonalStop] = Field(default_factory=list, max_length=5)
    transit: int | None = Field(default=None, ge=0, le=10000)
    taxi: int | None = Field(default=None, ge=0, le=10000)


@lru_cache(maxsize=192)
def guide_catalog(city, location_id, _cache_bucket):
    if location_id:
        row = resolve(location_id)
        if city != label(row):
            return {"places": [], "error": "city_mismatch"}
        if location_id == 1275339 and row.get("country_code") == "IN":
            return research_places("Mumbai")
        if (
            row.get("country_code") == "IN"
            and row["name"] in PLACES
            and row.get("admin1")
            in {"Rajasthan", "West Bengal", "Kerala", "Jammu and Kashmir"}
        ):
            return research_places(row["name"])
        return {
            "places": guides.supplement(
                row["name"],
                row["latitude"],
                row["longitude"],
                nearby(location_id),
                guide_first=True,
            ),
            "source": f"https://www.geonames.org/{location_id}/",
        }
    catalog = curated(city)
    catalog["places"] = guides.supplement(city, *COORDS[city], catalog["places"])
    return catalog


@mcp.tool()
def research_places(city: City, location_id: int | None = None) -> dict[str, Any]:
    """List sourced attractions and estimated planning allowances."""
    return guide_catalog(city, location_id, int(monotonic() / guides.CACHE_SECONDS))


def curated(city):
    if city == "Mumbai":
        return mumbai.catalog()
    if city == "Kolkata":
        return kolkata.catalog()
    keys = ("id", "name", "interest", "minutes", "allowance")
    places = [dict(zip(keys, row)) for row in PLACES[city]]
    for place in places:
        place["tags"] = [tag for tag, ids in TAGS.items() if place["id"] in ids.split()]
        if place["id"] in POINTS:
            place["coords"] = POINTS[place["id"]]
        if city == "Jaipur":
            jaipur.enrich(place)
        if place["id"] == "palace":
            place.update(
                opens=570,
                closes=1050,
                hours_source="https://www.incredibleindia.gov.in/en/rajasthan/udaipur/city-palace",
            )
    if city not in ("Jaipur", "Udaipur"):
        for place in places:
            place["source"] = "https://en.wikipedia.org/wiki/Special:Search?" + str(
                httpx.QueryParams({"search": place["name"] + " " + city})
            )
        return {"places": places, "source": "https://en.wikipedia.org/wiki/" + city}
    return {
        "places": places,
        "source": f"https://www.tourism.rajasthan.gov.in/{city.lower()}.html",
    }


@mcp.tool()
async def lookup_forecast(
    city: City, start: date, days: int, location_id: int | None = None
) -> dict[str, Any]:
    """Fetch daily rain probabilities when the requested dates are within forecast range."""
    if location_id:
        row = resolve(location_id)
        lat, lon = row["latitude"], row["longitude"]
    else:
        lat, lon = COORDS[city]
    today = datetime.now(UTC).date()
    end = start + timedelta(days=days - 1)
    if (
        not 1 <= days <= 7
        or start < today - timedelta(days=1)
        or end > today + timedelta(days=16)
    ):
        return {"status": "Outside forecast window"}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            result = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "timezone": "auto",
                    "daily": "precipitation_probability_max",
                    "start_date": str(start),
                    "end_date": str(end),
                },
            )
            result.raise_for_status()
            daily = result.json()["daily"]
            return {
                "status": "Forecast available",
                "rain": dict(
                    zip(daily["time"], daily["precipitation_probability_max"])
                ),
                "retrieved": datetime.now(UTC).isoformat(),
                "source": "https://open-meteo.com/",
            }
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return {"status": "Forecast unavailable"}


@mcp.tool()
def schedule_visits(
    brief: Brief, order: list[str], enforce_budget: bool = False
) -> dict[str, Any]:
    """Fit visits into daily planning windows with a 45-minute transfer allowance."""
    places = {
        p["id"]: p for p in research_places(brief.city, brief.location_id)["places"]
    }
    remaining = [key for key in dict.fromkeys(order) if key not in brief.skip]
    stops, spent = [], 0
    for day in range(brief.days):
        minute = (brief.arrival if day == 0 else 9) * 60
        target = ceil(len(remaining) / (brief.days - day))
        visits = 0
        for key in remaining[:]:
            place = places.get(key)
            if not place:
                continue
            opening, closing = visiting_hours(place, brief.start + timedelta(days=day))
            start = max(minute, opening)
            if start + place["minutes"] > min(18 * 60, closing):
                continue
            if enforce_budget and spent + place["allowance"] > brief.budget:
                continue
            stops.append(
                dict(place, day=day, start=start, end=start + place["minutes"])
            )
            minute = start + place["minutes"] + 45
            spent += place["allowance"]
            remaining.remove(key)
            visits += 1
            if visits >= target:
                break
    return {"stops": stops, "total": spent}


@mcp.tool()
def validate_itinerary(
    brief: Brief, stops: list[dict], profile: str | None = None
) -> dict[str, Any]:
    """Independently check identities, durations, budget and schedule feasibility."""
    catalog = {p["id"]: p for p in trip_places(brief)}
    last = {}
    seen, problems, last_end = set(), [], {}
    total = 0
    for stop in stops:
        key = stop["id"]
        if key not in catalog or key in seen:
            problems.append("Unknown or repeated stop")
            continue
        seen.add(key)
        place = catalog[key]
        day = stop["day"]
        earliest = (brief.arrival if day == 0 else 9) * 60
        if not 0 <= day < brief.days:
            problems.append("Invalid day")
            continue
        opening, closing = visiting_hours(place, brief.start + timedelta(days=day))
        if stop["start"] < opening or stop["end"] > closing:
            problems.append("Visit conflicts with published venue hours")
        if (
            not 0 <= day < brief.days
            or stop["start"] < last_end.get(day, earliest)
            or stop["end"] > 18 * 60
            or stop["end"] - stop["start"] != place["minutes"]
        ):
            problems.append("Visit conflicts with daily time window")
        gap = 45
        if profile:
            leg = transfer(last[day], place, brief, profile) if day in last else None
            if (
                stop.get("leg") != leg
                or stop["name"] != place["name"]
                or stop["allowance"] != place["allowance"]
            ):
                problems.append("Stop or travel details changed")
            if leg:
                if stop["start"] < last[day]["end"] + leg["minutes"] + leg["break"]:
                    problems.append("Transfer too short")
                total += leg["cost"]
            last[day] = dict(place, end=stop["end"])
            gap = 0
        last_end[day] = stop["end"] + gap
        total += place["allowance"]
    if profile and any(
        p.get("required") and key not in seen for key, p in catalog.items()
    ):
        problems.append("Missing a personal stop")
    if total > brief.budget:
        problems.append("Estimated visit allowances exceed budget")
    return {"valid": not problems, "problems": problems, "total": total}


def trip_places(brief):
    places = {
        p["name"].strip().casefold(): p
        for p in research_places(brief.city, brief.location_id)["places"]
    }
    for i, stop in enumerate(brief.personal):
        key = stop.name.strip().casefold()
        base = places.get(key, {"id": f"personal-{i}", "interest": "Personal"})
        places[key] = {**base, **stop.model_dump(), "required": True}
    return [
        p for p in places.values() if p.get("required") or p["id"] not in brief.skip
    ]


STOP_DESCRIPTIONS = {
    "hawa": "Hawa Mahal is the Pink City's lattice-windowed palace facade. Its street-facing bays sit in the middle of Jaipur's Old City bazaar district.",
    "amber": "Amber Fort stands on a hillside above Amer. The complex includes successive courtyards and Sheesh Mahal, known for its mirror work.",
    "jantar": "Jantar Mantar is Jaipur's historic astronomical observatory. Its large masonry instruments were built to measure time and track positions in the sky.",
    "gateway": "The Gateway of India is a waterfront arch at the tip of Colaba. The plaza looks out over Mumbai Harbour and sits near the Elephanta ferry departure point.",
    "marine": "Marine Drive curves along Back Bay in South Mumbai. Its seafront promenade looks across the water towards Malabar Hill.",
    "howrah": "Howrah Bridge is a steel cantilever crossing over the Hooghly River. The Kolkata riverbank offers a view of the bridge and the working ferry ghats.",
    "victoria": "Victoria Memorial is a marble landmark set in gardens south of the Maidan. Its galleries explore Kolkata's history and the British colonial period.",
    "dal": "Dal Lake is known for its houseboats and mountain backdrop. The public shoreline offers views across the water without taking a boat.",
    "nets": "Fort Kochi's Chinese fishing nets use counterweights to lift large nets from the water. They line the harbour edge near the public waterfront.",
}


@mcp.tool()
def compare_routes(
    brief: Brief, order: list[str], rain: dict[str, int | None]
) -> dict[str, Any]:
    """Compare daily visit orders, travel modes and total spend under hard constraints."""
    connections = journeys(brief, COORDS)
    if connections is None:
        return {"options": [], "error": "travel_time"}
    candidates = connections
    if connections and brief.preferred_mode != "Auto":
        candidates = [j for j in connections if j["mode"] == brief.preferred_mode]
        if not candidates:
            return {"error": "mode_unavailable", "options": []}
    options = generate(brief, trip_places(brief), order, rain, candidates)
    if not options and connections:
        return {
            "options": [],
            "costs": [
                {
                    "mode": j["mode"],
                    "round_trip": j["fare"] + j["return_fare"],
                    "minutes": j["minutes"],
                    "stay": j["stay"],
                    "meals": j["meals"],
                    "reserve": j["reserve"],
                }
                for j in connections
            ],
            "error": "travel_budget"
            if candidates[0]["reserve"] >= brief.budget
            else "travel_fit",
        }
    food = []
    if guides.enabled() and any(
        s.get("lunch") is not None for option in options for s in option["stops"]
    ):
        if brief.location_id:
            row = resolve(brief.location_id)
            centre = (row["latitude"], row["longitude"])
            name = row["name"]
        else:
            centre, _, _ = city_data(brief, COORDS)
            name = brief.city
        food = guides.meals_for_city(name, *centre)
    for option in options:
        review = validate_itinerary(brief, option["stops"], option["profile"])
        journey = option["journey"]
        if journey:
            option["connections"] = [
                {
                    k: j[k]
                    for k in (
                        "mode",
                        "fare",
                        "minutes",
                        "reserve",
                        "quote",
                        "return_quote",
                        "return_minutes",
                        "return_fare",
                    )
                }
                for j in connections
            ]
            if journey not in connections or any(
                not (
                    journey["windows"][p["day"]][0]
                    <= p["start"]
                    < p["end"]
                    <= journey["windows"][p["day"]][1]
                )
                for p in option["stops"]
            ):
                raise ValueError("Journey conflict")
            review["total"] += journey["reserve"]
        if (
            not review["valid"]
            or review["total"] != option["total"]
            or option["total"] > brief.budget
        ):
            raise ValueError("Invalid alternative")
        destination = brief.city.split(",")[0]
        for stop in option["stops"]:
            if not stop.get("description") and not stop.get("required"):
                place_type = {
                    "Heritage": "heritage site",
                    "Museums": "museum or exhibition",
                    "Outdoors": "outdoor site",
                }.get(stop["interest"], "place to visit")
                area = stop.get("area")
                stop["description"] = STOP_DESCRIPTIONS.get(
                    stop["id"],
                    f"{stop['name']} is a {place_type} in {area + ', ' if area else ''}{destination}.",
                )
        if brief.days > 1:
            option["base"] = stay_base(option["stops"])
        used = set()
        for stop in option["stops"]:
            if stop.get("lunch") is not None:
                stop["food"] = guides.nearby_meals(
                    food, stop.get("coords"), excluded=used
                )
                used.update(guides.normal_name(p["name"]) for p in stop["food"])
        for left, right in pairwise(option["stops"]):
            if right["leg"]:
                right["rides"] = local_choices(right["leg"]["km"], brief)
    return {"options": options}


if __name__ == "__main__":
    mcp.run(transport="stdio")
