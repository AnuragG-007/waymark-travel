"use client";
import { FormEvent, useRef, useEffect, useState } from "react";

import { Explore, Credits } from "./explore";
import {
  MapPin,
  CalendarDays,
  Clock,
  Wallet,
  Sunrise,
  Compass,
  ArrowRight,
  X,
  TrainFront,
  Plane,
} from "lucide-react";

import {
  Stays,
  JourneySummary,
  DayTravel,
  journeyEvents,
  duration,
  stopTip,
} from "./journey";
type Brief = {
  refresh_revision?: number;
  origin?: { city: string; location_id?: number; country?: string };
  depart_hour?: number;
  return_hour?: number;
  meals?: number;
  nightly?: number;
  skip?: string[];
  preferred_mode?: string;
  country?: string;
  personal?: Personal[];
  interests?: string[];
  transit?: number;
  taxi?: number;
  city: string;
  location_id?: number;
  start: string;
  days: number;
  arrival: number;
  budget: number;
  interest: string;
};
import {
  Converter,
  Options,
  Transfer,
  interests,
  inr as currency,
  type Route,
  type Personal,
  type Stop,
} from "./routes";
type Trip = {
  options?: Route[];
  selected?: number;
  id: string;
  revision: number;
  brief: Brief;
  schedule: { stops: Stop[] };
  review: { total: number };
  forecast: {
    status: string;
    rain?: Record<string, number>;
    retrieved?: string;
  };
  trace: string[];
  source: string;
  changes: string[];
};
const time = (n: number) =>
  String(Math.floor(n / 60)).padStart(2, "0") +
  ":" +
  String(n % 60).padStart(2, "0");
const dayDate = (s: string, i: number) => {
  const date = new Date(s + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + i);
  return date.toISOString().slice(0, 10);
};
type TripCost = {
  mode: string;
  round_trip: number;
  minutes: number;
  stay: number;
  meals: number;
  reserve: number;
};
class BudgetError extends Error {
  constructor(
    public costs: TripCost[],
    public code: string,
  ) {
    super("No sightseeing plan fits these trip settings.");
  }
}
async function api(path: string, body?: unknown) {
  const r = await fetch("/v1/" + path, {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    headers: { "x-waymark": "1", "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (r.status === 422) {
    const { error } = await r.json();
    const code = error?.code;
    if (
      (code === "travel_budget" || code === "travel_fit") &&
      error.fields?.length
    ) {
      throw new BudgetError(error.fields, code);
    }
    const reasons: Record<string, string> = {
      travel_time:
        "The return journey leaves no sightseeing time. Extend the trip or choose a closer city.",
      travel_budget:
        "Travel, meals and stays use the entire budget. Raise it or change the allowances under Trip preferences.",
      travel_fit:
        "No visits fit after travel. Try different dates, a larger budget or another travel mode.",
      mode_unavailable:
        "That travel mode is unavailable for these dates. Choose Auto under Trip preferences.",
    };
    if (reasons[code]) throw new Error(reasons[code]);
    if (code === "personal_stops_infeasible")
      throw new Error(
        "No route found with every must-see stop. Try adding a day, starting earlier or raising the budget.",
      );
    throw new Error(
      code === "no_attractions"
        ? "The destination catalog has no sights near this city. Try a nearby city or add your own stops."
        : "Check the selected destination and trip details.",
    );
  }
  if (!r.ok)
    throw new Error(
      r.status === 401
        ? "session"
        : r.status === 409
          ? "Your workspace changed or reached its limit. Reload to see the saved plans."
          : r.status === 429
            ? "Too many requests. Try again in a minute."
            : "Could not complete the request. Check your connection and try again.",
    );
  return r.json();
}
type Destination = Pick<Brief, "city" | "location_id" | "country">;
const featured = ["Srinagar", "Kochi", "Kolkata", "Jaipur", "Udaipur"];
function CitySearch({
  origin = false,
  value,
  onPick,
}: {
  origin?: boolean;
  value: Destination;
  onPick: (item: Destination) => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Destination[]>([]);
  const [status, setStatus] = useState("");
  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const rows: Destination[] = await api(
          "cities?q=" + encodeURIComponent(term),
        );
        if (active) {
          setResults(rows);
          setStatus(
            rows.length ? "" : "No cities found. Try another spelling.",
          );
        }
      } catch {
        if (active)
          setStatus("Search unavailable. Choose a featured city or try again.");
      }
    }, 400);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);
  if (value.city)
    return (
      <div className="city">
        <button type="button" onClick={() => onPick({ city: "" })}>
          <MapPin size={18} />
          {origin ? "From · " : "To · "}
          {value.city}
          <b>{origin ? "Change start" : "Change city"}</b>
        </button>
      </div>
    );
  return (
    <div className="city">
      <label>
        {origin ? "Starting city · compare return fares" : "Search worldwide"}
        <input
          type="search"
          autoFocus
          required
          maxLength={80}
          placeholder={
            origin ? "Search your current city" : "Try Tokyo, Paris or Mumbai"
          }
          value={query}
          onChange={(event) => {
            const text = event.target.value;
            setQuery(text);
            setResults([]);
            setStatus(text.trim().length >= 2 ? "Searching…" : "");
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              if (results.length) onPick(results[0]);
            }
          }}
        />
      </label>
      <div role="status">{status}</div>
      {results.map((item) => (
        <button
          type="button"
          key={item.location_id}
          onClick={() => onPick(item)}
        >
          {item.city}
        </button>
      ))}
      <div className="shortcuts">
        {featured.map((city) => (
          <button type="button" key={city} onClick={() => onPick({ city })}>
            {city}
          </button>
        ))}
      </div>
    </div>
  );
}
export default function Home() {
  const [form, setForm] = useState<Brief>({
    city: "Jaipur",
    start: "",
    days: 2,
    arrival: 9,
    budget: 12000,
    interest: "Heritage",
  });
  const [trips, setTrips] = useState<Trip[]>([]),
    [current, setCurrent] = useState<Trip | null>(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [budgetError, setBudgetError] = useState<BudgetError | null>(null),
    [ready, setReady] = useState(false);
  const [request, setRequest] = useState(""),
    [session, setSession] = useState(false);
  useEffect(() => {
    setForm((f) => ({
      ...f,
      start: new Date(Date.now() + 86400000).toISOString().slice(0, 10),
    }));
    api("trips")
      .then((saved: Trip[]) => {
        setSession(true);
        setTrips(saved);
      })
      .catch((e) => {
        if (e.message !== "session") setError(e.message);
      })
      .finally(() => setReady(true));
  }, []);
  useEffect(() => {
    if (budgetError)
      planner.current
        ?.querySelector(".budgetHelp")
        ?.scrollIntoView({ block: "nearest" });
  }, [budgetError]);
  function edit<K extends keyof Brief>(key: K, value: Brief[K]) {
    setBudgetError(null);
    setForm((f) => ({ ...f, [key]: value }));
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.city || originSearch) return;
    setBusy(true);
    setError("");
    setBudgetError(null);
    const id = current?.id || request || crypto.randomUUID();
    setRequest(id);
    if (
      new Set((form.personal ?? []).map((p) => p.name.trim().toLowerCase()))
        .size !== (form.personal ?? []).length
    ) {
      setError("Enter each personal stop only once.");
      setBusy(false);
      return;
    }
    try {
      if (!session) {
        await api("sessions", {});
        setSession(true);
      }
      const trip: Trip = await api("trips", {
        ...form,
        interest: selected[0],
        interests: selected,
        refresh_revision: current?.revision,
        request_id: id,
        revision: current?.revision || 0,
      });
      planner.current?.close();
      setPreview(null);
      setCurrent(trip);
      setForm(trip.brief);
      requestAnimationFrame(() =>
        document.getElementById("route")?.scrollIntoView(),
      );
      setTrips((old) => [trip, ...old.filter((t) => t.id !== trip.id)]);
      setRequest("");
    } catch (e) {
      if (e instanceof BudgetError) {
        setBudgetError(e);
        return;
      }
      const msg = (e as Error).message;
      if (msg === "session") {
        setSession(false);
        setCurrent(null);
        setRequest("");
        setTrips([]);
      }
      setError(
        msg === "session"
          ? "Your saved session expired. Submit again to start a new plan."
          : msg,
      );
    } finally {
      setBusy(false);
    }
  }
  const [preview, setPreview] = useState<number | null>(null);
  const chosen = preview ?? current?.selected ?? 0;
  const route = current?.options?.[chosen];
  const total = route?.total ?? current?.review.total ?? 0;
  const selected = form.interests?.length ? form.interests : [form.interest];
  const personal = form.personal ?? [];
  function changeStop(index: number, fields: Partial<Personal>) {
    edit(
      "personal",
      personal.map((item, i) => (index === i ? { ...item, ...fields } : item)),
    );
  }
  async function saveChoice() {
    if (!current || !route || busy) return;
    setBusy(true);
    setError("");
    try {
      const trip: Trip = await api("trips/" + current.id + "/choice", {
        index: chosen,
        revision: current.revision,
      });
      setCurrent(trip);
      setForm(trip.brief);
      setPreview(null);
      setTrips((old) => old.map((t) => (t.id === trip.id ? trip : t)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const planner = useRef<HTMLDialogElement>(null);
  const [originSearch, setOriginSearch] = useState(false);
  function revise(update: Partial<Brief>) {
    if (!current || busy) return;
    setPreview(null);
    setError("");
    setForm({ ...current.brief, ...update });
    focusPlanner();
  }
  function focusPlanner(newTrip = false) {
    setOriginSearch(!form.origin && newTrip);
    setBudgetError(null);
    planner.current?.showModal();
    if (planner.current) planner.current.scrollTop = 0;
  }
  return (
    <main id="main">
      <Explore
        count={trips.length}
        busy={busy || !ready}
        choose={(city, interest) => {
          setCurrent(null);
          setPreview(null);
          setRequest("");
          setError("");
          setForm((f) => ({
            ...f,
            city,
            interest,
            interests: ["Heritage", "Museums", "Outdoors"],
            skip: [],
            preferred_mode: "Auto",
            personal: [],
            country: undefined,
            location_id: undefined,
          }));
          focusPlanner(true);
        }}
      />
      <dialog
        className="planner"
        ref={planner}
        aria-labelledby="plan-title"
        onCancel={(event) => {
          if (busy) event.preventDefault();
        }}
      >
        <div
          className="cover"
          style={{
            backgroundImage:
              form.location_id || !form.city
                ? "linear-gradient(125deg,#113245,#246865)"
                : "linear-gradient(0deg,#101627bb,transparent),url(/" +
                  form.city +
                  (["Udaipur", "Jaipur"].includes(form.city) ? "0" : "") +
                  ".webp)",
          }}
        >
          <h2 id="plan-title">
            {current ? "Revise your trip" : "Plan your trip"}
          </h2>
          <button
            className="close"
            disabled={busy}
            onClick={() => planner.current?.close()}
            aria-label="Close planner"
          >
            <X />
          </button>
        </div>
        <form onSubmit={submit}>
          <fieldset disabled={busy || !ready}>
            <CitySearch
              key={form.city}
              value={form}
              onPick={(item) => {
                setError("");
                setForm((f) => ({
                  ...f,
                  location_id: undefined,
                  country: undefined,
                  personal: [],
                  skip: [],
                  preferred_mode: "Auto",
                  ...item,
                }));
              }}
            />
            <div className="fields" hidden={!form.city}>
              {form.city && (
                <div className="origin">
                  {originSearch || form.origin ? (
                    <>
                      <CitySearch
                        key={"origin" + form.origin?.city}
                        origin
                        value={form.origin ?? { city: "" }}
                        onPick={(item) => {
                          setForm((f) => ({
                            ...f,
                            origin: item.city ? item : undefined,
                            preferred_mode: "Auto",
                          }));
                          setOriginSearch(!item.city);
                        }}
                      />
                      <button
                        type="button"
                        className="local"
                        onClick={() => {
                          setOriginSearch(false);
                          edit("origin", undefined);
                        }}
                      >
                        I'm already there · plan locally
                      </button>
                    </>
                  ) : (
                    <button
                      className="add"
                      type="button"
                      onClick={() => setOriginSearch(true)}
                    >
                      ＋ Add starting city for a round trip
                    </button>
                  )}
                </div>
              )}
              <label>
                <span>
                  <CalendarDays size={17} />
                  First day
                </span>
                <input
                  type="date"
                  required
                  value={form.start}
                  onChange={(e) => edit("start", e.target.value)}
                />
              </label>
              <label>
                <span>
                  <Clock size={17} />
                  Last day
                </span>
                <input
                  type="date"
                  required
                  min={form.start}
                  max={form.start ? dayDate(form.start, 6) : undefined}
                  value={form.start ? dayDate(form.start, form.days - 1) : ""}
                  onChange={(e) => {
                    if (e.target.value && form.start)
                      edit(
                        "days",
                        Math.max(
                          1,
                          Math.min(
                            7,
                            1 +
                              (Date.parse(e.target.value) -
                                Date.parse(form.start)) /
                                86400000,
                          ),
                        ),
                      );
                  }}
                />
              </label>
              <label>
                <span>
                  <Wallet size={17} />
                  {form.origin
                    ? "Trip budget (₹ per person)"
                    : "Visit budget (₹ per person)"}
                </span>
                <input
                  type="number"
                  required
                  min="0"
                  max="1000000"
                  id="planner-budget"
                  value={form.budget}
                  onChange={(e) => edit("budget", +e.target.value)}
                />
              </label>
              <details className="preferences" id="trip-preferences">
                <summary>Trip preferences · optional</summary>
                <div className="advanced">
                  <label>
                    <span>
                      <Sunrise size={17} />
                      Available from
                    </span>
                    <select
                      value={form.arrival}
                      onChange={(e) => edit("arrival", +e.target.value)}
                    >
                      {Array.from({ length: 13 }, (_, i) => i + 8).map((h) => (
                        <option key={h} value={h}>
                          {time(h * 60)} local
                        </option>
                      ))}
                    </select>
                  </label>

                  {form.origin && (
                    <>
                      <label>
                        Journey mode
                        <select
                          value={form.preferred_mode ?? "Auto"}
                          onChange={(e) =>
                            edit("preferred_mode", e.target.value)
                          }
                        >
                          {[
                            "Auto",
                            "Train",
                            "Coach",
                            "Bus / metro",
                            "Cab",
                            "Flight",
                            "Scheduled transit",
                          ].map((m) => (
                            <option key={m}>{m}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Leave starting city at
                        <select
                          value={form.depart_hour ?? 6}
                          onChange={(e) => edit("depart_hour", +e.target.value)}
                        >
                          {Array.from({ length: 24 }, (_, h) => (
                            <option key={h} value={h}>
                              {time(h * 60)} local
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Arrive home by
                        <select
                          value={form.return_hour ?? 22}
                          onChange={(e) => edit("return_hour", +e.target.value)}
                        >
                          {Array.from({ length: 24 }, (_, h) => (
                            <option key={h} value={h}>
                              {time(h * 60)} local
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Meals per day (₹)
                        <input
                          type="number"
                          min={0}
                          max={100000}
                          value={form.meals ?? 500}
                          onChange={(e) => edit("meals", +e.target.value)}
                        />
                      </label>
                      <label>
                        Room per night (₹)
                        <input
                          type="number"
                          min={0}
                          max={100000}
                          value={form.nightly ?? 1500}
                          onChange={(e) => edit("nightly", +e.target.value)}
                        />
                      </label>
                    </>
                  )}
                </div>
                {!!form.skip?.length && (
                  <button
                    type="button"
                    className="add"
                    onClick={() => edit("skip", [])}
                  >
                    Restore {form.skip.length} excluded stops
                  </button>
                )}
                <b>
                  <Compass size={16} /> Interests · choose one or more
                </b>
                <div className="pills">
                  {interests.map((tag) => {
                    const active = selected.includes(tag);
                    return (
                      <button
                        type="button"
                        key={tag}
                        aria-pressed={active}
                        disabled={active && selected.length === 1}
                        onClick={() =>
                          edit(
                            "interests",
                            active
                              ? selected.filter((t) => t !== tag)
                              : [...selected, tag],
                          )
                        }
                      >
                        {active ? "✓ " : ""}
                        {tag}
                      </button>
                    );
                  })}
                </div>
                <b>Must-see stops</b>
                <div className="distance">
                  Optional · Enter your own time and cost estimates. Check the
                  location before visiting.
                </div>
                {personal.map((place, i) => (
                  <div className="personal" key={i}>
                    <label>
                      Place
                      <input
                        required
                        maxLength={100}
                        value={place.name}
                        placeholder="Place or address"
                        onChange={(e) =>
                          changeStop(i, { name: e.target.value })
                        }
                      />
                    </label>
                    <label>
                      Minutes
                      <input
                        required
                        type="number"
                        min={15}
                        max={480}
                        value={place.minutes}
                        onChange={(e) =>
                          changeStop(i, { minutes: +e.target.value })
                        }
                      />
                    </label>
                    <label>
                      Cost (₹)
                      <input
                        required
                        type="number"
                        min={0}
                        max={100000}
                        value={place.allowance}
                        onChange={(e) =>
                          changeStop(i, { allowance: +e.target.value })
                        }
                      />
                    </label>
                    <button
                      type="button"
                      aria-label={"Remove stop " + (i + 1)}
                      onClick={() =>
                        edit(
                          "personal",
                          personal.filter((_, n) => n !== i),
                        )
                      }
                    >
                      <X size={17} />
                    </button>
                  </div>
                ))}
                {personal.length < 5 && (
                  <button
                    className="add"
                    type="button"
                    onClick={() =>
                      edit("personal", [
                        ...personal,
                        { name: "", minutes: 60, allowance: 0 },
                      ])
                    }
                  >
                    ＋ Add a place
                  </button>
                )}
                <details>
                  <summary>Override estimated fares per ride</summary>
                  <div className="fare">
                    <label>
                      Transit per ride (₹)
                      <input
                        type="number"
                        min={0}
                        max={10000}
                        placeholder="Auto"
                        value={form.transit ?? ""}
                        onChange={(e) =>
                          edit(
                            "transit",
                            e.target.value === "" ? undefined : +e.target.value,
                          )
                        }
                      />
                    </label>
                    <label>
                      Taxi per ride (₹)
                      <input
                        type="number"
                        min={0}
                        max={10000}
                        placeholder="Auto"
                        value={form.taxi ?? ""}
                        onChange={(e) =>
                          edit(
                            "taxi",
                            e.target.value === "" ? undefined : +e.target.value,
                          )
                        }
                      />
                    </label>
                  </div>
                </details>
              </details>
              <button className="primary" disabled={!form.city || originSearch}>
                {busy
                  ? "Planning…"
                  : current
                    ? "Refresh itinerary"
                    : "Build itinerary"}{" "}
                <ArrowRight size={18} />
              </button>
            </div>
          </fieldset>
        </form>
        <p className="note">
          {form.origin
            ? "Round-trip estimates include travel, visits, local transfers and reserves of ₹" +
              (form.meals ?? 500) +
              " per day for meals and ₹" +
              (form.nightly ?? 1500) +
              " per night for lodging."
            : "Local planning covers sightseeing and rides between stops. Add your city to include the journey, food and lodging."}{" "}
          Choose 1–7 days. Times are local.
        </p>
        {budgetError && (
          <section className="budgetHelp" aria-label="Budget comparison">
            <h3 role="alert">
              {budgetError.code === "travel_budget"
                ? "Budget too low for these trip costs"
                : "No visits fit these settings"}
            </h3>
            <p>
              {currency(form.budget)} budget per person. These cost estimates
              cover transport, lodging and meals. Ticket availability must be
              checked separately.
            </p>
            {budgetError.costs.map((cost) => (
              <div key={cost.mode} className="budgetMode">
                <div>
                  <strong>{cost.mode}</strong>
                  <small>
                    {duration(cost.minutes)} outbound ·{" "}
                    {currency(cost.round_trip)} return travel
                  </small>
                </div>
                <div>
                  <strong>{currency(cost.reserve)}</strong>
                  <small>
                    {cost.reserve >= form.budget
                      ? cost.reserve === form.budget
                        ? "No budget left for visits"
                        : currency(cost.reserve - form.budget) +
                          " over budget before visits"
                      : currency(form.budget - cost.reserve) +
                        " left for visits"}
                  </small>
                </div>
                <small>
                  Stay {currency(cost.stay)} · Meals {currency(cost.meals)}
                </small>
              </div>
            ))}
            <button
              className="primary"
              onClick={() => {
                const budget =
                  planner.current?.querySelector<HTMLInputElement>(
                    "#planner-budget",
                  );
                budget?.focus();
                budget?.select();
              }}
            >
              Edit trip budget
            </button>
            <button
              className="maplink"
              onClick={() => {
                const prefs =
                  planner.current?.querySelector<HTMLDetailsElement>(
                    "#trip-preferences",
                  );
                if (prefs) {
                  prefs.open = true;
                  prefs.querySelector("summary")?.focus();
                }
              }}
            >
              Adjust lodging and meals
            </button>
          </section>
        )}
        {error && <p role="alert">{error}</p>}
        {busy && (
          <div className="planLoading" role="status" aria-live="polite">
            <div className="travelLoader" aria-hidden="true">
              <TrainFront className="loaderTrain" size={42} />
              <Plane className="loaderPlane" size={34} />
            </div>
            <h3>
              {current
                ? "Rebuilding your itinerary"
                : "Building your itinerary"}
            </h3>
            <p>
              Checking sights, travel windows and route options. This can take a
              moment.
            </p>
          </div>
        )}
      </dialog>
      {current && (
        <section className="wrap panel result" id="route" aria-live="polite">
          <button
            className="primary revise"
            disabled={busy}
            onClick={() => {
              if (current) setForm(current.brief);
              setPreview(null);
              setError("");
              focusPlanner();
            }}
          >
            Edit or refresh trip
          </button>
          <small>ITINERARY / REVISION {current.revision}</small>
          <h2>
            {current.brief.city} in {current.brief.days}{" "}
            {current.brief.days === 1 ? "day" : "days"}
          </h2>
          {current.options?.length ? (
            <Options
              routes={current.options}
              index={chosen}
              onPick={(i) => {
                if (!busy) {
                  setPreview(i);
                  setError("");
                }
              }}
            />
          ) : null}
          {route && (
            <div className="choice">
              <div>
                <b>{route.profile}</b> ·{" "}
                {route.matched.length
                  ? route.matched.join(", ")
                  : "No matching interest"}
                {current.brief.interests?.some(
                  (t) => !route.matched.includes(t),
                ) && (
                  <div className="distance">
                    Missing from this route ·{" "}
                    {current.brief.interests
                      .filter((t) => !route.matched.includes(t))
                      .join(", ")}
                  </div>
                )}
              </div>
              {chosen === current.selected ? (
                <b>✓ Saved</b>
              ) : (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={saveChoice}
                >
                  {busy ? "Saving…" : "Choose this route"}
                </button>
              )}
            </div>
          )}
          {error && !planner.current?.open && <p role="alert">{error}</p>}
          <div className="budgetSummary">
            <div>
              <span>Estimated per person</span>
              <strong>{currency(total)}</strong>
            </div>
            <div>
              <span>Budget left</span>
              <strong>{currency(current.brief.budget - total)}</strong>
            </div>
            <progress
              aria-label="Estimated spending against budget"
              max={Math.max(1, current.brief.budget)}
              value={total}
            />
            <span>
              {(route ?? current.schedule).stops.length}{" "}
              {(route ?? current.schedule).stops.length === 1
                ? "visit"
                : "visits"}{" "}
              · {currency(current.brief.budget)} budget
            </span>
          </div>
          {route?.journey && (
            <JourneySummary
              route={route}
              budget={current.brief.budget}
              change={(mode) => revise({ preferred_mode: mode })}
            />
          )}
          {route && (route.journey?.nights ?? current.brief.days - 1) > 0 && (
            <Stays
              route={route}
              city={current.brief.city}
              start={route.journey?.arrive.slice(0, 10) ?? current.brief.start}
              end={
                route.journey?.return_depart.slice(0, 10) ??
                dayDate(current.brief.start, current.brief.days - 1)
              }
              nights={route.journey?.nights ?? current.brief.days - 1}
            />
          )}
          <Converter
            key={current.id + current.brief.city}
            country={current.brief.country}
            total={total}
          />
          <p className="note">
            Daily estimates cover visits and transfers between stops. Check
            venue hours and holiday closures before leaving. Refreshing rebuilds
            the options using available forecasts and travel data.
          </p>
          {current.brief.days > 1 && (
            <div className="daylinks">
              {Array.from({ length: current.brief.days }, (_, i) => (
                <a key={i} href={"#day-" + i}>
                  Day {i + 1}
                </a>
              ))}
            </div>
          )}
          {Array.from({ length: current.brief.days }, (_, i) => {
            const date = dayDate(current.brief.start, i);
            const stops = (route ?? current.schedule).stops.filter(
              (p) => p.day === i,
            );
            const dayPlan = journeyEvents(
              route?.journey,
              date,
              current.brief.start,
              dayDate(current.brief.start, current.brief.days - 1),
            );
            const areas = Array.from(
              new Set(stops.map((s) => s.area).filter(Boolean)),
            );
            const visits = stops.reduce((n, s) => n + s.end - s.start, 0);
            const transit = stops.reduce(
              (n, s) => n + (s.leg?.minutes ?? 0),
              0,
            );
            const spend = stops.reduce(
              (n, s) => n + s.allowance + (s.leg?.cost ?? 0),
              0,
            );
            return (
              <section key={date} id={"day-" + i} className="tripday">
                <div className="dayhead">
                  <small>
                    Day {i + 1} ·{" "}
                    {new Date(date + "T12:00:00").toLocaleDateString("en-GB", {
                      weekday: "long",
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </small>
                  <h3>
                    {dayPlan.title ||
                      areas.join(" / ") ||
                      stops[0]?.name ||
                      "Free day"}
                  </h3>
                  {dayPlan.title && stops.length > 0 && (
                    <p>{areas.join(" / ") || stops[0]?.name}</p>
                  )}
                  {stops.length > 0 && (
                    <p>
                      {stops.length} {stops.length === 1 ? "visit" : "visits"} ·{" "}
                      {duration(visits)} exploring{" "}
                      {transit > 0 && <> · {duration(transit)} in transit</>} ·{" "}
                      {currency(spend)} est.
                    </p>
                  )}
                </div>
                {current.forecast.rain?.[date] != null && (
                  <p>
                    Rain probability {current.forecast.rain[date]}% ·{" "}
                    {current.forecast.rain[date] >= 60
                      ? "Pack a rain layer and keep outdoor plans flexible."
                      : "Check the hourly forecast before heading out."}
                  </p>
                )}
                <DayTravel events={dayPlan.before} />
                {stops.length
                  ? stops.map((s, i) => (
                      <div key={s.id}>
                        {i > 0 && (
                          <Transfer
                            from={stops[i - 1]}
                            to={s}
                            city={current.brief.city}
                          />
                        )}
                        {s.lunch != null && (
                          <div className="meal">
                            {time(s.lunch)} – {time(s.lunch + 45)} · Lunch near{" "}
                            {s.name}{" "}
                            <a
                              target="_blank"
                              rel="noreferrer"
                              href={
                                "https://www.google.com/maps/search/?api=1&query=" +
                                encodeURIComponent(
                                  "restaurants near " +
                                    s.name +
                                    ", " +
                                    current.brief.city,
                                )
                              }
                            >
                              Find food nearby ↗
                            </a>
                          </div>
                        )}
                        <div className="stop">
                          <time>
                            {time(s.start)}–{time(s.end)}
                            <b className="duration">
                              {duration(s.end - s.start)}
                            </b>
                          </time>
                          <strong>
                            {s.required && "★ "}
                            {s.source ? (
                              <a
                                href={s.source}
                                target="_blank"
                                rel="noreferrer"
                              >
                                {s.name} ↗
                              </a>
                            ) : (
                              s.name
                            )}
                            <div className="tip">
                              {stopTip(s, current.forecast.rain?.[date])}
                            </div>
                            {s.visit_hours && s.hours_source && (
                              <div>
                                <a
                                  className="maplink"
                                  href={s.hours_source}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Published hours {time(s.visit_hours[0])}–
                                  {time(s.visit_hours[1])} ↗
                                </a>
                              </div>
                            )}
                            <a
                              className="maplink"
                              target="_blank"
                              rel="noreferrer"
                              href={
                                "https://www.google.com/maps/search/?api=1&query=" +
                                encodeURIComponent(
                                  s.name + ", " + current.brief.city,
                                )
                              }
                            >
                              View on map ↗
                            </a>
                            {!s.required && (
                              <button
                                className="maplink"
                                disabled={busy}
                                onClick={() =>
                                  revise({
                                    skip: [...(current.brief.skip ?? []), s.id],
                                  })
                                }
                              >
                                Replace stop
                              </button>
                            )}
                            {s.km != null && (
                              <div className="distance">
                                {s.km} km from centre
                              </div>
                            )}
                          </strong>
                          <span>{currency(s.allowance)}</span>
                        </div>
                      </div>
                    ))
                  : !dayPlan.title && (
                      <p>
                        Free time. No additional stop fits the catalog, opening
                        hours and budget.
                      </p>
                    )}
                <DayTravel events={dayPlan.after} />
              </section>
            );
          })}
          {chosen === (current.selected ?? 0) && current.changes.length > 0 && (
            <>
              <h3>What changed</h3>
              <ul>
                {current.changes.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </>
          )}
          <details>
            <summary>Agent activity and sources</summary>
            <ol>
              {current.trace.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ol>
            <a href={current.source} target="_blank" rel="noreferrer">
              Destination reference ↗
            </a>
            <p>
              {current.forecast.status}
              {current.forecast.retrieved && (
                <>
                  {" "}
                  · <a href="https://open-meteo.com/">Open-Meteo</a> ·{" "}
                  {new Date(current.forecast.retrieved).toLocaleString()}
                </>
              )}
            </p>
          </details>
          <p className="note">
            ★ marks your own stops. Visits end by 18:00. Transfers use estimated
            times and fares. Open each leg to verify directions and
            availability. Check venue opening hours, admission prices and travel
            times before departure.
          </p>
        </section>
      )}
      <section className="wrap panel" id="plans">
        <h2>My trips</h2>
        <p>Trips are saved in this browser for seven days.</p>
        {trips.map((t) => (
          <button
            className="simple"
            key={t.id}
            disabled={busy}
            onClick={() => {
              setPreview(null);
              setCurrent(t);
              setForm(t.brief);
              setError("");
              requestAnimationFrame(() =>
                document.getElementById("route")?.scrollIntoView(),
              );
            }}
          >
            {t.brief.city} · {t.brief.start} · v{t.revision}
          </button>
        ))}
        {current && (
          <button
            className="simple"
            disabled={busy}
            onClick={() => {
              setCurrent(null);
              setPreview(null);
              setForm((f) => ({ ...f, personal: [] }));
              setRequest("");
              setError("");
              focusPlanner(true);
            }}
          >
            ＋ Start another trip
          </button>
        )}
      </section>
      <Credits />
    </main>
  );
}
