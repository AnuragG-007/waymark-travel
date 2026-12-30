"""Bounded, attributed discovery from Wikivoyage city and district guides."""

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
from html import unescape
from itertools import zip_longest
from math import isfinite
from threading import BoundedSemaphore
from time import monotonic
from unicodedata import category, normalize
from urllib.parse import quote, unquote

import httpx

from app.world import distance

API = "https://en.wikivoyage.org/w/api.php"
WIKI = "https://en.wikivoyage.org"
USER_AGENT = "WaymarkTravel/1.1 (https://waymark-travel-woad.vercel.app)"
CACHE_SECONDS = 30 * 60
MAX_CANDIDATES = 36
FETCH_SLOTS = BoundedSemaphore(3)
LODGING = re.compile(
    r"\b(?:guest house|hostel|hotel|aparthotel|resort|ticket office|travel agency|visitor information|tourist information|tour office|tours center)\b",
    re.IGNORECASE,
)
SEE_DO = re.compile(r'<h2\b[^>]*\bid="(See|Do)(?:_[2-9])?"[^>]*>', re.IGNORECASE)
HEADING = re.compile(r"<h2\b[^>]*>", re.IGNORECASE)
LISTING = re.compile(
    r'<(?:span|bdi|div)\b[^>]*\bclass="[^"]*\bvcard\b[^"]*"[^>]*>', re.IGNORECASE
)
NAME = re.compile(
    r'<span\b[^>]*\bid="([^"]+)"[^>]*\bclass="[^"]*\blisting-name\b[^"]*"[^>]*>(.*?)</span>',
    re.IGNORECASE | re.DOTALL,
)
DISTRICT = re.compile(r'href="/wiki/([^"#?]+)"')
RULES = [
    (
        r"aquarium|\bzoo\b|zoological|safari|wildlife|bird (?:park|sanctuary)",
        "Outdoors",
        ["Wildlife"],
        150,
        700,
        "Check keeper talks and plan a loop with a shaded break.",
    ),
    (
        r"muse(?:um|u|o)|musée|muzeum|gallery|exhibit|planetarium|science (?:center|centre|city)",
        "Museums",
        [],
        135,
        400,
        "Choose two collections to explore and check for a guided visit.",
    ),
    (
        r"\b(?:church|cathedral|basilica|temple|shrine|monastery|mosque|synagogue|stupa|pagoda|gurdwara|abbey)\b",
        "Heritage",
        ["Spiritual", "Architecture"],
        75,
        150,
        "Check visitor and service times. Allow time for the interior and surrounding grounds.",
    ),
    (
        r"garden|\bpark\b|arboretum",
        "Outdoors",
        ["Gardens"],
        105,
        200,
        "Choose a walking loop and allow time for the main gardens and public viewpoints.",
    ),
    (
        r"beach|promenade|harbou?r|waterfront|pier|\blake\b|riverwalk",
        "Outdoors",
        ["Waterfront"],
        100,
        150,
        "Walk a public stretch of the waterfront and check access and local conditions.",
    ),
    (
        r"fortress|\bfort\b|palace|castle|castelo|citadel",
        "Heritage",
        ["Architecture"],
        150,
        500,
        "Leave time for the main route and a public viewpoint. Check which sections require separate admission.",
    ),
    (
        r"market|bazaar|sou[ qk]+|\bstreet\b",
        "Heritage",
        [],
        90,
        150,
        "Explore the public lanes and allow time to browse. Budget separately for shopping.",
    ),
    (
        r"\btrail\b|hiking|lookout|waterfall|viewpoint",
        "Outdoors",
        [],
        115,
        150,
        "Check access and weather before leaving and use signed public paths.",
    ),
]


def normal_name(name):
    return " ".join(re.findall(r"[^\W_]+", name.casefold()))


def comparison_name(name):
    plain = "".join(c for c in normalize("NFKD", name) if category(c) != "Mn")
    return normal_name(plain)


def fetch(page_name):
    if not FETCH_SLOTS.acquire(blocking=False):
        return None
    try:
        with (
            httpx.Client(timeout=2.5, headers={"User-Agent": USER_AGENT}) as client,
            client.stream(
                "GET",
                API,
                params={
                    "action": "parse",
                    "page": page_name,
                    "prop": "text|revid",
                    "redirects": 1,
                    "format": "json",
                    "formatversion": 2,
                    "maxlag": 5,
                },
            ) as response,
        ):
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > 1_400_000:
                    return None
        return json.loads(body).get("parse")
    except (httpx.HTTPError, ValueError):
        return None
    finally:
        FETCH_SLOTS.release()


def sections(html, section=SEE_DO):
    for marker in section.finditer(html):
        end = HEADING.search(html, marker.end())
        yield html[marker.end() : end.start() if end else len(html)]


def coordinates(html):
    values = []
    for axis in ("latitude", "longitude"):
        match = re.search(rf'<abbr class="{axis}">([^<]+)</abbr>', html)
        if not match:
            return None
        try:
            number = float(match[1])
        except ValueError:
            return None
        if not isfinite(number):
            return None
        values.append(number)
    return values if abs(values[0]) <= 90 and abs(values[1]) <= 180 else None


def listing_description(card):
    """Extract a short, attributed description from the guide listing."""
    match = re.search(
        r'<bdi\b[^>]*class="[^"]*\blisting-content\b[^"]*"[^>]*>(.*?)</bdi>',
        card,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    plain = " ".join(unescape(re.sub(r"<[^>]*>", " ", match[1])).split())
    # Skip prices and access instructions when the first lines contain them.
    sentences = [
        part
        for part in re.split(r"(?<=[.!?])\s+", plain)
        if not re.search(
            r"\b(?:hours?|admission|tickets?|closed|open daily)\b|[₹€£$]",
            part,
            re.IGNORECASE,
        )
    ]
    text = " ".join(sentences[:2])
    return text if len(text) <= 260 else text[:257].rsplit(" ", 1)[0] + "…"


def listings(page, lat, lon):
    title = page["title"]
    for block in sections(page.get("text", "")):
        for card in LISTING.split(block)[1:]:
            name_match = NAME.search(card)
            point = coordinates(card)
            if not point or not name_match:
                continue
            km = distance(lat, lon, *point)
            if km > 25:
                continue
            name = " ".join(unescape(re.sub(r"<[^>]*>", "", name_match[2])).split())
            if (
                len(name) < 3
                or len(name) > 100
                or not normal_name(name)
                or LODGING.search(name)
            ):
                continue
            interest, tags, minutes, allowance, tip = next(
                (
                    entry[1:]
                    for entry in RULES
                    if re.search(entry[0], name, re.IGNORECASE)
                ),
                (
                    "Heritage",
                    [],
                    90,
                    250,
                    "Allow time to explore the site and surrounding streets. Check access and admission before setting out.",
                ),
            )
            anchor = quote(unescape(name_match[1]), safe="_-")
            lookup = quote(title.replace(" ", "_"), safe="/")
            yield {
                "id": "wv-" + sha256(normal_name(name).encode()).hexdigest()[:18],
                "name": name,
                "interest": interest,
                "tags": tags,
                "minutes": minutes,
                "allowance": allowance,
                "tip": tip,
                "description": listing_description(card),
                "coords": point,
                "km": round(km, 1),
                "area": title.split("/", 1)[1] if "/" in title else None,
                "source": f"{WIKI}/wiki/{lookup}#{anchor}",
                "guide": True,
            }


def district_names(page):
    title = page["title"].replace(" ", "_")
    html = page.get("text", "")
    links = DISTRICT.findall("".join(sections(html))) + DISTRICT.findall(html)
    names = []
    for link in links:
        link = unquote(link)
        if link.startswith(title + "/") and link.count("/") == 1 and link not in names:
            names.append(link)
    return names[:3]


@lru_cache(maxsize=192)
def _guide(city, lat, lon, _time_bucket):
    main = fetch(city)
    if not main:
        return [], []
    places = list(listings(main, lat, lon))
    pages = [main]
    if len(places) < 24:
        districts = district_names(main)
        if districts:
            with ThreadPoolExecutor(max_workers=3) as pool:
                district_pages = [page for page in pool.map(fetch, districts) if page]
            pages.extend(district_pages)
            district_places = [
                list(listings(page, lat, lon)) for page in district_pages
            ]
            # Interleave districts so one large first guide cannot monopolize the shortlist.
            places.extend(
                p for group in zip_longest(*district_places) for p in group if p
            )
    return places[:100], [p for page in pages for p in dining(page, lat, lon)][:200]


def enabled():
    return os.getenv("WAYMARK_GUIDE_LOOKUP", "1") != "0"


def supplement(city, lat, lon, base, *, guide_first=False):
    if not enabled():
        return base
    guide, _ = _guide(city, lat, lon, int(monotonic() / CACHE_SECONDS))
    if not guide:
        return base
    # Keep curated venue details on overlap. Guide listings take precedence over basic GeoNames records.
    merged = [] if guide_first else [p.copy() for p in base]
    candidates = [*guide[:28], *base, *guide[28:]] if guide_first else guide
    for candidate in candidates:
        name = comparison_name(candidate["name"])
        duplicate = next(
            (
                place
                for place in merged
                if name == comparison_name(place["name"])
                or (
                    min(len(name), len(comparison_name(place["name"]))) >= 7
                    and (
                        name in comparison_name(place["name"])
                        or comparison_name(place["name"]) in name
                    )
                    and place.get("coords")
                    and distance(*candidate["coords"], *place["coords"]) <= 0.5
                )
            ),
            None,
        )
        if duplicate is not None:
            if candidate.get("description") and not duplicate.get("description"):
                duplicate["description"] = candidate["description"]
                duplicate["description_source"] = candidate["source"]
            continue
        merged.append(candidate.copy())
        if len(merged) >= MAX_CANDIDATES:
            break
    return merged


EAT = re.compile(r'<h2\b[^>]*\bid="Eat"[^>]*>', re.IGNORECASE)
DRINK_ONLY = re.compile(r"\b(?:bar|winebar|pub|nightclub|liquor)\b", re.IGNORECASE)


def dining(page, lat, lon):
    title = quote(page["title"].replace(" ", "_"), safe="/")
    for block in sections(page.get("text", ""), EAT):
        for card in LISTING.split(block)[1:]:
            match = NAME.search(card)
            point = coordinates(card)
            if not match or not point or distance(lat, lon, *point) > 25:
                continue
            name = " ".join(unescape(re.sub(r"<[^>]*>", "", match[2])).split())
            if (
                not 3 <= len(name) <= 100
                or DRINK_ONLY.search(name)
                or LODGING.search(name)
            ):
                continue
            anchor = quote(unescape(match[1]), safe="_-")
            yield {
                "name": name,
                "coords": point,
                "source": f"{WIKI}/wiki/{title}#{anchor}",
            }


def nearby_meals(entries, point, *, excluded=None):
    if not point:
        return []
    used = set(excluded or ())
    nearby = sorted(
        ((distance(*point, *p["coords"]), p) for p in entries), key=lambda pair: pair[0]
    )
    found = []
    for km, place in nearby:
        key = normal_name(place["name"])
        if km > 1.5 or len(found) >= 2:
            break
        if key not in used:
            found.append({**place, "km": round(km, 1), "guide": True})
            used.add(key)
    return found


def meals_for_city(city, lat, lon):
    if not enabled():
        return []
    return _guide(city, lat, lon, int(monotonic() / CACHE_SECONDS))[1]
