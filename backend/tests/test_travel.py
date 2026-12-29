import os
from uuid import uuid4

import pytest
from app.api import app
from app.db.migrate import migrate
from app.travel_tools import Brief, schedule_visits, validate_itinerary
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def offline_guide_fixture(monkeypatch):
    from app.travel_tools import guide_catalog

    monkeypatch.setenv("WAYMARK_GUIDE_LOOKUP", "0")
    guide_catalog.cache_clear()
    yield
    guide_catalog.cache_clear()


def test_published_venue_window_and_transfer_conflicts():
    brief = Brief(
        city="Udaipur",
        start="2030-01-01",
        days=1,
        arrival=8,
        budget=1800,
        interest="Heritage",
    )
    stops = schedule_visits(brief, ["palace", "pichola"])["stops"]
    assert stops[0]["start"] == 9 * 60 + 30
    assert validate_itinerary(brief, stops)["valid"]
    stops[0]["start"] = 8 * 60
    stops[1]["start"] = stops[0]["end"]
    problems = validate_itinerary(brief, stops)["problems"]
    assert "Visit conflicts with published venue hours" in problems
    assert "Visit conflicts with daily time window" in problems


def test_no_feasible_visit():
    brief = Brief(
        city="Jaipur",
        start="2030-01-01",
        days=1,
        arrival=20,
        budget=0,
        interest="Museums",
    )
    plan = schedule_visits(brief, ["albert"], enforce_budget=True)
    assert plan == {"stops": [], "total": 0}


def test_real_trip_revision_and_private_replay(monkeypatch):
    url = os.getenv("WAYMARK_TEST_DATABASE_URL") or os.getenv(
        "CIVICASSIST_TEST_DATABASE_URL"
    )
    if not url:
        pytest.skip("Dedicated PostgreSQL required")
    monkeypatch.setenv("WAYMARK_DATABASE_URL", url)
    monkeypatch.setenv("WAYMARK_PROVIDER", "disabled")
    migrate(url)
    with TestClient(app, headers={"x-waymark": "1"}) as client:
        assert client.get("/ready").status_code == 200
        client.post("/v1/sessions").raise_for_status()
        assert client.cookies.get("waymark_session")
        invalid = client.post("/v1/trips", json={"budget": "private-input"})
        assert invalid.status_code == 422 and "private-input" not in invalid.text
        body = {
            "request_id": str(uuid4()),
            "revision": 0,
            "city": "Jaipur",
            "start": "2030-02-01",
            "days": 2,
            "arrival": 9,
            "budget": 1800,
            "interest": "Heritage",
        }
        response = client.post("/v1/trips", json=body)
        response.raise_for_status()
        first = response.json()
        quote_url = "/v1/trips/" + first["id"] + "/quotes"
        payload = {"revision": 1, "index": 0, "kind": "stays"}
        monkeypatch.delenv("DUFFEL_ACCESS_TOKEN", raising=False)
        assert client.post(quote_url, json=payload).json()["status"] == "disabled"
        cookie = client.cookies.get("waymark_session")
        client.cookies.clear()
        client.post("/v1/sessions").raise_for_status()
        assert client.post(quote_url, json=payload).status_code == 404
        client.cookies.clear()
        client.cookies.set("waymark_session", cookie)
        assert first["review"]["valid"] and first["schedule"]["stops"]
        assert any(
            "requested a budget-aware revision" in step for step in first["trace"]
        )
        assert client.post("/v1/trips", json=body).json() == first
        changed = body | {"revision": 1, "budget": 300, "arrival": 14}
        second = client.post("/v1/trips", json=changed).json()
        assert second["review"]["total"] <= 300 and second["changes"]
        assert second["revision"] == 2 and client.get("/v1/trips").json()[0] == second
        assert client.post("/v1/trips", json=body).status_code == 409
        refresh = changed | {"revision": 2, "refresh_revision": 2}
        refreshed = client.post("/v1/trips", json=refresh).json()
        assert refreshed["revision"] == 3
        assert client.post("/v1/trips", json=refresh).json() == refreshed
        multi = body | {
            "request_id": str(uuid4()),
            "interests": ["Museums", "Heritage"],
            "budget": 2500,
        }
        options = client.post("/v1/trips", json=multi).json()
        assert len(options["options"]) >= 3
        path = "/v1/trips/" + multi["request_id"] + "/choice"
        choice = {"revision": 1, "index": 1}
        saved = client.post(path, json=choice).json()
        assert saved["selected"] == 1 and saved["schedule"] == options["options"][1]
        assert client.get("/v1/trips").json()[0] == saved
        assert client.post(path, json=choice).status_code == 409
        client.cookies.clear()
        assert client.get("/v1/trips").status_code == 401
        assert client.get("/ready").status_code == 200
        client.post("/v1/sessions").raise_for_status()
        assert client.cookies.get("waymark_session")
        invalid = client.post("/v1/trips", json={"budget": "private-input"})
        assert invalid.status_code == 422 and "private-input" not in invalid.text
        assert client.get("/v1/trips").json() == []
        assert client.post(path, json=choice).status_code == 404
        assert client.post("/v1/trips", json=changed).status_code == 404


def test_world_catalog_and_local_budget(monkeypatch):
    from app import world
    from app.travel_tools import research_places

    city = "Paris, France"
    row = {
        "name": "Paris",
        "country": "France",
        "country_code": "FR",
        "latitude": 48.85341,
        "longitude": 2.3488,
    }
    monkeypatch.setattr(world, "resolve", lambda _: row)
    monkeypatch.setattr("app.travel_tools.resolve", lambda _: row)
    world.nearby.cache_clear()
    try:
        catalog = research_places(city, 2988507)["places"]
        assert catalog and all(
            p["km"] <= 10 and p["source"].startswith("https://www.geonames.org/")
            for p in catalog
        )
        brief = Brief(
            city=city,
            location_id=2988507,
            start="2030-01-01",
            days=2,
            arrival=11,
            budget=800,
            interest="Museums",
        )
        schedule = schedule_visits(brief, [p["id"] for p in catalog], True)
        assert schedule["stops"] and schedule["total"] <= 800
        assert validate_itinerary(brief, schedule["stops"])["valid"]
        assert research_places("Wrong city", 2988507)["error"] == "city_mismatch"
    finally:
        world.nearby.cache_clear()


def test_compare_required_and_costs():
    from app.travel_tools import compare_routes, trip_places

    brief = Brief(
        city="Jaipur",
        days=2,
        start="2030-02-01",
        arrival=9,
        budget=2500,
        interests=["Heritage", "Museums", "Gardens"],
        personal=[{"name": "Lunch with family", "minutes": 60, "allowance": 100}],
    )
    order = [p["id"] for p in trip_places(brief) if not p.get("required")]
    choices = compare_routes(brief, order, {})["options"]
    assert 3 <= len(choices) <= 4
    for option in choices:
        stops = option["stops"]
        assert sum(p.get("required", False) for p in stops) == 1
        assert (
            option["total"]
            == sum(p["allowance"] for p in stops) + option["transport"]
            <= 2500
        )
        assert validate_itinerary(brief, stops, option["profile"])["valid"]
    brief.budget = 20
    assert not compare_routes(brief, order, {})["options"]


def test_fx_fallback(monkeypatch):
    import httpx
    from app import fx

    monkeypatch.setenv("TWELVE_DATA_API_KEY", "test")

    def get(url, **kwargs):
        body = (
            {"code": 429}
            if "twelvedata" in url
            else {"base": "INR", "quote": "JPY", "date": "2026-04-01", "rate": 1.5}
        )
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(fx.httpx, "get", get)
    monkeypatch.setattr(fx, "_cache", {})
    assert fx.latest("JPY")["provider"] == "Frankfurter"


def test_round_trip_reserves_both_legs_and_excludes_stops():
    from app.travel_tools import compare_routes, trip_places

    brief = Brief(
        city="Jaipur",
        origin={"city": "Udaipur"},
        start="2030-01-05",
        days=3,
        arrival=9,
        budget=12000,
        interests=["Museums", "Heritage"],
        skip=["hawa"],
    )
    order = [p["id"] for p in trip_places(brief)]
    result = compare_routes(brief, order, {})
    assert result["options"]
    for option in result["options"]:
        journey = option["journey"]
        assert journey["reserve"] == 2 * journey["fare"] + 3 * 500 + 2 * 1500
        assert (
            journey["reserve"]
            + sum(s["allowance"] for s in option["stops"])
            + option["transport"]
            == option["total"]
            <= brief.budget
        )
        for stop in option["stops"]:
            assert stop["id"] != "hawa"
            start, end = journey["windows"][stop["day"]]
            assert start <= stop["start"] < stop["end"] <= end
    brief.budget = 100
    assert compare_routes(brief, order, {})["error"] == "travel_budget"
    brief.days = 1
    brief.origin.city = "Kochi"
    brief.arrival = 18
    assert compare_routes(brief, order, {})["error"] == "travel_time"


def test_international_time_zones(monkeypatch):
    from app import journeys
    from app.travel_tools import COORDS

    monkeypatch.setattr(
        journeys,
        "resolve",
        lambda _: {
            "name": "Tokyo",
            "country_code": "JP",
            "latitude": 35.68,
            "longitude": 139.7,
            "timezone": "Asia/Tokyo",
        },
    )
    brief = Brief(
        city="Tokyo",
        location_id=1,
        origin={"city": "Jaipur"},
        start="2030-01-05",
        days=5,
        arrival=9,
        budget=200000,
    )
    flight = journeys.journeys(brief, COORDS)[0]
    assert flight["mode"] == "Flight"
    assert flight["leave"].endswith("+05:30") and flight["arrive"].endswith("+09:00")
    assert flight["windows"][0][0] > 1080 and flight["windows"][-1][1] < 1080


def test_optional_transit_quote(monkeypatch):
    from datetime import UTC, datetime, timedelta

    import httpx
    from app import journeys

    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "test")

    def response(*args, **kwargs):
        route = {
            "legs": [
                {"steps": [{"transitDetails": {"transitLine": {"nameShort": "M1"}}}]}
            ],
            "duration": "1200s",
            "distanceMeters": 5000,
            "travelAdvisory": {"transitFare": {"currencyCode": "INR", "units": "40"}},
        }
        return httpx.Response(
            200, json={"routes": [route]}, request=httpx.Request("POST", args[0])
        )

    monkeypatch.setattr(httpx, "post", response)
    quote = journeys.transit_quote(
        (0, 0), (1, 1), datetime.now(UTC) + timedelta(days=1)
    )
    assert quote["price"] == 40 and quote["minutes"] == 20 and quote["lines"] == ["M1"]


def test_jaipur_four_day_plan(monkeypatch):
    from app.travel_tools import compare_routes, trip_places

    monkeypatch.delenv("GOOGLE_ROUTES_API_KEY", raising=False)
    monkeypatch.setattr(
        "app.journeys.resolve",
        lambda _: {
            "name": "Nagpur",
            "admin1": "Maharashtra",
            "country": "India",
            "country_code": "IN",
            "latitude": 21.14631,
            "longitude": 79.08491,
            "timezone": "Asia/Kolkata",
        },
    )
    brief = Brief(
        city="Jaipur",
        origin={"city": "Nagpur, Maharashtra, India", "location_id": 1262180},
        days=4,
        budget=25000,
        start="2027-01-05",
        arrival=9,
        interests=["Heritage", "Museums", "Outdoors"],
    )
    places = trip_places(brief)
    assert len(places) == 20 and all(p["tip"] and p["area"] for p in places)
    options = compare_routes(brief, [p["id"] for p in places], {})["options"]
    assert len(options) >= 3
    balanced = options[0]
    assert balanced["profile"] == "Balanced"
    stops = balanced["stops"]
    assert len({p["id"] for p in stops}) == len(stops)
    for i in range(4):
        day = [p for p in stops if p["day"] == i]
        assert day
        if i in (1, 2):
            assert sum(p["minutes"] for p in day) >= 180
    assert all(o["total"] <= brief.budget for o in options)
    for stop in stops:
        if stop.get("hours_source"):
            opening, closing = stop["visit_hours"]
            assert opening <= stop["start"] < stop["end"] <= closing


def test_anokhi_closures():
    from datetime import date

    from app.alternatives import visiting_hours
    from app.travel_tools import research_places

    museum = next(p for p in research_places("Jaipur")["places"] if p["id"] == "anokhi")
    assert visiting_hours(museum, date(2027, 1, 4)) == (0, 0)
    assert visiting_hours(museum, date(2027, 1, 3)) == (660, 990)
    assert visiting_hours(museum, date(2027, 6, 2)) == (0, 0)
    assert visiting_hours(museum, date(2027, 1, 5)) == (630, 1020)


def test_return_transit_priced_separately(monkeypatch):
    from app.journeys import journeys
    from app.travel_tools import COORDS

    def quote(start, end, when, *, arrive_by=False):
        if arrive_by:
            assert start == COORDS["Jaipur"] and when.hour == 22
            return {"price": 520, "minutes": 260}
        return {"price": 400, "minutes": 230}

    monkeypatch.setattr("app.journeys.transit_quote", quote)
    brief = Brief(
        city="Jaipur",
        origin={"city": "Udaipur"},
        days=3,
        budget=15000,
        start="2030-01-05",
        arrival=9,
    )
    route = next(j for j in journeys(brief, COORDS) if j["quote"])
    assert route["reserve"] == 920 + route["meals"] + route["stay"]
    assert "T17:40" in route["return_depart"]
    assert route["windows"][-1][1] == 1015


def test_kolkata_week_with_rides_and_closed_days():
    from app.travel_tools import Interest, compare_routes, trip_places

    brief = Brief(
        city="Kolkata",
        start="2027-01-01",
        days=7,
        arrival=9,
        budget=10000,
        interests=list(Interest.__args__),
    )
    order = [p["id"] for p in trip_places(brief)]
    options = compare_routes(brief, order, {})["options"]
    assert len(options) >= 3
    best = options[0]
    assert best["base"]["legs"] == 14
    assert set(best["matched"]) == set(brief.interests)
    assert all(sum(p["day"] == day for p in best["stops"]) >= 2 for day in range(7))
    for option in options:
        for p in option["stops"]:
            if p["id"] in ("indian", "victoria", "eco"):
                assert p["day"] != 3
            if p["id"] == "zoo":
                assert p["day"] != 6
            if p["leg"]:
                assert p["leg"]["km"] is not None
                assert {r["mode"] for r in p["rides"]} >= {"driving", "transit"}
                assert any(
                    all(p["leg"][k] == v for k, v in ride.items())
                    for ride in p["rides"]
                )


def test_rides_scale_and_allow_fixed_prices():
    from app.alternatives import local_choices

    brief = Brief(city="Kolkata", start="2027-01-01", days=7, arrival=9, budget=10000)
    assert all(
        far["cost"] > near["cost"]
        for near, far in zip(
            local_choices(2, brief), local_choices(9, brief), strict=True
        )
    )
    brief.transit = 50
    assert local_choices(9, brief)[0]["cost"] == 50


def test_mumbai_search_uses_curated_week(monkeypatch):
    from app.travel_tools import Interest, compare_routes, research_places, trip_places

    city = "Mumbai, Maharashtra, India"
    monkeypatch.setattr(
        "app.travel_tools.resolve",
        lambda _: {
            "name": "Mumbai",
            "admin1": "Maharashtra",
            "country": "India",
            "country_code": "IN",
        },
    )
    catalog = research_places(city, 1275339)
    assert len(catalog["places"]) == 24
    assert all(p["tip"] and p["coords"] for p in catalog["places"])
    brief = Brief(
        city=city,
        location_id=1275339,
        days=7,
        start="2027-01-01",
        arrival=9,
        budget=10000,
        interests=list(Interest.__args__),
    )
    order = [p["id"] for p in trip_places(brief)]
    result = compare_routes(brief, order, {})
    assert len(result["options"]) >= 3
    balanced = result["options"][0]
    assert len(balanced["stops"]) >= 14
    assert "gateway" in order and "csmvs" in order
    assert all(
        p["day"] != 3
        for option in result["options"]
        for p in option["stops"]
        if p["id"] == "sgnp"
    )
    assert set(balanced["matched"]) == set(brief.interests)
    assert all(sum(p["day"] == i for p in balanced["stops"]) >= 2 for i in range(7))


def test_overnight_journey_budgets_only_nights_at_destination(monkeypatch):
    from app.journeys import journeys
    from app.travel_tools import COORDS

    monkeypatch.setattr("app.journeys.transit_quote", lambda *args, **kwargs: None)
    brief = Brief(
        city="Jaipur",
        origin={"city": "Kolkata"},
        days=7,
        start="2027-01-01",
        arrival=9,
        budget=50000,
    )
    train = next(j for j in journeys(brief, COORDS) if j["mode"] == "Train")
    assert train["arrive"][:10] == "2027-01-02"
    assert train["return_depart"][:10] == "2027-01-06"
    assert train["nights"] == 4
    assert train["stay"] == 4 * brief.nightly
    brief.depart_hour = 8
    brief.return_hour = 20
    revised_train = next(j for j in journeys(brief, COORDS) if j["mode"] == "Train")
    assert "T08:00" in revised_train["leave"]
    assert "T20:00" in revised_train["return_arrive"]


def test_wikivoyage_extends_unfeatured_destination(monkeypatch):
    from app import guides
    from app.travel_tools import research_places

    def entry(name, lat=50.1):
        return f'<bdi class="vcard"><span class="listing-coordinates"><abbr class="latitude">{lat}</abbr><abbr class="longitude">14.4</abbr></span><span id="{name.replace(" ", "_")}" class="fn org listing-name"><a>{name}</a></span></bdi>'

    def guide(name):
        if name == "Example City":
            return {
                "title": name,
                "text": '<h2 id="See">See</h2><a href="/wiki/Example_City/Old_Town">Old Town</a>',
            }
        if name == "Example_City/Old_Town":
            return {
                "title": "Example City/Old Town",
                "text": '<h2 id="See">See</h2>'
                + entry("City Museum")
                + entry("Ruins", 2)
                + entry("Example Guest House")
                + '<h2 id="Eat">Eat</h2>'
                + entry("Restaurant"),
            }
        return None

    monkeypatch.setenv("WAYMARK_GUIDE_LOOKUP", "1")
    monkeypatch.setattr(guides, "fetch", guide)
    monkeypatch.setattr("app.travel_tools.nearby", lambda _: [])
    monkeypatch.setattr(
        "app.travel_tools.resolve",
        lambda _: {
            "name": "Example City",
            "latitude": 50.1,
            "longitude": 14.4,
            "country": "Czechia",
            "country_code": "CZ",
        },
    )
    guides._guide.cache_clear()
    try:
        catalog = research_places("Example City, Czechia", 123)["places"]
        assert [p["name"] for p in catalog] == ["City Museum"]
        assert catalog[0]["interest"] == "Museums"
        assert catalog[0]["source"].endswith("/Example_City/Old_Town#City_Museum")
        assert catalog[0]["coords"] == [50.1, 14.4]
        assert catalog[0]["guide"]
        assert not catalog[0].get("hours_source")
    finally:
        guides._guide.cache_clear()


def test_balanced_targets_full_sightseeing_days():
    from app.alternatives import generate

    brief = Brief(
        city="Kolkata",
        start="2030-01-05",
        days=7,
        arrival=9,
        budget=10000,
        interests=["Museums"],
    )
    places = [
        {
            "id": str(i),
            "name": f"Museum {i}",
            "interest": "Museums",
            "minutes": 90,
            "allowance": 100,
            "area": f"District {i // 4}",
            "coords": [22.55 + (i // 4) * 0.005, 88.34],
        }
        for i in range(28)
    ]
    plan = generate(brief, places, [p["id"] for p in places], {})[0]
    assert plan["profile"] == "Balanced"
    times = [
        sum(p["minutes"] for p in plan["stops"] if p["day"] == i) for i in range(7)
    ]
    assert all(300 <= minutes <= 360 for minutes in times)


def test_duffel_stays_returns_dated_original_currency():
    import json
    from datetime import UTC, datetime, timedelta

    import httpx
    from app.quotes import stay_offers
    from app.travel_tools import COORDS

    start = datetime.now(UTC).date() + timedelta(days=5)
    brief = Brief(city="Jaipur", start=start, days=3, arrival=9, budget=15000)

    def supplier(request):
        assert request.url.path == "/stays/search"
        body = json.loads(request.content)["data"]
        assert body["rooms"] == 1 and body["guests"] == [{"type": "adult"}]
        assert body["check_in_date"] == str(start)
        return httpx.Response(
            200,
            json={
                "data": {
                    "results": [
                        {
                            "accommodation": {"name": "Example hotel"},
                            "cheapest_rate_total_amount": "4332.44",
                            "cheapest_rate_currency": "INR",
                        }
                    ]
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(supplier)) as client:
        offers = stay_offers(
            client,
            brief,
            {"base": {"coords": [26.9, 75.8]}},
            COORDS,
            start + timedelta(days=2),
        )
    assert offers[0]["amount"] == "4332.44"
    assert offers[0]["currency"] == "INR"


def test_meal_suggestions_are_nearby_deduplicated_and_source_linked():
    from app.guides import nearby_meals

    entries = [
        {
            "name": name,
            "coords": [lat, 75.8],
            "source": "https://en.wikivoyage.org/wiki/Jaipur",
        }
        for name, lat in [
            ("Far", 27.5),
            ("Near", 26.901),
            ("Near", 26.902),
            ("Next", 26.905),
            ("Other", 26.907),
        ]
    ]
    options = nearby_meals(entries, [26.9, 75.8])
    assert [p["name"] for p in options] == ["Near", "Next"]
    assert all(p["km"] <= 1.5 and p["guide"] for p in options)
    assert nearby_meals(entries, [26.9, 75.8], excluded={"near"})[0]["name"] == "Next"


def test_duffel_round_trip_marks_sandbox_and_keeps_provider_amount(monkeypatch):
    from datetime import date

    from app import quotes
    from app.journeys import Origin
    from app.travel_tools import COORDS

    def fake_request(client, method, path, **kwargs):
        if method == "GET":
            nagpur = kwargs["params"]["query"] == "Nagpur"
            return [
                {
                    "iata_code": "NAG" if nagpur else "JAI",
                    "iata_country_code": "IN",
                    "type": "airport",
                    "latitude": 21.1 if nagpur else 26.84,
                    "longitude": 79.05 if nagpur else 75.8,
                }
            ]
        legs = kwargs["json"]["data"]["slices"]
        assert [(leg["origin"], leg["destination"]) for leg in legs] == [
            ("NAG", "JAI"),
            ("JAI", "NAG"),
        ]
        return {
            "live_mode": False,
            "offers": [
                {
                    "owner": {"name": "Test Airline"},
                    "total_amount": "7899.65",
                    "total_currency": "INR",
                    "slices": [
                        {
                            "segments": [
                                {
                                    "origin": {"iata_code": leg["origin"]},
                                    "destination": {"iata_code": leg["destination"]},
                                    "departing_at": leg["departure_date"] + "T08:00:00",
                                    "arriving_at": leg["departure_date"] + "T10:00:00",
                                }
                            ]
                        }
                        for leg in legs
                    ],
                }
            ],
        }

    monkeypatch.setattr(quotes, "request", fake_request)
    monkeypatch.setattr(
        quotes,
        "city_data",
        lambda place, coords: (
            (21.1, 79.05) if place.city == "Nagpur" else (26.84, 75.8),
            "IN",
            None,
        ),
    )
    brief = Brief.model_construct(
        city="Jaipur", origin=Origin(city="Nagpur"), start=date(2030, 1, 4)
    )
    result, live = quotes.flight_offers(None, brief, COORDS, date(2030, 1, 7))
    assert not live
    assert result[0]["amount"] == "7899.65"
    assert "JAI 2030-01-07" in result[0]["details"]
