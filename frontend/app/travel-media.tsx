"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight, Compass, Hotel, Plane, RefreshCcw } from "lucide-react";
import photos from "./photos.json";

export function PlanningScene({
  revision,
  flight,
}: {
  revision: boolean;
  flight: boolean;
}) {
  return (
    <div
      className="planLoading travelSceneLoader"
      role="status"
      aria-live="polite"
    >
      <div
        className={"travelScene" + (flight ? " flightFocus" : "")}
        aria-hidden="true"
      >
        <div className="sceneSun" />
        <div className="sceneCloud cloudLeft" />
        <div className="sceneCloud cloudRight" />
        <div className="sceneMountain mountainBack" />
        <div className="sceneMountain mountainFront" />
        <div className="scenePlane">
          <i />
          <b />
          <span />
        </div>
        <div className="sceneField" />
        <div className="sceneTrees" />
        <div className="sceneRail" />
        <div className="sceneTrain">
          <div className="engine">
            <i />
            <b />
            <span />
            <em />
          </div>
          <div className="carriage">
            <i />
            <b />
            <em />
          </div>
          <div className="carriage secondCarriage">
            <i />
            <b />
            <em />
          </div>
        </div>
      </div>
      <div className="travelSceneCopy">
        <small>
          <Compass size={15} /> Waymark trip planner
        </small>
        <h3>
          {revision ? "Reworking your route" : "Your trip is taking shape"}
        </h3>
        <p>
          Finding places and fitting visits, meals and transfers into your days.
        </p>
      </div>
    </div>
  );
}

type Photo = {
  url: string;
  artist: string;
  license: string;
  license_url?: string | null;
  source: string;
};
const featured = ["Srinagar", "Kochi", "Kolkata", "Jaipur"];

export function TripCover({
  id,
  city,
  days,
  revision,
}: {
  id: string;
  city: string;
  days: number;
  revision: number;
}) {
  const fallback = photos[featured.indexOf(city.split(",")[0])];
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (fallback) return;
    const abort = new AbortController();
    fetch("/v1/trips/" + id + "/photo", {
      signal: abort.signal,
      cache: "no-store",
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.photo) setPhoto(data.photo);
      })
      .catch(() => {});
    return () => abort.abort();
  }, [id, fallback]);
  const url = failed ? null : (photo?.url ?? fallback?.image);
  const credit = photo?.artist ?? fallback?.credit;
  const source = photo?.source ?? fallback?.source;
  const license =
    photo?.license ?? (fallback ? "CC BY-SA " + fallback.license : null);
  return (
    <div className="tripCover">
      {url && (
        <img
          src={url}
          alt=""
          onError={() => setFailed(true)}
          referrerPolicy="no-referrer"
        />
      )}
      <div className="tripCoverCopy">
        <small>
          <Compass size={15} /> Itinerary / revision {revision}
        </small>
        <h2>
          {city} in {days} {days === 1 ? "day" : "days"}
        </h2>
      </div>
      {url && source && (
        <a
          className="coverCredit"
          href={source}
          target="_blank"
          rel="noreferrer"
        >
          {credit || "Photo source"} · {license} ↗
        </a>
      )}
    </div>
  );
}

type Quote = {
  name: string;
  amount: string;
  currency: string;
  details: string;
  expires?: string | null;
};
type QuoteResult = {
  status: string;
  offers: Quote[];
  live: boolean;
  checked?: string;
};
export function PriceCheck({
  id,
  revision,
  index,
  kind,
  enabled,
}: {
  id: string;
  revision: number;
  index: number;
  kind: "flights" | "stays";
  enabled: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<QuoteResult | null>(null);
  if (!enabled) return null;
  async function check() {
    setBusy(true);
    setResult(null);
    try {
      const response = await fetch("/v1/trips/" + id + "/quotes", {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-waymark": "1" },
        body: JSON.stringify({ kind, index, revision }),
        cache: "no-store",
      });
      if (!response.ok) throw new Error("request");
      setResult(await response.json());
    } catch {
      setResult({ status: "unavailable", offers: [], live: false });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="priceCheck">
      <button type="button" onClick={check} disabled={busy}>
        {busy ? (
          <RefreshCcw className="quoteSpin" size={16} />
        ) : kind === "flights" ? (
          <Plane size={16} />
        ) : (
          <Hotel size={16} />
        )}
        {busy
          ? "Checking availability…"
          : kind === "flights"
            ? "Check dated flight offers"
            : "Check dated room offers"}
      </button>
      <div aria-live="polite">
        {result?.status === "ok" && (
          <>
            <p>
              {result.live
                ? "Duffel offers · subject to availability and price changes"
                : "Duffel sandbox · simulated prices"}
              {result.checked
                ? " · " + new Date(result.checked).toLocaleTimeString()
                : ""}
            </p>
            {result.offers.map((offer, i) => (
              <article key={offer.name + i}>
                <div>
                  <strong>{offer.name}</strong>
                  {offer.details && <small>{offer.details}</small>}
                </div>
                <div>
                  <strong>
                    {new Intl.NumberFormat("en", {
                      style: "currency",
                      currency: offer.currency,
                    }).format(Number(offer.amount))}
                  </strong>
                  {offer.expires && (
                    <small>
                      Expires {new Date(offer.expires).toLocaleTimeString()}
                    </small>
                  )}
                </div>
              </article>
            ))}
            <p>
              Amounts are provider totals for one adult. Your itinerary budget
              still uses your original planning allowances.
            </p>
          </>
        )}
        {result && result.status !== "ok" && (
          <p>
            {result.status === "no_results"
              ? "No offers matched these dates and area. Try the booking links."
              : result.status === "daily_limit"
                ? "Today’s lookup limit was reached. Try the booking links."
                : "Price lookup is unavailable. Use the booking links to confirm current prices."}
          </p>
        )}
      </div>
    </div>
  );
}
