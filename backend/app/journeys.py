"""City-to-city scenarios. No schedule or ticket availability is inferred."""

import os
from datetime import UTC, datetime, time, timedelta
from math import ceil
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, Field

from app.world import distance, label, resolve


class Origin(BaseModel, extra="forbid"):
    city: str = Field(min_length=1, max_length=180)
    location_id: int | None = Field(default=None, gt=0, le=2147483647)
    country: str | None = Field(default=None, max_length=2)


def city_data(place, coords):
    if place.location_id:
        row = resolve(place.location_id)
        if label(row) != place.city:
            raise ValueError("Select a city from the current search")
        return (
            (row["latitude"], row["longitude"]),
            row["country_code"],
            ZoneInfo(row["timezone"]),
        )
    return coords[place.city], "IN", ZoneInfo("Asia/Kolkata")


def transit_quote(start, end, when, *, arrive_by=False):
    """Optional provider itinerary for a single specified direction and time."""
    key = os.getenv("GOOGLE_ROUTES_API_KEY")
    if not key or when <= datetime.now(UTC):
        return None

    def point(pair):
        return {"location": {"latLng": {"latitude": pair[0], "longitude": pair[1]}}}

    try:
        response = httpx.post(
            "https://routes.googleapis.com/directions/v2:computeRoutes",
            headers={
                "X-Goog-Api-Key": key,
                "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.travelAdvisory.transitFare,routes.legs.steps.transitDetails.transitLine",
            },
            json={
                "origin": point(start),
                "destination": point(end),
                "travelMode": "TRANSIT",
                ("arrivalTime" if arrive_by else "departureTime"): when.astimezone(
                    UTC
                ).isoformat(),
            },
            timeout=3,
        )
        response.raise_for_status()
        route = response.json()["routes"][0]
        fare = route.get("travelAdvisory", {}).get("transitFare", {})
        cost = None
        if fare.get("currencyCode") == "INR":
            cost = ceil(int(fare.get("units", 0)) + int(fare.get("nanos", 0)) / 1e9)
        lines = []
        for leg in route["legs"]:
            for step in leg.get("steps", []):
                line = step.get("transitDetails", {}).get("transitLine", {})
                if line:
                    lines.append(
                        line.get("nameShort")
                        or line.get("name")
                        or line.get("vehicle", {}).get("type", "Transit")
                    )
        if not lines:
            return None
        return {
            "lines": lines,
            "price": cost,
            "minutes": ceil(float(route["duration"].removesuffix("s")) / 60),
            "km": round(route["distanceMeters"] / 1000, 1),
            "checked": datetime.now(UTC).isoformat(),
        }
    except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
        return None


def journeys(brief, coords):
    if not brief.origin:
        return []
    start, home_country, home_zone = city_data(brief.origin, coords)
    end, country, zone = city_data(brief, coords)
    km = distance(*start, *end)
    if home_country == country and km < 2:
        return []
    road = ceil(km * 1.25)
    domestic = home_country == country
    india = domestic and country == "IN"
    leave = datetime.combine(brief.start, time(brief.depart_hour), home_zone)
    back = datetime.combine(
        brief.start + timedelta(days=brief.days - 1), time(brief.return_hour), home_zone
    )
    if back <= leave:
        return None
    models = []
    if domestic and km < 80:
        models.append(
            (
                "Bus / metro",
                max(brief.transit if brief.transit is not None else 50, ceil(road * 2)),
                30 + ceil(road * 60 / 24),
            )
        )
    if domestic and km <= 300:
        models.append(
            (
                "Cab",
                40 + 20 * (road - 1),
                15 + ceil(road * 60 / (28 if km < 40 else 48)),
            )
        )
    if domestic and 35 <= km <= 750:
        models.append(("Coach", max(120, ceil(road * 2)), 60 + ceil(road * 60 / 45)))
    if domestic and 50 <= km <= 1800:
        models.append(
            ("Train", max(180, ceil(road * 1.387)) + 100, 90 + ceil(road * 60 / 58))
        )
    if km >= 250 or not domestic:
        models.append(
            (
                "Flight",
                max(3000 if domestic else 7000, ceil(km * 5.15)) + 1000,
                (240 if domestic else 330) + ceil(km * 60 / 740),
            )
        )
    quote = transit_quote(start, end, leave) if km <= 750 and domestic else None
    inbound = transit_quote(end, start, back, arrive_by=True) if quote else None
    if quote:
        models.append(
            (
                "Scheduled transit",
                quote["price"]
                if quote["price"] is not None
                else max(
                    brief.transit if brief.transit is not None else 50, ceil(road * 2)
                ),
                quote["minutes"],
            )
        )
    options = []
    for mode, fare, minutes in models:
        if not india and not (
            mode == "Scheduled transit" and quote["price"] is not None
        ):
            fare = ceil(fare * 1.5)
        arrival = (leave.astimezone(UTC) + timedelta(minutes=minutes)).astimezone(zone)
        reverse = inbound if mode == "Scheduled transit" else None
        return_minutes = reverse["minutes"] if reverse else minutes
        return_fare = (
            reverse["price"] if reverse and reverse["price"] is not None else fare
        )
        depart = (back.astimezone(UTC) - timedelta(minutes=return_minutes)).astimezone(
            zone
        )
        windows = []
        for i in range(brief.days):
            day = brief.start + timedelta(days=i)
            base = datetime.combine(day, time(), zone)
            earliest = max(
                (brief.arrival if i == 0 else 9) * 60,
                ceil((arrival - base).total_seconds() / 60) + 45,
            )
            latest = min(1080, int((depart - base).total_seconds() / 60) - 45)
            windows.append([earliest, latest])
        if not any(end_time - begin >= 15 for begin, end_time in windows):
            continue
        meals = brief.meals * brief.days
        nights = max(0, (depart.date() - arrival.date()).days)
        stay = brief.nightly * nights
        options.append(
            {
                "mode": mode,
                "minutes": minutes,
                "fare": fare,
                "km": round(km, 1),
                "from": brief.origin.city,
                "to": brief.city,
                "leave": leave.isoformat(),
                "arrive": arrival.isoformat(),
                "return_depart": depart.isoformat(),
                "return_arrive": back.isoformat(),
                "windows": windows,
                "meals": meals,
                "stay": stay,
                "nights": nights,
                "reserve": fare + return_fare + meals + stay,
                "return_fare": return_fare,
                "return_minutes": return_minutes,
                "return_quote": reverse,
                "quote": quote if mode == "Scheduled transit" else None,
                "india": india,
            }
        )
    return sorted(options, key=lambda o: o["reserve"]) if options else None
