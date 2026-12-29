"""Bounded search for distinct, feasible local sightseeing itineraries."""

import itertools
from datetime import timedelta
from math import ceil

from app.world import distance

PROFILES = {
    "Balanced": ("auto", 5, "Aim for a full sightseeing day and group nearby stops."),
    "Spend less": (
        "transit",
        3,
        "Prioritize cheaper visits and walking where practical.",
    ),
    "Take it slow": ("auto", 2, "Two visits a day at most, with longer breaks."),
    "Quick connections": (
        "fast",
        6,
        "Favor short walks and faster transfers by taxi.",
    ),
}


def matches(place, interests):
    return {place["interest"], *place.get("tags", [])}.intersection(interests)


def transfer(origin, target, brief, profile):
    policy = PROFILES[profile][0]
    km = None
    if origin.get("coords") and target.get("coords"):
        km = round(distance(*origin["coords"], *target["coords"]), 2)
    if km is not None and km <= (1.6 if policy == "transit" else 0.9):
        mode, cost, minutes = "walking", 0, max(10, ceil(km * 20))
    elif policy == "fast" or (policy == "auto" and km is not None and km > 4):
        mode, cost, minutes = (
            "driving",
            brief.taxi if brief.taxi is not None else 250,
            30,
        )
    else:
        mode, cost, minutes = (
            "transit",
            brief.transit if brief.transit is not None else 50,
            45,
        )
    if km is not None:
        minutes, cost = ride_estimate(mode, km, brief)
    return {
        "mode": mode,
        "cost": cost,
        "minutes": minutes,
        "km": km,
        "break": 30 if profile == "Take it slow" else 0,
    }


def ride_estimate(mode, km, brief):
    if mode == "walking":
        return max(10, ceil(km * 20)), 0
    if mode == "driving":
        cost = brief.taxi
        minutes = ceil(10 + km * 1.25 * 60 / 22)
        if brief.taxi is None:
            cost = max(70, ceil(40 + 20 * max(0, km * 1.25 - 1)))
    else:
        cost = (
            brief.transit
            if brief.transit is not None
            else max(10, ceil(10 + km * 1.25 * 3))
        )
        minutes = ceil(18 + km * 1.25 * 60 / 20)
    return minutes, cost


def local_choices(km, brief):
    if km is None:
        return []
    choices = []
    for mode in (["walking"] if km <= 1.6 else []) + ["transit", "driving"]:
        minutes, cost = ride_estimate(mode, km, brief)
        choices.append({"mode": mode, "minutes": minutes, "cost": cost})
    return choices


def stay_base(stops):
    # Minimize hotel-to-first and last-to-hotel distances over sightseeing days.
    endpoints = []
    for _, group in itertools.groupby(stops, key=lambda p: p["day"]):
        day = list(group)
        endpoints.extend([day[0], day[-1]])
    known = [p for p in endpoints if p.get("coords")]
    if len({tuple(p["coords"]) for p in known}) < 2:
        return None

    def commute(p):
        return sum(distance(*p["coords"], *q["coords"]) for q in known)

    base = min(known, key=commute)
    return {
        "near": base["name"],
        "coords": base["coords"],
        "area": base.get("area"),
        "average_km": round(commute(base) / len(known), 1),
        "legs": len(known),
    }


def visiting_hours(place, day):
    if place.get("closed_weekday") == day.weekday():
        return 0, 0
    if place["id"] == "anokhi":
        if day.weekday() == 0 or (5, 31) <= (day.month, day.day) < (7, 15):
            return 0, 0
        if day.weekday() == 6:
            return 660, 990
    return place.get("opens", 0), place.get("closes", 1440)


def make_day(day, route, brief, profile, journey=None):
    minute = (brief.arrival if day == 0 else 9) * 60
    latest = 1080
    if journey:
        minute, latest = journey["windows"][day]
    lunch = False
    stops = []
    for place in route:
        leg = transfer(stops[-1], place, brief, profile) if stops else None
        if leg:
            minute += leg["minutes"] + leg["break"]
        opening, closing = visiting_hours(place, brief.start + timedelta(days=day))
        minute = max(minute, opening)
        pause = None
        if stops and not lunch and minute + place["minutes"] > 810 and minute < 900:
            pause = minute
            minute += 45
            lunch = True
        end = minute + place["minutes"]
        if end > min(latest, closing):
            return None
        stops.append(
            dict(
                place,
                day=day,
                start=minute,
                end=end,
                leg=leg,
                lunch=pause,
                visit_hours=[opening, closing] if place.get("hours_source") else None,
            )
        )
        minute = end
    return stops


def cost(stops):
    return sum(p["allowance"] + (p.get("leg") or {}).get("cost", 0) for p in stops)


def score(days, brief, profile, rain, ranks, journey):
    stops = [p for day in days for p in day]
    covered = set()
    value = 0
    for position, p in enumerate(stops):
        tags = matches(p, brief.interests)
        # Give a focused request priority early in the trip, subject to hours.
        if tags and len(brief.interests) <= 2:
            value += 45 / (position + 1)
            if tags - covered:
                value += 35 / (position + 1)
        covered.update(tags)
        outdoor = p["interest"] == "Outdoors" or bool(
            {"Gardens", "Waterfront"}.intersection(p.get("tags", []))
        )
        indoor = p["interest"] == "Museums" or "Spiritual" in p.get("tags", [])
        if indoor and 540 <= p["start"] < 900:
            value += 14
        if outdoor and p["start"] >= 900:
            value += 20
        value += 12 * bool(tags) + ranks.get(p["id"], 0)
        wet = rain.get(str(brief.start + timedelta(days=p["day"]))) or 0
        if p["interest"] == "Outdoors" and wet >= 60:
            value -= 18
        leg = p.get("leg")
        if leg:
            value -= leg["minutes"] * 0.25 + (leg["km"] or 0) * 2
    value += len(covered) * 165
    for i, day in enumerate(days):
        if not day:
            continue
        start, end = (
            journey["windows"][i]
            if journey
            else ((brief.arrival if i == 0 else 9) * 60, 1080)
        )
        value += 75
        if end - start >= 300:
            value += 130 * (len(day) >= 2) + 35 * (len(day) >= 3)
        # Aim for 5–6 hours on full days while reserving time for lunch and rides.
        target = min(330, max(0, end - start - 90))
        visit_minutes = sum(p["minutes"] for p in day)
        productive = min(visit_minutes, target)
        if profile == "Balanced":
            value += 0.65 * productive + 0.4 * min(180, productive)
            value -= max(0, visit_minutes - 360) * 1.5
        else:
            value += 0.35 * productive
        areas = {p["area"] for p in day if p.get("area")}
        value -= max(0, len(areas) - 1) * 22
        for left, right in itertools.pairwise(day):
            if left.get("area") and left["area"] == right.get("area"):
                value += 20
            if right.get("id") == "jal" and right["start"] >= 900:
                value += 6
    if profile == "Spend less":
        return value + len(stops) * 24 - cost(stops) * 0.06
    if profile == "Quick connections":
        return (
            len(stops) * 160
            + value
            - sum(p["leg"]["minutes"] for p in stops if p["leg"])
        )
    return value + len(stops) * 38 - cost(stops) * 0.015


def generate(brief, catalog, order, rain, journeys=None):
    """Search day and slot insertions. Preserve personal stops as hard constraints."""
    lookup = {p["id"]: p for p in catalog}
    required = [p for p in catalog if p.get("required")]
    ranked = [lookup[k] for k in order if k in lookup and not lookup[k].get("required")]
    ranks = {p["id"]: len(ranked) - i for i, p in enumerate(ranked)}
    # Insert neighbours together so early pruning does not scatter a district
    # across several days. Preserve the agent's priorities in the score.
    clusters = {}
    coverage = {
        tag: sum(tag in matches(p, brief.interests) for p in ranked)
        for tag in brief.interests
    }
    ranked = sorted(
        ranked,
        key=lambda p: min(
            (coverage[tag] for tag in matches(p, brief.interests)),
            default=len(ranked) + 1,
        ),
    )
    for place in ranked:
        clusters.setdefault(place.get("area") or place["id"], []).append(place)
    insertion_order = [p for group in clusters.values() for p in group]
    choices = []
    signatures = set()
    for profile, (_, limit, reason) in PROFILES.items():
        pool = []
        width = max(3, 18 // (len(journeys or [None]) * max(1, brief.days // 3)))
        for journey in journeys or [None]:
            reserve = journey["reserve"] if journey else 0
            if reserve > brief.budget:
                continue
            beam = [[[] for _ in range(brief.days)]]
            for place in required + insertion_order:
                candidates = [] if place.get("required") else list(beam)
                for days in beam:
                    for day, route in enumerate(days):
                        if len(route) >= limit:
                            continue
                        for pos in range(len(route) + 1):
                            trial = make_day(
                                day,
                                route[:pos] + [place] + route[pos:],
                                brief,
                                profile,
                                journey,
                            )
                            if trial is None:
                                continue
                            option = days.copy()
                            option[day] = trial
                            if sum(cost(d) for d in option) <= brief.budget - reserve:
                                candidates.append(option)
                candidates.sort(
                    key=lambda d: score(d, brief, profile, rain, ranks, journey),
                    reverse=True,
                )
                beam = candidates[:width]
                if not beam:
                    break
            for days in beam:
                stops = [p for day in days for p in day]
                if not stops:
                    continue
                quality = score(days, brief, profile, rain, ranks, journey)
                if journey:
                    penalty = {
                        "Spend less": 0.06,
                        "Balanced": 0.008,
                        "Quick connections": 0.002,
                        "Take it slow": 0.006,
                    }[profile]
                    weight = {
                        "Spend less": 0.01,
                        "Balanced": 0.05,
                        "Quick connections": 0.45,
                        "Take it slow": 0.12,
                    }[profile]
                    quality -= (
                        reserve * penalty
                        + (journey["minutes"] + journey["return_minutes"]) * weight / 2
                    )
                pool.append((quality, journey, stops, reserve))
        for _, journey, stops, reserve in sorted(
            pool, key=lambda item: item[0], reverse=True
        ):
            signature = (
                tuple(sorted(p["id"] for p in stops)),
                cost(stops),
                sum(p["leg"]["minutes"] for p in stops if p["leg"]) // 15,
            )
            signature = (journey["mode"] if journey else None, signature)
            if signature in signatures:
                continue
            if (
                profile == "Spend less"
                and choices
                and cost(stops) + reserve >= choices[0]["total"]
            ):
                continue
            signatures.add(signature)
            choices.append(
                {
                    "profile": profile,
                    "reason": reason,
                    "stops": stops,
                    "total": cost(stops) + reserve,
                    "journey": journey,
                    "transport": sum(p["leg"]["cost"] for p in stops if p["leg"]),
                    "travel_minutes": sum(
                        p["leg"]["minutes"] for p in stops if p["leg"]
                    ),
                    "matched": sorted(
                        {tag for p in stops for tag in matches(p, brief.interests)}
                    ),
                }
            )
            break
    return choices
