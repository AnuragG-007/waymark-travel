"""On-demand flight and room offers from Duffel. Searches never book inventory."""

import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from app.journeys import city_data
from app.world import distance

API = "https://api.duffel.com"


def quote_enabled():
    return bool(os.getenv("DUFFEL_ACCESS_TOKEN"))


def request(client, method, path, **kwargs):
    response = client.request(method, API + path, **kwargs)
    response.raise_for_status()
    return response.json()["data"]


def airport(client, city, point, country):
    places = request(
        client, "GET", "/places/suggestions", params={"query": city.split(",")[0]}
    )
    options = []
    for p in places:
        code = p.get("iata_code")
        lat, lon = p.get("latitude"), p.get("longitude")
        if (
            p.get("iata_country_code") != country
            or not (code and re.fullmatch("[A-Z]{3}", code))
            or lat is None
            or lon is None
        ):
            continue
        km = distance(*point, lat, lon)
        if km <= 100:
            options.append((p.get("type") != "city", km, code))
    return min(options)[-1] if options else None


def row(name, amount, currency, details="", expires=None):
    try:
        price = Decimal(str(amount))
    except InvalidOperation:
        return None
    if (
        not price.is_finite()
        or price <= 0
        or not re.fullmatch("[A-Z]{3}", currency or "")
    ):
        return None
    return {
        "name": name,
        "amount": str(price),
        "currency": currency,
        "details": details,
        "expires": expires,
    }


def flight_offers(client, brief, coords, last):
    if not brief.origin or brief.start == last:
        return []
    with ThreadPoolExecutor(max_workers=2) as pool:

        def code(place):
            point, country, _ = city_data(place, coords)
            return airport(client, place.city, point, country)

        origin, destination = pool.map(code, [brief.origin, brief])
    if not origin or not destination or origin == destination:
        return []
    data = request(
        client,
        "POST",
        "/air/offer_requests",
        params={"supplier_timeout": 6500, "return_offers": "true"},
        json={
            "data": {
                "slices": [
                    {
                        "origin": origin,
                        "destination": destination,
                        "departure_date": str(brief.start),
                    },
                    {
                        "origin": destination,
                        "destination": origin,
                        "departure_date": str(last),
                    },
                ],
                "passengers": [{"type": "adult"}],
                "cabin_class": "economy",
                "max_connections": 1,
            }
        },
    )
    rows = []
    for item in data.get("offers", []):
        name = item.get("owner", {}).get("name") or "Flight offer"
        slices = item.get("slices", [])
        legs = []
        for s in slices:
            segments = s.get("segments", [])
            if segments:
                first, end = segments[0], segments[-1]
                legs.append(
                    f"{first['origin']['iata_code']} {first['departing_at'].replace('T', ' ')[:16]} → {end['destination']['iata_code']} {end['arriving_at'].replace('T', ' ')[:16]}"
                )
        offer = row(
            name,
            item.get("total_amount"),
            item.get("total_currency"),
            " / ".join(legs),
            item.get("expires_at"),
        )
        if offer and len(legs) == 2:
            rows.append(offer)
    return rows, data.get("live_mode") is True


def stay_offers(client, brief, route, coords, last):
    journey = route.get("journey") or {}
    check_in = date.fromisoformat(journey["arrive"][:10]) if journey else brief.start
    check_out = date.fromisoformat(journey["return_depart"][:10]) if journey else last
    if (
        check_out <= check_in
        or check_in < datetime.now(UTC).date()
        or check_in > datetime.now(UTC).date() + timedelta(days=330)
    ):
        return []
    point = (route.get("base") or {}).get("coords") or city_data(brief, coords)[0]
    data = request(
        client,
        "POST",
        "/stays/search",
        json={
            "data": {
                "location": {
                    "radius": 3,
                    "geographic_coordinates": {
                        "latitude": point[0],
                        "longitude": point[1],
                    },
                },
                "check_in_date": str(check_in),
                "check_out_date": str(check_out),
                "guests": [{"type": "adult"}],
                "rooms": 1,
            }
        },
    )
    rows = []
    for item in data.get("results", []):
        offer = row(
            item.get("accommodation", {}).get("name") or "Room offer",
            item.get("cheapest_rate_total_amount"),
            item.get("cheapest_rate_currency"),
            f"{check_in} to {check_out} · 1 room",
        )
        if offer:
            rows.append(offer)
    return rows


def lookup(kind, brief, route, coords):
    secret = os.getenv("DUFFEL_ACCESS_TOKEN", "")
    last = brief.start + timedelta(days=brief.days - 1)
    live = secret.startswith("duffel_live_")
    if brief.start < datetime.now(UTC).date():
        return {"status": "no_results", "offers": [], "live": False}
    try:
        with httpx.Client(
            timeout=11,
            headers={
                "Authorization": f"Bearer {secret}",
                "Duffel-Version": "v2",
                "Accept": "application/json",
            },
        ) as client:
            if kind == "flights":
                result = flight_offers(client, brief, coords, last)
                offers, live = result if result else ([], False)
            else:
                offers = stay_offers(client, brief, route, coords, last)
        ordered = sorted(
            offers, key=lambda offer: (offer["currency"], Decimal(offer["amount"]))
        )
        return {
            "status": "ok" if ordered else "no_results",
            "offers": ordered[:5],
            "live": live,
            "checked": datetime.now(UTC).isoformat(),
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"status": "unavailable", "offers": [], "live": False}
