import { useEffect, useState } from "react";
import codes from "./currencies.json";
import { ArrowUpRight, RefreshCw } from "lucide-react";

export type Personal = { name: string; minutes: number; allowance: number };
type Leg = {
  mode: "walking" | "transit" | "driving";
  minutes: number;
  cost: number;
  km: number | null;
  break: number;
};
export type Stop = {
  description?: string;
  description_source?: string;
  guide?: boolean;
  food?: {
    name: string;
    coords: number[];
    source: string;
    km: number;
    guide?: boolean;
  }[];
  rides?: Pick<Leg, "mode" | "minutes" | "cost">[];
  area?: string;
  tip?: string;
  visit_hours?: [number, number] | null;
  hours_source?: string;
  tags?: string[];
  lunch?: number | null;
  source?: string;
  km?: number;
  id: string;
  name: string;
  day: number;
  start: number;
  end: number;
  allowance: number;
  interest: string;
  required?: boolean;
  leg?: Leg;
  coords?: number[];
};
export type Route = {
  journey?: import("./journey").Journey;
  connections?: import("./journey").Journey[];
  base?: {
    near: string;
    area?: string;
    average_km: number;
    legs: number;
  } | null;
  profile: string;
  reason: string;
  stops: Stop[];
  total: number;
  transport: number;
  travel_minutes: number;
  matched: string[];
};
type Quote = { rate: number; as_of: string; provider: string };
export const inr = (n: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n);
export const interests = [
  "Heritage",
  "Museums",
  "Outdoors",
  "Gardens",
  "Waterfront",
  "Architecture",
  "Spiritual",
  "Wildlife",
];

export function Converter({
  country,
  total,
}: {
  country?: string;
  total: number;
}) {
  const initial = codes[country as keyof typeof codes] || "INR";
  const [code, setCode] = useState(initial);
  const [quote, setQuote] = useState<Quote>();
  const [failed, setFailed] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [amount, setAmount] = useState("");
  useEffect(() => {
    if (code === "INR") return;
    const abort = new AbortController();
    async function load() {
      try {
        const response = await fetch("/v1/rates/" + code, {
          headers: { "x-waymark": "1" },
          cache: "no-store",
          signal: abort.signal,
        });
        if (!response.ok) throw Error();
        const result = await response.json();
        if (!abort.signal.aborted) {
          setQuote(result);
          setFailed(false);
        }
      } catch {
        if (!abort.signal.aborted) {
          setQuote(undefined);
          setFailed(true);
        }
      }
    }
    load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, 60000);
    return () => {
      abort.abort();
      clearInterval(timer);
    };
  }, [code, refresh]);
  const convert = (n: number) =>
    new Intl.NumberFormat("en", { style: "currency", currency: code }).format(
      n * (quote?.rate ?? 1),
    );
  return (
    <div className="convert">
      <label>
        Show costs in
        <select
          value={code}
          onChange={(e) => {
            setAmount("");
            setCode(e.target.value);
            setQuote(undefined);
            setFailed(false);
          }}
        >
          {Array.from(new Set(Object.values(codes)))
            .sort()
            .map((c) => (
              <option key={c}>{c}</option>
            ))}
        </select>
      </label>
      {code !== "INR" && (
        <>
          <div>
            {quote ? (
              <>
                <strong>
                  {inr(total)} ≈ {convert(total)}
                </strong>
                <div>
                  1 INR ≈ {quote.rate} {code} ·{" "}
                  {quote.provider === "Frankfurter"
                    ? "Frankfurter reference"
                    : "Twelve Data quote"}{" "}
                  · {quote.as_of}
                </div>
              </>
            ) : failed ? (
              "Conversion unavailable. Amounts shown in INR."
            ) : (
              "Checking rate…"
            )}
          </div>
          <button
            aria-label="Refresh exchange rate"
            onClick={() => setRefresh((n) => n + 1)}
          >
            <RefreshCw size={18} />
          </button>
          {quote && (
            <label className="calc">
              Convert any amount in {code}
              <input
                type="number"
                min="0"
                value={amount}
                placeholder="Local price"
                onChange={(e) => setAmount(e.target.value)}
              />
              {amount && +amount >= 0 && <b>≈ {inr(+amount / quote.rate)}</b>}
            </label>
          )}
        </>
      )}
    </div>
  );
}

export function mapPlace(place: { name: string; area?: string }, city: string) {
  return [
    ...new Set(
      [
        place.name.replaceAll("|", " "),
        place.area?.replaceAll("|", " "),
        city.replaceAll("|", " "),
      ].filter(Boolean),
    ),
  ].join(", ");
}

export function Transfer({
  from,
  to,
  city,
}: {
  from: Stop;
  to: Stop;
  city: string;
}) {
  const leg = to.leg;
  if (!leg) return null;
  const location = (p: Stop) => mapPlace(p, city);
  const link =
    "https://www.google.com/maps/dir/?" +
    new URLSearchParams({
      api: "1",
      origin: location(from),
      destination: location(to),
      travelmode: leg.mode,
    });
  return (
    <div className="rideOptions">
      <a className="leg" target="_blank" rel="noreferrer" href={link}>
        {
          { walking: "Walk", driving: "Taxi", transit: "Public transport" }[
            leg.mode
          ]
        }{" "}
        · {leg.minutes} min
        {leg.km != null
          ? " · " + leg.km + " km straight-line"
          : " · distance unknown"}
        {leg.break ? " + " + leg.break + " min break" : ""}{" "}
        <ArrowUpRight size={15} />
      </a>
      {to.rides
        ?.filter((r) => r.mode !== leg.mode)
        .map((r) => (
          <a
            key={r.mode}
            target="_blank"
            rel="noreferrer"
            href={link.replace(
              "travelmode=" + leg.mode,
              "travelmode=" + r.mode,
            )}
          >
            {{ walking: "Walk", transit: "Transit", driving: "Cab" }[r.mode]} ·{" "}
            {r.minutes} min ↗
          </a>
        ))}
    </div>
  );
}

export function Options({
  routes,
  index,
  onPick,
}: {
  routes: Route[];
  index: number;
  onPick: (n: number) => void;
}) {
  return (
    <>
      <h3>Compare routes</h3>
      <div className="routes">
        {routes.map((route, n) => (
          <button
            key={route.profile}
            aria-pressed={index === n}
            onClick={() => onPick(n)}
          >
            <b>
              {n === 0 ? "Recommended · " : ""}
              {route.profile}
            </b>
            <strong>{inr(route.total)}</strong>
            {route.journey && (
              <span>
                {route.journey.mode} ·{" "}
                {inr(
                  route.journey.fare +
                    (route.journey.return_fare ?? route.journey.fare),
                )}{" "}
                round trip
              </span>
            )}
            <span>
              {route.stops.length} stops · {route.travel_minutes} min local
              travel
            </span>
            <span>
              {Array.from(
                new Set(
                  route.stops.flatMap((stop) =>
                    stop.leg
                      ? [
                          {
                            walking: "Walk",
                            driving: "Taxi",
                            transit: "Transit",
                          }[stop.leg.mode],
                        ]
                      : [],
                  ),
                ),
              ).join(" + ") || "No transfers"}
            </span>
            <span>{route.reason}</span>
          </button>
        ))}
      </div>
      {routes.length < 4 && (
        <p className="note">
          Showing the distinct routes that fit your constraints.
        </p>
      )}
    </>
  );
}
