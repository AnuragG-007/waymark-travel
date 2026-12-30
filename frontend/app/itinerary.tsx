"use client";

import {
  ArrowUpRight,
  CalendarDays,
  Clock3,
  CloudRain,
  Compass,
  Footprints,
  MapPinned,
  Utensils,
  Wallet,
} from "lucide-react";
import {
  DayTravel,
  journeyEvents,
  duration,
  stopTip,
  type Journey,
} from "./journey";
import { inr, mapPlace, Transfer, type Stop } from "./routes";

const formatDate = (date: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options }).format(
    new Date(date + "T12:00:00Z"),
  );

function dateAt(start: string, offset: number) {
  const date = new Date(start + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

const clock = (minutes: number) =>
  String(Math.floor(minutes / 60)).padStart(2, "0") +
  ":" +
  String(minutes % 60).padStart(2, "0");
const location = (stop: Stop, city: string) => mapPlace(stop, city);

function MapLinks({ stops, city }: { stops: Stop[]; city: string }) {
  if (stops.length < 2) return null;
  // Mobile Maps URLs accept up to three waypoints. Split longer days at a shared stop.
  const segments =
    stops.length > 5 ? [stops.slice(0, 5), stops.slice(4)] : [stops];
  return (
    <div className="dayMapLinks">
      {segments.map((segment, index) => {
        const params = new URLSearchParams({
          api: "1",
          origin: location(segment[0], city),
          destination: location(segment[segment.length - 1], city),
        });
        if (segment.length > 2)
          params.set(
            "waypoints",
            segment
              .slice(1, -1)
              .map((s) => location(s, city))
              .join("|"),
          );
        return (
          <a
            key={segment[0].id}
            href={"https://www.google.com/maps/dir/?" + params}
            target="_blank"
            rel="noreferrer"
          >
            <MapPinned size={17} />{" "}
            {segments.length === 1 ? "Map this day" : "Map part " + (index + 1)}{" "}
            <ArrowUpRight size={14} />
          </a>
        );
      })}
    </div>
  );
}

function DayStrip({ stops }: { stops: Stop[] }) {
  const start = Math.min(540, stops[0].start),
    end = Math.max(1080, stops.at(-1)!.end);
  const span = end - start;
  return (
    <div className="dayStrip" aria-hidden="true">
      <div className="dayTrack">
        {stops.map((s) => (
          <div
            key={s.id}
            className="visitBlock"
            style={{
              left: (100 * (s.start - start)) / span + "%",
              width: (100 * (s.end - s.start)) / span + "%",
            }}
          />
        ))}
      </div>
      <div className="dayTicks">
        <span>{clock(start)}</span>
        <span>{clock(Math.round((start + end) / 2))}</span>
        <span>{clock(end)}</span>
      </div>
    </div>
  );
}

function StopCard({
  stop,
  number,
  city,
  rain,
  busy,
  replace,
}: {
  stop: Stop;
  number: number;
  city: string;
  rain?: number;
  busy: boolean;
  replace: (id: string) => void;
}) {
  const food =
    "https://www.google.com/maps/search/?api=1&query=" +
    encodeURIComponent("restaurants near " + stop.name + ", " + city);
  return (
    <>
      {stop.lunch != null && (
        <div className="timelineMeal">
          <Utensils size={17} />
          <span>
            {clock(stop.lunch)} · Lunch break near {stop.name}
          </span>
          <a href={food} target="_blank" rel="noreferrer">
            More nearby <ArrowUpRight size={13} />
          </a>
          {!!stop.food?.length && (
            <div className="mealPicks">
              {stop.food.map((place) => (
                <div key={place.name}>
                  <strong>{place.name}</strong>
                  <small>{place.km} km straight-line · confirm hours</small>
                  <a href={place.source} target="_blank" rel="noreferrer">
                    Guide ↗
                  </a>
                  <a
                    href={
                      "https://www.google.com/maps/search/?api=1&query=" +
                      encodeURIComponent(mapPlace(place, city))
                    }
                    target="_blank"
                    rel="noreferrer"
                  >
                    Map ↗
                  </a>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      <article className="timelineStop">
        <div className="timelineMarker" aria-hidden="true">
          {number}
        </div>
        <div className="timelineCard">
          <div className="timelineMeta">
            <span>
              <Clock3 size={14} /> {clock(stop.start)}–{clock(stop.end)} ·{" "}
              {duration(stop.end - stop.start)}
            </span>
            <span className="stopPrice">{inr(stop.allowance)} est.</span>
          </div>
          <small>
            {stop.required ? "Must-see stop" : stop.interest}
            {stop.area && " · " + stop.area}
          </small>
          <h4>{stop.name}</h4>
          <p className="spotDescription">
            {stop.description ||
              stopTip(stop, rain) ||
              "Check the place reference or map for visitor details."}
          </p>
          {stop.description &&
            stopTip(stop, rain) &&
            stop.description !== stopTip(stop, rain) && (
              <p className="visitTip">{stopTip(stop, rain)}</p>
            )}
          <div className="timelineActions">
            {stop.description_source && (
              <a
                href={stop.description_source}
                target="_blank"
                rel="noreferrer"
              >
                Description source ↗
              </a>
            )}
            <a
              href={
                "https://www.google.com/maps/search/?api=1&query=" +
                encodeURIComponent(location(stop, city))
              }
              target="_blank"
              rel="noreferrer"
            >
              Map <ArrowUpRight size={14} />
            </a>
            {stop.visit_hours && stop.hours_source ? (
              <a href={stop.hours_source} target="_blank" rel="noreferrer">
                Published hours {clock(stop.visit_hours[0])}–
                {clock(stop.visit_hours[1])} <ArrowUpRight size={14} />
              </a>
            ) : (
              stop.source && (
                <a href={stop.source} target="_blank" rel="noreferrer">
                  {stop.guide ? "Wikivoyage guide" : "Place reference"}{" "}
                  <ArrowUpRight size={14} />
                </a>
              )
            )}
            {!stop.required && (
              <button disabled={busy} onClick={() => replace(stop.id)}>
                Replace stop
              </button>
            )}
          </div>
        </div>
      </article>
    </>
  );
}

export function Itinerary({
  stops,
  journey,
  start,
  days,
  city,
  rain,
  busy,
  replace,
}: {
  stops: Stop[];
  journey?: Journey;
  start: string;
  days: number;
  city: string;
  rain?: Record<string, number>;
  busy: boolean;
  replace: (id: string) => void;
}) {
  const last = dateAt(start, days - 1);
  const plan = Array.from({ length: days }, (_, index) => {
    const date = dateAt(start, index);
    const stopsOnDay = stops.filter((s) => s.day === index);
    const travel = journeyEvents(journey, date, start, last);
    const areas = [...new Set(stopsOnDay.map((s) => s.area).filter(Boolean))];
    const title =
      travel.title ||
      areas.slice(0, 3).join(" · ") ||
      (stopsOnDay.length > 1
        ? "Sightseeing"
        : stopsOnDay[0]?.name || "Free time");
    return {
      date,
      index,
      stops: stopsOnDay,
      travel,
      areas,
      title,
      visitTime: stopsOnDay.reduce((n, s) => n + s.end - s.start, 0),
    };
  });
  return (
    <section
      className="itineraryWorkspace"
      id="itinerary"
      aria-label="Day-by-day itinerary"
    >
      <header className="itineraryTitle">
        <div>
          <small>
            <CalendarDays size={16} />{" "}
            {formatDate(start, { day: "numeric", month: "short" })} –{" "}
            {formatDate(last, {
              day: "numeric",
              month: "short",
              year: "numeric",
            })}
          </small>
          <h3>Day-by-day itinerary</h3>
        </div>
        <span>
          {stops.length} {stops.length === 1 ? "visit" : "visits"} ·{" "}
          {duration(plan.reduce((n, d) => n + d.visitTime, 0)) || "0m"}{" "}
          exploring
        </span>
      </header>
      <div className="dayLayout">
        <nav className="dayNavigation" aria-label="Jump to a day">
          {plan.map((day) => (
            <a key={day.date} href={"#day-" + day.index}>
              <span className="dayNumber">
                {String(day.index + 1).padStart(2, "0")}
              </span>
              <span className="dayNavCopy">
                <strong>
                  {formatDate(day.date, {
                    weekday: "short",
                    day: "numeric",
                    month: "short",
                  })}
                </strong>
                <span>
                  {day.visitTime
                    ? duration(day.visitTime) + " exploring"
                    : day.title}
                </span>
              </span>
            </a>
          ))}
        </nav>
        <div className="dayDeck">
          {plan.map((day) => {
            const chance = rain?.[day.date];
            const transit = day.stops.reduce(
              (n, s) => n + (s.leg?.minutes ?? 0),
              0,
            );
            const spend = day.stops.reduce(
              (n, s) => n + s.allowance + (s.leg?.cost ?? 0),
              0,
            );
            return (
              <section
                className="tripday"
                key={day.date}
                id={"day-" + day.index}
                aria-labelledby={"day-title-" + day.index}
              >
                <div className="dayhead">
                  <div className="dayCaption">
                    <div>
                      <small>
                        Day {day.index + 1} ·{" "}
                        {formatDate(day.date, {
                          weekday: "long",
                          day: "numeric",
                          month: "short",
                        })}
                      </small>
                      <h3 id={"day-title-" + day.index}>{day.title}</h3>
                    </div>
                    <MapLinks stops={day.stops} city={city} />
                  </div>
                  {day.stops.length > 0 && (
                    <>
                      <div className="dayStats">
                        <span>
                          <Compass size={16} /> {duration(day.visitTime)}{" "}
                          exploring
                        </span>
                        <span>
                          <Footprints size={16} /> {day.stops.length}{" "}
                          {day.stops.length === 1 ? "visit" : "visits"}
                        </span>
                        {transit > 0 && (
                          <span>
                            <Clock3 size={16} /> {duration(transit)} transfers
                          </span>
                        )}
                        <span>
                          <Wallet size={16} /> {inr(spend)} est.
                        </span>
                        {chance != null && (
                          <span>
                            <CloudRain size={16} /> {chance}% chance of rain
                          </span>
                        )}
                      </div>
                      <DayStrip stops={day.stops} />
                    </>
                  )}
                </div>
                <div className="dayBody">
                  <DayTravel events={day.travel.before} />
                  {day.stops.length > 0 && (
                    <div className="timelineRail">
                      {day.stops.map((s, index) => (
                        <div key={s.id}>
                          {index > 0 && (
                            <Transfer
                              from={day.stops[index - 1]}
                              to={s}
                              city={city}
                            />
                          )}
                          <StopCard
                            stop={s}
                            number={index + 1}
                            city={city}
                            rain={chance}
                            busy={busy}
                            replace={replace}
                          />
                        </div>
                      ))}
                    </div>
                  )}
                  {!day.stops.length && !day.travel.title && (
                    <p>
                      No additional visit fits the available places, hours and
                      budget.
                    </p>
                  )}
                  <DayTravel events={day.travel.after} />
                </div>
              </section>
            );
          })}
        </div>
      </div>
      {stops.some(
        (s) => s.description_source || s.guide || s.food?.some((p) => p.guide),
      ) && (
        <p className="note">
          Includes place listings adapted from the linked Wikivoyage guides
          under{" "}
          <a
            href="https://creativecommons.org/licenses/by-sa/4.0/"
            target="_blank"
            rel="noreferrer"
          >
            CC BY-SA 4.0
          </a>
          . Visit durations and allowances are Waymark estimates.
        </p>
      )}
    </section>
  );
}
