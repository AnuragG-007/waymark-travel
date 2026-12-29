"""Money ranges for planning, using an existing itinerary estimate as an anchor."""

from pydantic import BaseModel, ConfigDict, Field


class PriceRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    low: int = Field(ge=0)
    high: int = Field(gt=0)


def anchor(kind, brief, route):
    if kind == "flights":
        journey = route.get("journey") or {}
        choices = [journey, *route.get("connections", [])]
        flight = next((c for c in choices if c.get("mode") == "Flight"), None)
        if flight is None:
            return 0, 0
        return flight["fare"] + flight.get("return_fare", flight["fare"]), 0
    journey = route.get("journey") or {}
    nights = journey.get("nights", brief.days - 1)
    return journey.get("stay", brief.nightly * nights) if nights > 0 else 0, nights


def lookup(kind, brief, route, planner):
    amount, nights = anchor(kind, brief, route)
    if amount <= 0:
        return {"status": "no_estimate"}
    fallback = PriceRange(low=amount * 75 // 100, high=(amount * 135 + 99) // 100)
    category = (
        f"one room for {nights} nights"
        if kind == "stays"
        else "one adult round-trip economy flight"
    )
    origin = brief.origin.city if brief.origin and kind == "flights" else ""
    result, mode = planner.choose(
        fallback,
        f"Give a rough INR planning range for {category}. Origin: {origin}. "
        f"Destination: {brief.city}. Start: {brief.start}. Trip length: {brief.days} days. "
        f"The itinerary model estimates INR {amount}. Keep low and high around that anchor. "
        "Return whole INR amounts. This is a planning estimate without access to booking inventory.",
        lambda value: (
            amount // 2 <= value.low < value.high <= amount * 2
            and value.low <= amount <= value.high
        ),
    )
    return {
        "status": "ok",
        "low": result.low,
        "high": result.high,
        "basis": amount,
        "nights": nights,
        "source": "gemini" if mode == "provider" else "waymark",
    }
