"""Collaborating research, itinerary and review agents with bounded repair."""

import os
import sys
from contextlib import asynccontextmanager
from typing import TypedDict

from anyio import (
    BrokenResourceError,
    ClosedResourceError,
    EndOfStream,
    fail_after,
    from_thread,
)
from langgraph.graph import END, START, StateGraph
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError
from pydantic import BaseModel, Field

from app.alternatives import matches
from app.errors import ServiceError
from app.stop_descriptions import describe_routes


@asynccontextmanager
async def connect_travel():
    params = StdioServerParameters(
        command=sys.executable,
        env={
            "GOOGLE_ROUTES_API_KEY": os.getenv("GOOGLE_ROUTES_API_KEY", ""),
            "WAYMARK_GUIDE_LOOKUP": os.getenv("WAYMARK_GUIDE_LOOKUP", "1"),
        },
        args=["-m", "app.travel_tools"],
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        names = {t.name for t in (await client.list_tools()).tools}
        if names != {
            "research_places",
            "lookup_forecast",
            "schedule_visits",
            "validate_itinerary",
            "compare_routes",
        }:
            raise RuntimeError("Travel tool manifest mismatch")
        yield client


class Ranking(BaseModel):
    order: list[str] = Field(
        min_length=1,
        max_length=24,
        description="Place IDs in preferred order, using the exact id values from the candidate list.",
    )


class TripState(TypedDict, total=False):
    brief: dict
    catalog: dict
    forecast: dict
    order: list
    schedule: dict
    review: dict
    trace: list
    repair: bool
    changes: list
    prior: dict
    options: list
    selected: int


def rank_candidates(places, interests):
    return sorted(places, key=lambda p: -len(matches(p, interests)))


def trip_graph(client, planner, saver, gemini=None):
    def call(name, arguments):
        async def invoke():
            with fail_after(22 if name == "compare_routes" else 9):
                response = await client.call_tool(name, arguments)
                if response.isError or response.structuredContent is None:
                    raise ValueError(name)
                return response.structuredContent

        try:
            return from_thread.run(invoke)
        except (
            TimeoutError,
            ValueError,
            OSError,
            McpError,
            ClosedResourceError,
            BrokenResourceError,
            EndOfStream,
        ):
            raise ServiceError("travel_tool_unavailable", 503) from None

    def rank(prompt, ordered):
        if not ordered:
            return [], "personal stops only"
        # Keep the model prompt bounded. Every verified candidate still reaches scheduling.
        ids = [place["id"] for place in ordered[:24]]
        result, mode = planner.choose(
            Ranking(order=ids),
            prompt
            + " Use only these exact IDs: "
            + str(ids)
            + ". Candidates: "
            + str(
                [
                    {
                        k: p[k]
                        for k in (
                            "id",
                            "name",
                            "area",
                            "interest",
                            "minutes",
                            "allowance",
                            "tags",
                        )
                        if k in p
                    }
                    for p in ordered[:24]
                ]
            ),
            lambda value: (
                len(set(value.order)) == len(value.order)
                and set(value.order) <= set(ids)
            ),
        )
        return result.order + [
            p["id"] for p in ordered if p["id"] not in result.order
        ], mode

    def research(state):
        brief = state["brief"]
        destination = {k: brief[k] for k in ("city", "location_id") if k in brief}
        catalog = call("research_places", destination)
        if catalog.get("error") or (
            not catalog["places"] and not brief.get("personal")
        ):
            raise ServiceError(catalog.get("error", "no_attractions"), 422)
        forecast = call(
            "lookup_forecast",
            dict(destination, start=brief["start"], days=brief["days"]),
        )
        interests = brief.get("interests") or [brief["interest"]]
        ordered = rank_candidates(catalog["places"], interests)
        order, mode = rank(
            f"Research agent. Prioritize {interests} for this traveler. Rank each ID once. ",
            ordered,
        )
        return {
            "catalog": catalog,
            "forecast": forecast,
            "order": order,
            "repair": False,
            "trace": [
                f"Research · ranked {len(order)} sourced places ({mode}). {forecast['status']}."
            ],
        }

    def itinerary(state):
        places = {p["id"]: p for p in state["catalog"]["places"]}
        ordered = [places[k] for k in state["order"]]
        brief = state["brief"]
        order, mode = rank(
            f"Itinerary agent. Sequence these research picks for {brief['city']}, {brief['days']} days, interests {brief.get('interests') or brief['interest']}, "
            f"considering {state['forecast']}. Preserve traveler priorities. ",
            ordered,
        )
        proposal = call(
            "schedule_visits",
            {"brief": brief, "order": order, "enforce_budget": state["repair"]},
        )
        return {
            "schedule": proposal,
            "order": order,
            "trace": state["trace"]
            + [f"Itinerary · scheduled {len(proposal['stops'])} visits ({mode})."],
        }

    def validate(state):
        review = call(
            "validate_itinerary",
            {"brief": state["brief"], "stops": state["schedule"]["stops"]},
        )
        trace = state["trace"] + [
            "Validation · "
            + (", ".join(review["problems"]) or "budget and timing checks passed.")
        ]
        if not review["valid"] and not state["repair"]:
            places = sorted(state["catalog"]["places"], key=lambda p: p["allowance"])
            order, mode = rank(
                f"Review agent. Resolve {review['problems']} within INR {state['brief']['budget']}. "
                "Return a repair priority for the itinerary agent. ",
                places,
            )
            return {
                "order": order,
                "review": review,
                "trace": trace
                + [f"Validation · requested a budget-aware revision ({mode})."],
            }
        return {"review": review, "trace": trace}

    def compare(state):
        brief = state["brief"]
        if not any(brief.get(k) for k in ("interests", "personal", "origin")):
            return {"options": [], "selected": 0}
        response = call(
            "compare_routes",
            {
                "brief": brief,
                "order": state["order"],
                "rain": state["forecast"].get("rain", {}),
            },
        )
        if response.get("error"):
            raise ServiceError(response["error"], 422, response.get("costs"))
        options = response["options"]
        if not options and brief.get("personal"):
            raise ServiceError("personal_stops_infeasible", 422)
        if not options:
            return {
                "options": [],
                "selected": 0,
                "schedule": {"stops": [], "total": 0},
                "review": {"valid": True, "problems": [], "total": 0},
            }
        preferred = options[0]
        return {
            "schedule": preferred,
            "review": {"valid": True, "problems": [], "total": preferred["total"]},
            "options": options,
            "selected": 0,
            "trace": state["trace"]
            + [
                f"Compared {len(options)} feasible routes including transfers. Verified time, budget and required stops."
            ],
        }

    def finish(state):
        changes = []
        previous = state.get("prior")
        if previous:

            def slots(s):
                return {
                    p["name"]: (p["day"], p["start"]) for p in s["schedule"]["stops"]
                }

            old, new = slots(previous), slots(state)
            changes.extend("Removed " + name for name in old if name not in new)
            changes.extend("Added " + name for name in new if name not in old)
            changes.extend(
                "Rescheduled " + name
                for name in new
                if name in old
                and (
                    old[name] != new[name]
                    or previous["brief"]["start"] != state["brief"]["start"]
                )
            )
            changes.append(
                f"Trip estimate: INR {previous['review']['total']} → INR {state['review']['total']}"
            )
        options = state.get("options") or []
        routes = describe_routes(
            options or [state["schedule"]], state["brief"]["city"], gemini
        )
        return {
            "changes": changes,
            "schedule": routes[0],
            "options": routes if options else [],
        }

    builder = StateGraph(TripState)
    builder.add_node("research", research)
    builder.add_node("itinerary", itinerary)
    builder.add_node("validation", validate)
    builder.add_node("repair", lambda _: {"repair": True})
    builder.add_node("compare", compare)
    builder.add_node("finish", finish)
    builder.add_edge(START, "research")
    builder.add_edge("research", "itinerary")
    builder.add_edge("itinerary", "validation")
    builder.add_conditional_edges(
        "validation",
        lambda s: "compare" if s["review"]["valid"] or s["repair"] else "repair",
    )
    builder.add_edge("compare", "finish")
    builder.add_edge("finish", END)
    builder.add_edge("repair", "itinerary")
    return builder.compile(checkpointer=saver)
