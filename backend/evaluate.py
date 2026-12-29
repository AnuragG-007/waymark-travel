"""Run with WAYMARK_TEST_DATABASE_URL pointing at an isolated local test DB."""

import os
from datetime import date, timedelta
from math import ceil
from time import perf_counter
from uuid import uuid4

from app.api import app
from app.db.migrate import migrate
from app.travel_graph import rank_candidates
from app.travel_tools import Interest, research_places
from fastapi.testclient import TestClient

# Hand-labelled relevant IDs. Judge the first three scheduled visits, in time order.
LABELS = {
    ("Kolkata", "Wildlife"): {"zoo"},
    ("Kolkata", "Spiritual"): {"paul", "kalighat", "dakshineswar"},
    ("Kolkata", "Museums"): {"victoria", "science", "indian", "jorasanko", "planet"},
    ("Kolkata", "Waterfront"): {
        "howrah",
        "princep",
        "flowers",
        "millennium",
        "lake",
        "eco",
        "dakshineswar",
    },
    ("Jaipur", "Museums"): {"city-jaipur", "anokhi", "albert", "gems"},
    ("Jaipur", "Gardens"): {"ram", "jawahar", "sisodia", "vidhya"},
    ("Udaipur", "Waterfront"): {"fateh", "pichola"},
    ("Udaipur", "Spiritual"): {"jagdish"},
    ("Srinagar", "Gardens"): {"nishat", "shalimar", "pari"},
    ("Kochi", "Spiritual"): {"francis", "santa"},
}


def run():
    dsn = os.environ["WAYMARK_TEST_DATABASE_URL"]
    os.environ.update(
        WAYMARK_DATABASE_URL=dsn,
        WAYMARK_PROVIDER="disabled",
        WAYMARK_GUIDE_LOOKUP="0",
        GOOGLE_ROUTES_API_KEY="",
        WAYMARK_SECURE_COOKIE="0",
    )
    migrate(dsn)
    retrieval_hits = 0
    retrieval_recall = 0
    for (city, tag), expected in LABELS.items():
        ranked = rank_candidates(research_places(city)["places"], [tag])
        relevant = expected.intersection(p["id"] for p in ranked[:3])
        retrieval_hits += bool(relevant)
        retrieval_recall += len(relevant) / len(expected)
    print(
        "Retrieval hits@3",
        retrieval_hits,
        "/",
        len(LABELS),
        "macro recall@3",
        round(retrieval_recall / len(LABELS), 3),
    )
    durations = []
    hits = recall = valid = count = 0
    interests = list(Interest.__args__)
    with TestClient(app, headers={"x-waymark": "1"}) as client:
        client.post("/v1/sessions").raise_for_status()
        cases = [(city, [tag], 2) for city, tag in LABELS]
        cases.extend([("Kolkata", interests, 7)] * 5 + [("Jaipur", interests, 4)] * 5)
        for i, (city, tags, days) in enumerate(cases):
            body = {
                "request_id": str(uuid4()),
                "revision": 0,
                "start": "2030-01-04",
                "city": city,
                "interests": tags,
                "days": days,
                "arrival": 9,
                "budget": 10000,
            }
            if city == "Jaipur" and days == 4:
                body.update(origin={"city": "Udaipur"}, budget=25000)
            start = perf_counter()
            response = client.post("/v1/trips", json=body)
            durations.append((perf_counter() - start) * 1000)
            response.raise_for_status()
            result = response.json()
            best = result["options"][0]
            if i < len(LABELS):
                expected = LABELS[city, tags[0]]
                matches = expected.intersection(p["id"] for p in best["stops"][:3])
                hits += bool(matches)
                recall += len(matches) / len(expected)
            for option in result["options"]:
                count += 1
                stops = option["stops"]
                last = {}
                journey = option.get("journey")
                total = (option.get("journey") or {}).get("reserve", 0)
                ok = len({p["id"] for p in stops}) == len(stops)
                for p in stops:
                    day = p["day"]
                    ride = p["leg"] or {}
                    total += p["allowance"] + ride.get("cost", 0)
                    ok &= (
                        last.get(day, 0) + ride.get("minutes", 0) + ride.get("break", 0)
                        <= p["start"]
                        < p["end"]
                        <= 1080
                    )
                    ok &= (
                        date.fromisoformat(body["start"]) + timedelta(days=day)
                    ).weekday() != p.get("closed_weekday")
                    if journey:
                        lower, upper = journey["windows"][day]
                        ok &= lower <= p["start"] and p["end"] <= upper
                    ok &= p.get("opens", 0) <= p["start"] and p["end"] <= p.get(
                        "closes", 1440
                    )
                    last[day] = p["end"]
                valid += bool(ok and total == option["total"] <= body["budget"])
            if i == 10:
                print(
                    "Kolkata",
                    len(best["stops"]),
                    len({p["day"] for p in best["stops"]}),
                    len(best["matched"]),
                    best["total"],
                )
    print(
        "HTTP plans",
        len(durations),
        "p50/p95 ms",
        *[round(sorted(durations)[ceil(q * len(durations)) - 1]) for q in (0.5, 0.95)],
    )
    print(
        "Scheduled hits@3",
        hits,
        "/",
        len(LABELS),
        "macro recall@3",
        round(recall / len(LABELS), 3),
        "valid options",
        valid,
        "/",
        count,
    )
    assert valid == count


if __name__ == "__main__":
    run()
