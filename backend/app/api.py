"""Waymark trip planning API. Uses existing PostgreSQL and provider settings."""

from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

import httpx
import psycopg
from anyio import (
    BrokenResourceError,
    ClosedResourceError,
    EndOfStream,
    fail_after,
    to_thread,
)
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from langgraph.checkpoint.postgres import PostgresSaver
from mcp.shared.exceptions import McpError
from pydantic import BaseModel, Field

from app.city_photo import destination_photo
from app.config import database_url, load_backend_env
from app.errors import ServiceError
from app.fx import latest
from app.http_guard import BrowserAPIGuard
from app.journeys import city_data
from app.price_estimates import lookup
from app.sessions import failure, health, new_session, owned
from app.travel_graph import connect_travel, trip_graph
from app.travel_provider import Planner
from app.travel_tools import COORDS, Brief
from app.world import search_cities


@asynccontextmanager
async def lifespan(app):
    load_backend_env()
    with PostgresSaver.from_conn_string(database_url()) as saver:
        saver.setup()
    async with connect_travel() as client:
        app.state.client = client
        app.state.planner = Planner()
        app.state.price_planner = Planner(provider="gemini")
        yield


app = FastAPI(title="Waymark Travel Planner", version="1.0", lifespan=lifespan)
app.add_middleware(BrowserAPIGuard)
app.post("/v1/sessions", status_code=201)(new_session)
app.get("/health")(health)


@app.exception_handler(ServiceError)
async def service_error(request: Request, error: ServiceError):
    return failure(error.code, error.status, error.fields)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    return failure("invalid_request", 422, [list(e["loc"]) for e in error.errors()])


@app.exception_handler(psycopg.Error)
async def database_error(request: Request, error: psycopg.Error):
    return failure("database_unavailable", 503)


def migrations_ready() -> bool:
    with psycopg.connect(database_url(), connect_timeout=3) as db:
        return (
            db.execute(
                "SELECT 1 FROM schema_migrations WHERE migration='011_quote_usage.sql'"
            ).fetchone()
            is not None
        )


@app.get("/ready")
async def ready():
    if not await to_thread.run_sync(migrations_ready):
        return failure("migrations_pending", 503)
    try:
        with fail_after(4):
            tools = await app.state.client.list_tools()
    except (
        TimeoutError,
        OSError,
        McpError,
        BrokenResourceError,
        ClosedResourceError,
        EndOfStream,
    ):
        return failure("travel_tool_unavailable", 503)
    return {"status": "ready", "tools": [item.name for item in tools.tools]}


@app.get("/v1/cities")
def cities(q: Annotated[str, Query(min_length=2, max_length=80)]):
    try:
        return search_cities(q.strip())
    except (httpx.HTTPError, ValueError, KeyError):
        raise ServiceError("search_unavailable", 503) from None


@app.get("/v1/rates/{currency}")
def rate(currency: str):
    if (
        len(currency) != 3
        or not currency.isascii()
        or not currency.isalpha()
        or currency.upper() != currency
    ):
        raise ServiceError("invalid_currency", 422)
    try:
        return latest(currency)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise ServiceError("rate_unavailable", 503) from None


class TripRequest(Brief):
    request_id: UUID
    revision: int = Field(ge=0, le=100)


def graph_for(db):
    return trip_graph(
        app.state.client,
        app.state.planner,
        PostgresSaver(db),
        gemini=app.state.price_planner,
    )


def config(tid):
    return {"configurable": {"thread_id": str(tid)}, "recursion_limit": 10}


def present(tid, revision, state):
    return {
        "id": tid,
        "revision": revision,
        **{k: state[k] for k in ("brief", "forecast", "schedule", "review", "trace")},
        "source": state["catalog"]["source"],
        "changes": state.get("changes", []),
        "options": state.get("options", []),
        "selected": state.get("selected", 0),
    }


@app.get("/v1/trips")
def list_trips(scope: Annotated[tuple, Depends(owned)]):
    db, sid = scope
    rows = db.execute(
        "SELECT id, revision FROM workflow_threads WHERE session_id=%s AND kind='travel' ORDER BY created_at DESC LIMIT 25",
        (sid,),
    ).fetchall()
    graph = graph_for(db)
    return [
        present(row["id"], row["revision"], graph.get_state(config(row["id"])).values)
        for row in rows
    ]


@app.post("/v1/trips")
def plan_trip(body: TripRequest, scope: Annotated[tuple, Depends(owned)]):
    db, sid = scope
    tid = body.request_id
    brief = body.model_dump(
        mode="json", exclude_none=True, exclude={"request_id", "revision"}
    )
    row = db.execute(
        "SELECT revision FROM workflow_threads WHERE id=%s AND session_id=%s AND kind='travel'",
        (tid, sid),
    ).fetchone()
    graph = graph_for(db)
    previous = {}
    if row:
        previous = graph.get_state(config(tid)).values
        if (
            Brief.model_validate(previous["brief"]).model_dump(
                mode="json", exclude_none=True
            )
            == brief
        ):
            return present(tid, row["revision"], previous)
        if row["revision"] != body.revision:
            raise ServiceError("stale_revision", 409)
    else:
        if body.revision:
            raise ServiceError("trip_not_found", 404)
        if db.execute(
            "SELECT 1 FROM workflow_threads WHERE session_id=%s AND kind='travel' LIMIT 1 OFFSET 24",
            (sid,),
        ).fetchone():
            raise ServiceError("workspace_full", 409)
        if not db.execute(
            "INSERT INTO workflow_threads(id,session_id,kind) VALUES (%s,%s,'travel') ON CONFLICT DO NOTHING RETURNING id",
            (tid, sid),
        ).fetchone():
            raise ServiceError("trip_id_unavailable", 409)
    prior = (
        {key: previous[key] for key in ("brief", "schedule", "review")}
        if previous
        else {}
    )
    state = graph.invoke({"brief": brief, "prior": prior}, config(tid))
    if not state["review"]["valid"]:
        raise ServiceError("unable_to_validate", 422)
    revision = db.execute(
        "UPDATE workflow_threads SET revision=revision+1 WHERE id=%s RETURNING revision",
        (tid,),
    ).fetchone()["revision"]
    return present(tid, revision, state)


class Choice(BaseModel, extra="forbid"):
    revision: int = Field(ge=1, le=100)
    index: int = Field(ge=0, le=3)


@app.post("/v1/trips/{tid}/choice")
def choose(tid: UUID, body: Choice, scope: Annotated[tuple, Depends(owned)]):
    db, sid = scope
    row = db.execute(
        "SELECT revision FROM workflow_threads WHERE id=%s AND session_id=%s AND kind='travel' FOR UPDATE",
        (tid, sid),
    ).fetchone()
    if not row:
        raise ServiceError("trip_not_found", 404)
    graph = graph_for(db)
    state = graph.get_state(config(tid)).values
    if body.revision != row["revision"]:
        raise ServiceError("stale_revision", 409)
    if body.index >= len(state.get("options", [])):
        raise ServiceError("unknown_option", 422)
    if state.get("selected") == body.index:
        return present(tid, row["revision"], state)
    option = state["options"][body.index]
    update = {
        "schedule": option,
        "review": {"valid": True, "problems": [], "total": option["total"]},
        "selected": body.index,
        "changes": ["Switched to " + option["profile"]],
    }
    graph.update_state(config(tid), update, as_node="finish")
    db.execute("UPDATE workflow_threads SET revision=revision+1 WHERE id=%s", (tid,))
    return present(tid, row["revision"] + 1, state | update)


class EstimateRequest(BaseModel, extra="forbid"):
    revision: int = Field(ge=1, le=100)
    index: int = Field(ge=0, le=3)
    kind: Literal["flights", "stays"]


@app.post("/v1/trips/{tid}/price-estimates")
def prices(tid: UUID, body: EstimateRequest, scope: Annotated[tuple, Depends(owned)]):
    db, sid = scope
    row = db.execute(
        "SELECT revision FROM workflow_threads WHERE id=%s AND session_id=%s AND kind='travel'",
        (tid, sid),
    ).fetchone()
    if not row:
        raise ServiceError("trip_not_found", 404)
    if body.revision != row["revision"]:
        raise ServiceError("stale_revision", 409)
    state = graph_for(db).get_state(config(tid)).values
    options = state.get("options", [])
    if body.index >= len(options):
        raise ServiceError("unknown_option", 422)
    with psycopg.connect(database_url(), autocommit=True) as quota:
        quota.execute("DELETE FROM waymark_quote_usage WHERE day < current_date - 7")
        reserved = quota.execute("""
        INSERT INTO waymark_quote_usage(day,requests) VALUES (CURRENT_DATE,1)
        ON CONFLICT (day) DO UPDATE SET requests=waymark_quote_usage.requests+1
        WHERE waymark_quote_usage.requests < 40 RETURNING requests
        """).fetchone()
    if not reserved:
        return {"status": "daily_limit"}
    return lookup(
        body.kind,
        Brief.model_validate(state["brief"]),
        options[body.index],
        app.state.price_planner,
    )


@app.get("/v1/trips/{tid}/photo")
def photo(tid: UUID, scope: Annotated[tuple, Depends(owned)]):
    db, sid = scope
    if not db.execute(
        "SELECT 1 FROM workflow_threads WHERE id=%s AND session_id=%s AND kind='travel'",
        (tid, sid),
    ).fetchone():
        raise ServiceError("trip_not_found", 404)
    state = graph_for(db).get_state(config(tid)).values
    brief = Brief.model_validate(state["brief"])
    point, _, _ = city_data(brief, COORDS)
    return {"photo": destination_photo(brief.city, *point)}
