import { inr, type Route, type Stop } from "./routes";
type TransitQuote = {
  lines: string[];
  price: number | null;
  checked: string;
  km?: number;
  minutes?: number;
};
type Connection = {
  return_minutes?: number;
  return_fare?: number;
  return_quote?: TransitQuote | null;
  mode: string;
  minutes: number;
  fare: number;
  reserve: number;
  quote?: TransitQuote | null;
};
export type Journey = Connection & {
  km: number;
  from: string;
  to: string;
  leave: string;
  arrive: string;
  return_depart: string;
  return_arrive: string;
  meals: number;
  stay: number;
  india: boolean;
};

export const duration = (minutes: number) =>
  [
    minutes >= 60 ? Math.floor(minutes / 60) + "h" : "",
    minutes % 60 ? (minutes % 60) + "m" : "",
  ]
    .filter(Boolean)
    .join(" ");
function local(stamp: string) {
  const [date, time] = stamp.split("T");
  return (
    new Date(date + "T12:00:00Z").toLocaleDateString("en-GB", {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    }) +
    " · " +
    time.slice(0, 5)
  );
}
export function JourneySummary({
  route,
  budget,
  change,
}: {
  route: Route;
  budget: number;
  change: (mode: string) => void;
}) {
  const j = route.journey;
  if (!j) return null;
  const links = new URLSearchParams({
    api: "1",
    origin: j.from,
    destination: j.to,
    travelmode: j.mode === "Cab" ? "driving" : "transit",
  });
  return (
    <div className="journey">
      <small>Suggested round trip · {j.km} km straight-line each way</small>
      <h3>
        {j.mode} · {duration(j.minutes)} out ·{" "}
        {duration(j.return_minutes ?? j.minutes)} back
      </h3>
      <div className="roundtrip">
        {[
          [j.from, j.leave, j.to, j.arrive],
          [j.to, j.return_depart, j.from, j.return_arrive],
        ].map(([from, start, to, end]) => (
          <div key={start}>
            <div>
              {from}
              <b>{local(start)}</b>
            </div>
            <span>→</span>
            <div>
              {to}
              <b>{local(end)}</b>
            </div>
          </div>
        ))}
      </div>
      <p>
        Local times. Planning windows assume a 06:00 departure and a return by
        22:00. Check available departures before booking.
      </p>
      {j.mode === "Flight" ? (
        <a
          href="https://www.google.com/travel/flights"
          target="_blank"
          rel="noreferrer"
        >
          Check flights ↗
        </a>
      ) : (
        <a
          target="_blank"
          rel="noreferrer"
          href={"https://www.google.com/maps/dir/?" + links}
        >
          Check route and departures ↗
        </a>
      )}
      <div className="money">
        {[
          ["Round trip", j.fare + (j.return_fare ?? j.fare)],
          ["Stays", j.stay],
          ["Meals", j.meals],
          ["Local rides", route.transport],
          ["Visits", route.total - j.reserve - route.transport],
        ].map(([title, amount]) => (
          <span key={title}>
            {title}
            <b>{inr(Number(amount))}</b>
          </span>
        ))}
      </div>
      <h3>Compare return tickets</h3>
      <p>
        Planning estimates per person. Check service availability for your
        dates.
      </p>
      {route.connections?.map((c) => (
        <div className="connection" key={c.mode}>
          <b>
            {c.mode} {c.mode === j.mode && "· Selected"}
          </b>
          <span>
            {inr(c.fare)} out + {inr(c.return_fare ?? c.fare)} back
          </span>
          <a
            target="_blank"
            rel="noreferrer"
            href={
              c.mode === "Flight"
                ? "https://www.google.com/travel/flights"
                : j.india && c.mode === "Train"
                  ? "https://www.irctc.co.in/nget/train-search"
                  : j.india && c.mode === "Coach"
                    ? "https://www.redbus.in/"
                    : "https://www.google.com/maps/dir/?" +
                      new URLSearchParams({
                        ...Object.fromEntries(links),
                        travelmode: c.mode === "Cab" ? "driving" : "transit",
                      })
            }
          >
            Check departures ↗
          </a>
          <span>
            {duration(c.minutes)} out ·{" "}
            {duration(c.return_minutes ?? c.minutes)} back ·{" "}
            {inr(c.fare + (c.return_fare ?? c.fare))} round trip
          </span>
          {c.mode !== j.mode && (
            <button
              disabled={c.reserve >= budget}
              onClick={() => change(c.mode)}
            >
              {c.reserve >= budget ? "Over budget" : "Try this mode"}
            </button>
          )}
          {c.quote && (
            <p>
              Google Routes outbound · {c.quote.lines.join(" → ")} ·{" "}
              {c.quote.km != null && c.quote.minutes != null && (
                <>
                  {c.quote.km} km · {duration(c.quote.minutes)} ·{" "}
                </>
              )}
              {c.quote.price === null
                ? "Fare estimated"
                : "Reported fare " + inr(c.quote.price)}{" "}
              · {c.quote.checked}.{" "}
              {c.return_quote ? (
                <>
                  Google Routes return · {c.return_quote.lines.join(" → ")} ·{" "}
                  {c.return_quote.price == null
                    ? "Fare estimated"
                    : "Reported fare " + inr(c.return_quote.price)}{" "}
                  · {c.return_quote.checked}
                </>
              ) : (
                "Return timetable unavailable. Return uses the outbound estimate."
              )}
            </p>
          )}
        </div>
      ))}
      <details>
        <summary>How travel estimates work</summary>
        <p>
          These scenarios estimate time and spending. Routes, direct services,
          traffic, availability and final fares may differ. Ground distance uses
          1.25 × straight-line distance. Times include transfer buffers.
        </p>
        <p>
          Indian benchmarks ·{" "}
          <a
            href="https://nfr.indianrailways.gov.in/railwayboard/uploads/directorate/stat_econ/2025/IR%20Year%20Book%202023-24-English.pdf"
            target="_blank"
            rel="noreferrer"
          >
            Rail
          </a>{" "}
          ·{" "}
          <a
            href="https://www.goindigo.in/press-releases/indigo-reported-its-fourth-quarter-and-fiscal-year-2025-results.html"
            target="_blank"
            rel="noreferrer"
          >
            Air
          </a>{" "}
          ·{" "}
          <a
            href="https://transport.delhi.gov.in/sites/default/files/Transport/circulars-orders/output.pdf"
            target="_blank"
            rel="noreferrer"
          >
            Delhi cab
          </a>
          . Bus rates, minimums and extra costs are planning assumptions.
        </p>
        {!j.india && (
          <p>
            International estimates use an illustrative 1.5× multiplier on
            Indian transport assumptions. Check local prices before relying on
            this budget.
          </p>
        )}
      </details>
    </div>
  );
}

const tips: Record<string, string> = {
  hawa: "Start with the street-facing façade, then allow time to find the visitor entrance and explore the upper windows.",
  amber:
    "Allow extra time for the uphill approach. Pick a meeting point near the entrance before exploring the courtyards.",
  albert:
    "Choose two or three collections to focus on before walking through the galleries.",
  dal: "Walk the shoreline first. Confirm the duration and full price before adding a boat ride.",
  nets: "Leave time to explore the Fort Kochi waterfront on foot. Ask before photographing people at work.",
  howrah:
    "Choose a riverbank viewpoint for the bridge and leave extra time for pedestrian traffic.",
  palace:
    "Allow time for the ticket queue and choose the palace galleries you most want to see.",
  Museums:
    "Check the weekly closing day and last entry. Pick your priority galleries before you arrive.",
  Heritage:
    "Check whether the interior requires a separate ticket. Leave time to explore the surrounding streets.",
  Outdoors:
    "Check the weather and choose an accessible entrance before heading out.",
  Personal: "Confirm your exact meeting point and reservation time.",
};
export function stopTip(s: Stop, rain?: number) {
  if (s.required) return tips.Personal;
  if (s.interest === "Outdoors" && rain != null && rain >= 60)
    return "Rain is likely. Keep an indoor alternative nearby and check the forecast before leaving.";
  if (s.tags?.includes("Spiritual"))
    return "Check visitor hours, dress requirements and photography rules before entering.";
  return s.tip || tips[s.id] || tips[s.interest];
}

export function Stays({
  route,
  city,
  start,
  end,
  nights,
}: {
  route: Route;
  city: string;
  start: string;
  end: string;
  nights: number;
}) {
  const base = route.base;
  const near = base?.near ?? route.stops[0]?.name ?? city;
  const search = new URLSearchParams({
    ss: near + ", " + city,
    checkin: start,
    checkout: end,
    group_adults: "1",
    no_rooms: "1",
    selected_currency: "INR",
  });
  const kolkata =
    route.stops.some((s) =>
      [
        "victoria",
        "howrah",
        "indian",
        "science",
        "maidan",
        "kumartuli",
        "zoo",
        "kalighat",
        "princep",
        "newmarket",
      ].includes(s.id),
    ) && city.split(",")[0] === "Kolkata";
  return (
    <section className="stayPanel">
      <small>
        Where to stay · {start} – {end}
      </small>
      <h3>Near {near}</h3>
      {base && (
        <p>
          Among your first and last stops, this location has the shortest
          average straight-line distance to the daily endpoints we could locate
          ({base.average_km} km across {base.legs} points).
        </p>
      )}
      <p>
        {route.journey ? (
          <>
            {inr(route.journey.stay / nights)} per night reserved ·{" "}
            {inr(route.journey.stay)} for {nights} nights.{" "}
          </>
        ) : (
          "Local plans exclude lodging. "
        )}
        Check actual room prices, taxes and availability for your dates.
      </p>
      <a
        href={"https://www.booking.com/searchresults.html?" + search}
        target="_blank"
        rel="noreferrer"
      >
        Compare nearby hotels ↗
      </a>
      {kolkata && (
        <div className="hotels">
          <a
            href={
              "https://www.booking.com/hotel/in/ywca-gallway-guest-house.html?checkin=" +
              start +
              "&checkout=" +
              end
            }
            target="_blank"
            rel="noreferrer"
          >
            YWCA Gallway Guest House ↗
            <small>Central guest house · check room policies</small>
          </a>
          <a
            href="https://www.theparkhotels.com/kolkata/"
            target="_blank"
            rel="noreferrer"
          >
            THE Park Kolkata ↗
            <small>Park Street · for central sightseeing</small>
          </a>
          <a
            href="https://www.marriott.com/en-us/hotels/ccufi-fairfield-kolkata/overview/"
            target="_blank"
            rel="noreferrer"
          >
            Fairfield by Marriott Kolkata ↗
            <small>New Town · for Eco Park visits</small>
          </a>
        </div>
      )}
    </section>
  );
}
