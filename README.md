# Waymark travel planner

Waymark plans one to seven days of sightseeing worldwide where the sightseeing index has coverage. Choose the destination, optional starting city, dates and a per-person budget. The planner defaults to a mix of heritage, museums and outdoor stops. Revise the same trip to compare added, removed and rescheduled stops. The browser workspace lasts seven days.

## Running on Windows

For a fresh checkout use Python 3.12 and Node 24. Run these commands once in PowerShell.

    python -m venv .venv-verified
    .\.venv-verified\Scripts\python.exe -m pip install -e "backend[workflow,test]"
    Copy-Item .env.example .env

Enter a direct PostgreSQL URL in .env. For Neon turn off pooling and keep sslmode=require. Existing installations can continue using the earlier CIVICASSIST_ variable names. WAYMARK_DATABASE_URL remains the direct PostgreSQL connection. WAYMARK_PROVIDER selects groq, gemini or disabled. The existing key and model variables still apply. Research sends the city, travel constraints and public candidate information to the configured model. The optional weather request sends the destination coordinates and dates to Open-Meteo.

In the first PowerShell terminal, from the project directory:

    $py = '.\.venv-verified\Scripts\python.exe'
    & $py -m app.db.migrate
    & $py -m uvicorn app.api:app --host 127.0.0.1 --port 8000

In a second terminal:

    Set-Location frontend
    npm.cmd ci
    npm.cmd run dev -- --hostname 127.0.0.1

Open http://127.0.0.1:3000 and check the API at http://127.0.0.1:8000/ready. The MCP process starts with FastAPI. Migration 010 adds the travel thread type and revision counter. Existing records are preserved. The old civic endpoints are retired from the running server.

## How a trip is built

The research agent calls research_places and lookup_forecast through a private MCP stdio session, then ranks candidates. The itinerary agent sequences them and calls schedule_visits. The independent validation agent calls validate_itinerary and can return a revised priority order to the itinerary agent. The graph allows one repair pass. The comparison node then calls compare_routes for multi-interest or personal-stop requests and validates every returned option. Legacy single-interest API requests keep their previous scheduling behavior. Each role uses the configured LangChain model for its ranking decisions when available and falls back to deterministic logic if the provider is unavailable. PostgreSQL stores the checkpoint under the owning session. Resubmitting the same brief is idempotent and conflicting edits to an older revision return HTTP 409.

The four featured cities are Srinagar, Kochi, Kolkata and Jaipur. Udaipur is also available through Change city. Rajasthan references include [Jaipur tourism](https://www.tourism.rajasthan.gov.in/jaipur.html) and [Udaipur tourism](https://www.tourism.rajasthan.gov.in/udaipur.html). Visit durations, activity spending and transfer buffers are planning assumptions. The planner checks its daily time window and estimated budget. Confirm venue hours, transport and admission prices before departure. [Open-Meteo](https://open-meteo.com/) supplies near-term rain forecasts when available.

## Automated round trips

Select a starting city for return travel or choose **I'm already there** for local sightseeing. No device coordinates are requested. Centres under 2 km apart in the same country use the local workflow. The date range includes travel days. Set leave-at and arrive-by times in Trip preferences. The defaults are 06:00 on the first day and 22:00 on the last day in the starting city’s time zone. The daily timeline shows the estimated travel legs, arrival, bag drop and checkout. The lodging reserve counts nights between arrival and departure at the destination. The comparison tool calculates local time at the destination and reserves 45 minutes on either side of the sightseeing window. Longer transfers or time-zone differences can leave whole days free of visits.

For a round trip the default food reserve is INR 500 per day and the lodging reserve is INR 1,500 per night. Adjust under Trip preferences. Daily travel to the first visit and back from the last visit, taxes, insurance and incidental spending are not individually priced. Selecting a different mode or Replace stop opens an editable revision. Use **Edit or refresh trip** and **Refresh itinerary** to recompute and save, even when the inputs stay the same. The browser sends the current revision as refresh_revision so retrying the same submission does not create a second revision. A refresh can change rankings and returns to the first option.

The daily overview totals sightseeing minutes, transfer minutes and local visit and transfer allowances. Breaks and meals are separate. Jaipur has 20 curated stops. Seven carry published visiting windows, including [City Palace](https://citypalace.org/visit) and [Anokhi Museum](https://www.anokhimuseum.com/opening-times/). Anokhi uses a separate Sunday window, Monday closure and seasonal closure. These windows are stored locally and can change. Confirm holiday dates and last admission at the linked venue. Unlisted hours are unknown. The planner groups nearby sights by area when available.

Transport scenarios are planning estimates. Road and rail distances approximate 1.25 times city-centre great-circle distance. The model uses the following inputs.

- Rail uses INR 1.387 per estimated km, based on AC 3-tier passenger yield in the [Indian Railways 2024–25 report](https://rb.indianrailways.gov.in/public/cms/pdf/reports/Indian_Railways_Annual_Statistical_Statements%2C_2024-25_%28Bilingual%29/Indian_Railways_Annual_Report_%26_Accounts%2C_2024-25_%28English%29/2026/06/1782386716259INDIAN_RAILWAYS_ANNUAL_REPORT__ACCOUNTS%2C_2024-25_%28ENGLISH%29_%281%29.pdf#page=24), with a model minimum of INR 180 plus INR 100 for access. Time assumes 58 km/h plus 90 minutes.
- Flights use INR 5.15 per straight-line km from [IndiGo FY25 Q4 results](https://www.goindigo.in/press-releases/indigo-reported-its-fourth-quarter-and-fiscal-year-2025-results.html). Model floors of INR 3,000 domestic and INR 7,000 international plus INR 1,000 access apply. Allow 740 km/h plus four hours domestic or five and a half hours across borders.
- Cab estimates use the [Delhi AC taxi benchmark](https://transport.delhi.gov.in/sites/default/files/Transport/circulars-orders/output.pdf), INR 40 for the first km plus INR 20 per additional km. The assumed speed is 28 or 48 km/h plus 15 minutes. Bus and metro estimates assume INR 2 per estimated km with a minimum, plus access time.
- Outside India these models use an illustrative 1.5 multiplier. Cross-border trips consider flights only. The estimates do not establish route availability. Without a separate transit result the return mirrors the outbound duration and fare.

For optional public transit lookup set GOOGLE_ROUTES_API_KEY in the root .env and restart FastAPI. Enable the [Google Routes API](https://developers.google.com/maps/documentation/routes/transit-route) on that key. A request sends city-centre coordinates and outbound departure time for future same-country trips up to 750 km. A returned route adds a Scheduled transit option with line details and its INR fare if present. Other currencies and missing fares use the model. When an outbound transit route is found, a second request checks the reverse direction for the requested arrive-by time at home. Each request may incur provider charges, including on refresh. Missing return prices use the outbound estimate.

## Comparing local routes

Select one or more interests, optionally add up to five personal stops with durations and costs, then set transit and taxi allowances per person. The graph keeps personal names out of model prompts. Exact names matched case-insensitively replace a suggested visit. Other personal stops use the supplied details without geocoding. A directions link passes its two endpoints to Google Maps when opened.

The route search tries each stop in different day and time slots, retaining up to 32 candidates at each step for each of four goals. It scores interest coverage, ranking, rain, cost and time. The selected option is persisted through POST /v1/trips/{id}/choice with revision and zero-based index. A new plan saves the first option by default. Some requests have fewer than four feasible options. Search is bounded and can miss feasible routes.

Estimates cover visits and transfers between stops on the same day. When coordinates are available transfer times scale with distance. With missing coordinates transit reserves 45 minutes and taxis 30. Short straight-line distances can suggest walking, using 20 minutes per kilometre with a ten-minute minimum. Without coordinates, the planner uses a ride allowance. All ride costs are editable examples. Verify schedules, accessible routes and fares locally.

The INR total converts at the latest dated Frankfurter reference rate. Set TWELVE_DATA_API_KEY in the root .env and restart the API for optional recent exchange-rate quotes. GET /v1/rates/{currency} accepts three-letter uppercase codes. The backend accepts Twelve Data quotes within five minutes and falls back to Frankfurter. The active page checks once per minute. Currency mappings come from GeoNames countryInfo under CC BY 4.0. Display conversion leaves the INR budget and saved calculations intact.

## Worldwide search

Plan worldwide searches populated places via Open-Meteo geocoding. The city name goes to the search service and the selected numeric ID is resolved again in MCP. The local index uses up to 20 deduplicated sights in the same country within 10 km of the returned centre. When the inner radius has fewer than 14 distinct names, the lookup considers sights up to 25 km away. Some cities still have sparse or missing coverage. Distance is straight-line from the centre. Dynamic visits reserve 35 to 150 minutes by category and INR 300 outdoors or INR 800 otherwise, independent of local prices. Verify access, actual costs and transit before travel.

The compressed backend/app/sights.tsv.gz index is adapted from the [GeoNames worldwide extract](https://download.geonames.org/export/dump/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It retains ID, name, latitude, longitude, feature code and country for selected museums, parks, gardens, monuments, historic sites, temples, beaches and other sightseeing features. The place index contains 192,609 records. The five featured and legacy Indian city shortcuts use separate curated schedules.

## Wikivoyage place discovery

The research MCP tool can add up to 36 source-linked candidates from curated records, the local GeoNames index and [Wikivoyage city guides](https://en.wikivoyage.org/wiki/Main_Page). The public [MediaWiki API](https://www.mediawiki.org/wiki/API:Parsing_wikitext) requires no API key. Waymark reads named listings from **See** and **Do**, checks coordinates within 25 km, fetches up to three district guides when needed, deduplicates names, and caches the catalog in memory for 30-minute periods. It uses only the destination name in the guide request. Listings are adapted from linked guide articles under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Set WAYMARK_GUIDE_LOOKUP=0 for offline development or to disable the extra lookup. A guide timeout falls back to available local data.

The LLM ranks sourced IDs. After route validation, Gemini makes one bounded request to write short descriptions for up to 36 public stops across the route options. Every stop has a catalog or visit-tip fallback. Personal stop names are excluded from this request. Set GEMINI_API_KEY to enable this optional pass. If WAYMARK_GEMINI_MODEL is blank, the backend uses gemini-3.1-flash-lite. It does not supply places, opening hours, prices or travel distances. Guide listing hours remain unknown unless a separate published source is recorded. The Balanced planner aims for roughly 300–360 minutes of visits on full sightseeing days. Short travel windows, closures, limited coverage and tight budgets can shorten the day. Visit durations, lunch and transfers are shown separately. The daily timeline links to a Maps route in stop order and splits days with more than five stops to support mobile waypoint limits.

## Local rides and accommodation

When coordinates are known the transit allowance defaults to INR 10 plus INR 3 per estimated road kilometre, rounded up. Explicit per-ride inputs override the model. Each link shows an alternative for comparison. Only the highlighted transfer counts towards the schedule and total. Map points are approximate and local fares are illustrative. For multi-day trips the hotel search uses the first or last sightseeing stop with the shortest mean straight-line distance to known daily endpoints. Links let travellers check prices. Kolkata includes three property examples. Rooms and intercity fares require confirmation before booking.

Mumbai includes 24 curated sights with neighbourhoods, visit ideas and approximate map points, including Colaba, Kala Ghoda, Malabar Hill, Bandra and Borivali. The special Mumbai catalog supports both the city shortcut and the GeoNames search result. See [Incredible India](https://www.incredibleindia.gov.in/en/maharashtra/mumbai) and [Mumbai City tourism](https://mumbaicity.gov.in/en/tourism/places-of-interest/).

Kolkata includes 20 sights. Published visiting information comes from [Indian Museum](https://indianmuseumkolkata.org/visitors-information/), [Victoria Memorial](https://victoriamemorial-cal.org/visit-us/), [Science City](https://sciencecitykolkata.org.in/), [Birla Planetarium](https://mpbirlaplanetarium.org/tickets/), [Alipore Zoo](https://kolkatazoo.in/web/fee-zoo-hours) and [Eco Park](https://ecoparknewtown.com/about-us). Other time windows are planning assumptions. Verify special closures and showtimes.

## Three-minute demo

1. Choose Jaipur, add Udaipur as your starting city, select three days and a ₹12,000 budget. Build the itinerary and inspect the journey comparison.
2. Select Replace stop on a visit and press Update itinerary. Compare the new timings and costs.
3. Reload the page, then open the saved revision under My trips. A zero budget demonstrates the empty itinerary state.

## Deployment

For Render, use the root `render.yaml` Blueprint or create a Docker Web Service from the repository root with Dockerfile `./deploy/api.Dockerfile`. Leave the Docker Command field blank. The container applies migrations and starts FastAPI on Render's `PORT`. FastAPI starts MCP internally. Set `WAYMARK_DATABASE_URL` to a direct Neon connection string, `WAYMARK_SECURE_COOKIE=1`, and `WAYMARK_PROVIDER=disabled` for the initial deployment. Use `/ready` as the health check.

On Vercel, set the project root to `frontend` and `WAYMARK_API_ORIGIN` to the Render service origin without a trailing slash.

### Docker Compose on a VPS

Copy .env.example to deploy/backend.env and configure the database and any providers. Run from the checkout root with Docker Compose v2.

    docker compose -f deploy/compose.yaml up -d --build
    docker compose -f deploy/compose.yaml ps
    docker compose -f deploy/compose.yaml exec api python -m app.db.purge

Compose runs migrations before API startup and requires secure cookies. Route HTTPS traffic through a TLS reverse proxy to 127.0.0.1:8080. Apply client rate limits at the public proxy. Schedule the purge command daily to remove expired workspaces. Historical migrations retain their original names and checksums for existing databases.

## Trip quality benchmark

Run the following from the project root with WAYMARK_TEST_DATABASE_URL set to a dedicated test database. This creates real test workspaces and uses the same FastAPI, LangGraph, MCP and PostgreSQL path as the app.

    & .\.venv-verified\Scripts\python.exe backend/evaluate.py

On the local Windows development machine, 20 sequential requests with deterministic ranking and dates outside the forecast window took 327 ms at p50 and 479 ms at p95 (nearest rank, excluding startup and session creation). Seventy-six returned routes passed the benchmark checks for unique stops, daily and journey windows, stored closures, transfer gaps, budget and total reconciliation. Network latency, live providers, Wikivoyage and cold starts are outside this measurement.

The ten hand-labelled city/interest pairs in the script cover five curated cities. Hit@3 counts queries with at least one relevant sight in the first three. Macro recall@3 averages the proportion of labelled sights found per query. Candidate ranking scored 10/10 hits and 79.5% recall. Chronological sightseeing order scored 10/10 hits and 70.8% recall. These development examples were used for tuning. They measure internal relevance and consistency, with no claims about worldwide accuracy, ticket prices or visitor satisfaction.

## Travel price estimates

Waymark can show estimated INR ranges for round-trip flights or all nights in a room. With GEMINI_API_KEY and WAYMARK_GEMINI_MODEL on the backend, Gemini can suggest a range around the itinerary's existing estimate. Without that configuration, Waymark uses a deterministic range. The request only includes the route, trip dates and planning amount. Ranges do not query inventory or modify budgets. Confirm live prices and book on the linked transport or lodging site. The estimate endpoint is rate-limited to 40 requests per database per day.

Meal breaks can show up to two named Wikivoyage Eat listings within 1.5 km straight-line of the next stop. Maps links remain for destinations with sparse dining records. Verify the venue hours, menu and walking route. Route scoring prefers indoor and worship visits earlier in the day and parks or waterfront later when time and opening hours permit. Destination imagery uses credited local photos or a licensed Wikimedia Commons image. The loader is a CSS scene and supports reduced motion.

## Verification

Set WAYMARK_TEST_DATABASE_URL to a dedicated PostgreSQL test database. Run:

    & $py -m pytest backend/tests -q
    Set-Location frontend
    npm.cmd run build

With the API and frontend running against a test database, run python frontend/tests/browser_smoke.py from the root using a Python installation with Playwright and Chrome. Use the existing app.db.purge command for expired workspaces. Configure HTTPS and WAYMARK_SECURE_COOKIE=1 before public deployment.
