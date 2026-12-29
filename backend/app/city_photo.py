"""A reuse-licensed destination photo with its Commons attribution."""

import re
from functools import lru_cache
from html import unescape
from urllib.parse import urlparse

import httpx

from app.guides import USER_AGENT
from app.world import distance


def query(client, wiki, **params):
    response = client.get(
        f"https://{wiki}.org/w/api.php",
        params={
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "redirects": 1,
            **params,
        },
    )
    response.raise_for_status()
    return response.json().get("query", {}).get("pages", [])


@lru_cache(maxsize=192)
def destination_photo(city, lat, lon):
    try:
        with httpx.Client(timeout=3, headers={"User-Agent": USER_AGENT}) as client:
            pages = query(
                client,
                "en.wikipedia",
                titles=city.split(",")[0],
                prop="pageimages|coordinates",
                piprop="name",
                pilicense="free",
            )
            p = pages[0]
            point = p["coordinates"][0]
            if distance(lat, lon, point["lat"], point["lon"]) > 35:
                return None
            file = query(
                client,
                "commons.wikimedia",
                titles="File:" + p["pageimage"],
                prop="imageinfo",
                iiprop="url|extmetadata",
                iiurlwidth=720,
                iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist",
            )[0]["imageinfo"][0]
            metadata = file["extmetadata"]
            license_name = metadata["LicenseShortName"]["value"]
            url = file["thumburl"]
            link = metadata.get("LicenseUrl", {}).get("value", "")
            if (
                urlparse(url).hostname
                not in {"upload.wikimedia.org", "thumb.wikimedia.org"}
                or urlparse(url).scheme != "https"
            ):
                return None
            if not re.fullmatch(
                r"CC BY(?:-SA)? [234]\.\d|CC0|Public domain", license_name
            ):
                return None
            if not file["descriptionurl"].startswith("https://commons.wikimedia.org/"):
                return None
            artist = unescape(
                re.sub("<[^>]*>", "", metadata.get("Artist", {}).get("value", ""))
            ).strip()
            if license_name.startswith("CC BY") and not artist:
                return None
            return {
                "url": url,
                "artist": artist[:180],
                "license": license_name,
                "license_url": link
                if link.startswith("https://creativecommons.org/")
                else None,
                "source": file["descriptionurl"],
            }
    except (httpx.HTTPError, IndexError, KeyError, TypeError, ValueError):
        return None
