# Waymark

**Plan the whole trip from one brief.** Enter a destination, travel dates, and a per-person budget. Waymark builds a day-by-day itinerary, compares feasible routes, and explains the time and cost trade-offs. Add a starting city to include the outbound and return journeys.

**[Open the live planner](https://waymark-travel-woad.vercel.app/)** · [View architecture](#system-design) · [Run locally](#run-locally) · [API readiness](https://waymark-travel-backend.onrender.com/ready)

| Srinagar | Kochi | Kolkata | Jaipur |
| :---: | :---: | :---: | :---: |
| ![Srinagar destination photo](frontend/public/Srinagar.webp) | ![Kochi destination photo](frontend/public/Kochi.webp) | ![Kolkata destination photo](frontend/public/Kolkata.webp) | ![Jaipur destination photo](frontend/public/Jaipur0.webp) |

## What you can do

- **Compare up to four itineraries.** Choose a balanced plan, lower spending, a slower pace, or quicker local connections when distinct options fit.
- **See the trip in travel order.** Follow departure, arrival, stay logistics, sightseeing, lunch breaks, transfers, and the return home. Open linked sources and map directions from the itinerary.
- **Keep control of the plan.** Choose several interests, add must-see stops, swap a visit, or refresh the same trip. Private trip history preserves saved plans and the selected route.
- **Plan across destinations.** Worldwide city search combines curated coverage, a local GeoNames index, and public Wikivoyage guides. Available sights, dining, photos, and visiting hours vary by city.

Intercity fares, lodging, visit costs, and prices shown as ranges are planning estimates. Check dated schedules, availability, venue hours, and booking prices at the linked providers.

## System design

```mermaid
flowchart LR
    Browser["Traveller's browser"]
    Web["Next.js and TypeScript<br/>Vercel"]
    API["FastAPI<br/>Render Docker service"]
    Graph["LangGraph<br/>Planning workflow"]
    Client["MCP ClientSession"]
    Worker["FastMCP tool server<br/>Python subprocess"]
    DB[("Neon PostgreSQL<br/>Sessions, revision metadata, checkpoints")]
    LLM["LangChain<br/>Gemini or Groq"]
    Travel["Curated sights and GeoNames index<br/>Wikivoyage, Open-Meteo, Google Routes"]
    Support["API helpers<br/>City search, currency, photos, price ranges"]

    Browser --> Web
    Web -->|Same-origin /v1 requests| API
    API --> Graph
    API --> DB
    Graph -->|PostgresSaver| DB
    Graph --> Client
    Client <-->|MCP over stdio| Worker
    Worker --> Travel
    Graph -.->|Optional ranking and descriptions| LLM
    API --> Support
    Support -.->|Optional price estimate| LLM
```

The web app runs on Vercel and proxies browser API requests to FastAPI on Render. The API owns session validation and starts the MCP subprocess. LangGraph owns the planning sequence and branches. PostgreSQL stores the trip thread and graph state. The model ranks sourced candidates and can write short descriptions. Scheduling, budget checks, and route validation run in Python.

### LangGraph workflow

```mermaid
flowchart TD
    Start([Start]) --> Research["1 · research<br/>Discover sights, check forecast, rank candidates"]
    Research --> Itinerary["2 · itinerary<br/>Prioritize and schedule a draft"]
    Itinerary --> Validation["3 · validation<br/>Check timetable and estimated budget"]
    Validation -->|Invalid and repair unused| Repair["4 · repair<br/>Enable budget-aware scheduling"]
    Repair --> Itinerary
    Validation -->|Valid or repair already used| Compare["5 · compare<br/>Search and validate feasible alternatives"]
    Compare --> Finish["6 · finish<br/>Summarize revision and describe stops"]
    Finish --> End([End])
```

**Three planning roles, one graph, six nodes, one MCP server, and five tools.** Research and Itinerary order known candidate IDs. Review verifies the draft through MCP and can suggest a revised order for one repair pass. The comparisons come from a bounded search, with separate goals for coverage, cost, pace, and local travel time. Deterministic ordering is available when a model is disabled or unavailable.

### MCP contracts

```mermaid
sequenceDiagram
    participant G as LangGraph
    participant C as MCP ClientSession
    participant T as FastMCP worker
    Note over C,T: FastAPI opens stdio and checks the manifest at startup
    G->>C: Discover places and check weather
    C->>T: research_places and lookup_forecast
    T-->>C: Candidates, citations, forecast status
    C-->>G: Structured tool results
    G->>C: Build and validate a draft
    C->>T: schedule_visits then validate_itinerary
    T-->>C: Timed visits, total, constraint findings
    C-->>G: Draft and review
    opt Draft fails its first check
        G->>C: Request one budget-aware repair
        C->>T: schedule_visits then validate_itinerary
        T-->>C: Revised draft and review
        C-->>G: Revised results
    end
    G->>C: Compare trade-offs
    C->>T: compare_routes
    T-->>C: Validated alternatives or feasibility error
    C-->>G: Comparison results
```

| MCP tool | Graph caller | What the tool returns |
| --- | --- | --- |
| `research_places` | `research` | Sourced candidate sights, destination reference, and available food listings |
| `lookup_forecast` | `research` | Rain information or an availability status for the dates |
| `schedule_visits` | `itinerary` | A draft schedule and estimated total |
| `validate_itinerary` | `validation` | A validity decision, problems, and a recalculated total |
| `compare_routes` | `compare` | Distinct feasible plans with journey, daily schedule, and costs, or a structured constraint error |

The API opens an MCP client session over stdio, verifies the tool manifest, and sends typed tool arguments with bounded timeouts. The worker owns the tool implementations. See the [graph](backend/app/travel_graph.py), [MCP server](backend/app/travel_tools.py), and [route search](backend/app/alternatives.py).

## Run locally

Use Python 3.12, Node.js 24, and a direct PostgreSQL connection. From the repository root in PowerShell, create the environment.

```powershell
python -m venv .venv-verified
$py = '.\.venv-verified\Scripts\python.exe'
& $py -m pip install -e "backend[workflow,test]"
Copy-Item .env.example .env
```

Skip the copy if you already have a `.env`. Set `WAYMARK_DATABASE_URL` to the PostgreSQL connection string. In Neon, turn connection pooling off when copying the string and retain `sslmode=require`. Keep secrets in the backend environment.

| Backend variable | Purpose |
| --- | --- |
| `WAYMARK_DATABASE_URL` | Required direct PostgreSQL URL for sessions and checkpoints |
| `WAYMARK_PROVIDER` | `disabled`, `gemini`, or `groq` for ranking. Start with `disabled` to try the deterministic workflow |
| `GEMINI_API_KEY`, `WAYMARK_GEMINI_MODEL` | Gemini ranking when selected. The key separately enables optional stop descriptions and price-range assistance |
| `GROQ_API_KEY`, `WAYMARK_GROQ_MODEL` | Groq ranking when selected |
| `GOOGLE_ROUTES_API_KEY` | Optional scheduled public transit for supported intercity searches |
| `TWELVE_DATA_API_KEY` | Optional fresh FX quotes. Frankfurter supplies the fallback reference rate |
| `WAYMARK_GUIDE_LOOKUP` | Set to `0` to disable the public Wikivoyage lookup |
| `WAYMARK_SECURE_COOKIE` | `0` for local HTTP and `1` for production HTTPS |

Start the API in the first terminal, from the repository root.

```powershell
$py = '.\.venv-verified\Scripts\python.exe'
& $py -m app.db.migrate
& $py -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Start the web app in a second terminal, from the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1
```

Open the [local web app](http://127.0.0.1:3000), [readiness endpoint](http://127.0.0.1:8000/ready), or [OpenAPI explorer](http://127.0.0.1:8000/docs). FastAPI starts MCP automatically. Wikivoyage's public API requires no key.

## Demo the workflow

1. Plan a seven-day trip from **Nagpur to Jaipur** with **₹25,000 per person** and several interests. Open the travel days and compare the route options.
2. Switch routes and check the visit count, local travel time, and budget breakdown. Replace a stop and inspect the new revision.
3. Reload and open **My trips** to recover the saved plan. Try a lower budget to see which travel and stay costs are already committed.
4. Plan a local itinerary for **Osaka** and inspect the guide citations, activity descriptions, and coverage across interests.

## Testing and deployment

Use a dedicated PostgreSQL database in `WAYMARK_TEST_DATABASE_URL` for backend tests and the benchmark. From the repository root:

```powershell
$py = '.\.venv-verified\Scripts\python.exe'
& $py -m pytest backend/tests/test_travel.py -q
& $py backend/evaluate.py
npm.cmd --prefix frontend run build
```

The [benchmark](backend/evaluate.py) measures planning latency, route constraints, and top-three retrieval relevance on a small labelled development set. A historical local run of 20 sequential requests recorded **327 ms p50**, **479 ms p95**, and **76 of 76 returned routes** passing the tested constraints. The latency measurement excluded startup, guide lookup, and live model or forecast calls.

| Service | Deployment setup |
| --- | --- |
| Render | Repository root as build context, `./deploy/api.Dockerfile`, Docker Command blank, `/ready` health check. The image command runs migrations and starts FastAPI. Use the [Blueprint](render.yaml) or configure the service directly. |
| Neon | Direct connection in `WAYMARK_DATABASE_URL`. Enable `WAYMARK_SECURE_COOKIE=1` on the public API. Set optional provider keys in Render. |
| Vercel | Root directory `frontend`. Set `WAYMARK_API_ORIGIN` to the Render service origin with no trailing slash. |

For a Docker Compose deployment, configure `deploy/backend.env` from `.env.example` and run `docker compose -f deploy/compose.yaml up -d --build`. For scheduled workspace cleanup, run `python -m app.db.purge` against the deployed database. [Compose configuration](deploy/compose.yaml)

## Data and attribution

- GeoNames powers the local sights index and currency metadata under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [GeoNames downloads](https://download.geonames.org/export/dump/)
- Wikivoyage listings are adapted under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Trip entries link back to the originating guide. [Wikivoyage](https://en.wikivoyage.org/)
- Destination photos carry attribution where supplied. Venue sources, Maps directions, transport links, and lodging search links are surfaced alongside the itinerary.
