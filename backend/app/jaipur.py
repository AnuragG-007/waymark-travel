"""Jaipur editorial notes, suggested visit lengths and published day windows."""

TOURISM = "https://www.tourism.rajasthan.gov.in/jaipur.html"
PORTAL = "https://obms-tourist.rajasthan.gov.in/place-details/"
INDIA = "https://www.incredibleindia.gov.in/en/rajasthan/jaipur/"
EXTRA = [
    ("bapu", "Bapu Bazaar", "Heritage", 90, 150),
    ("birla", "Birla Mandir", "Heritage", 60, 100),
    ("centralpark", "Central Park", "Outdoors", 65, 100),
    ("galtaji", "Galtaji temple complex", "Heritage", 105, 150),
    ("city-jaipur", "City Palace Museum", "Museums", 120, 700),
    ("jal", "Jal Mahal lakeside viewpoint", "Outdoors", 45, 100),
    ("anokhi", "Anokhi Museum of Hand Printing", "Museums", 75, 300),
    ("nahar", "Nahargarh Fort", "Heritage", 120, 350),
    ("sisodia", "Sisodia Rani Bagh", "Outdoors", 75, 250),
    ("vidhya", "Vidhyadhar Garden", "Outdoors", 60, 150),
    ("isarlat", "Isarlat", "Heritage", 45, 150),
    ("gaitor", "Gaitor royal cenotaphs", "Heritage", 60, 200),
    ("stepwell", "Amer Stepwell", "Heritage", 30, 100),
    ("gems", "Museum of Gem and Jewellery", "Museums", 75, 400),
]
POINTS = {
    "jal": [26.9517, 75.8424],
    "gaitor": [26.9408, 75.8276],
    "vidhya": [26.8996, 75.8567],
    "isarlat": [26.9248, 75.8211],
    "gems": [26.9166, 75.8236],
    "bapu": [26.9162, 75.8246],
    "birla": [26.8922, 75.8155],
    "centralpark": [26.8990, 75.8109],
    "galtaji": [26.9223, 75.8584],
    "jantar": [26.92472, 75.82444],
    "ram": [26.91528, 75.81869],
    "city-jaipur": [26.9255, 75.8236],
    "anokhi": [26.99267, 75.85079],
    "nahar": [26.937255, 75.81549],
    "sisodia": [26.8993, 75.8586],
    "stepwell": [26.99122, 75.85125],
}
HOURS = {
    "hawa": (540, 1110, PORTAL + "Hawa-mahal"),
    "albert": (540, 1200, PORTAL + "Government-Central-Museum-Albert-Hall-Jaipur"),
    "amber": (540, 1080, INDIA + "amber-fort"),
    "jantar": (540, 1020, INDIA + "jantar-mantar"),
    "city-jaipur": (570, 1110, "https://citypalace.org/visit"),
    "nahar": (600, 1320, PORTAL + "Nahagarh-Fort"),
    "anokhi": (630, 1020, "https://www.anokhimuseum.com/opening-times/"),
}
LINKS = {
    "bapu": INDIA + "a-city-of-creativity-and-tradition",
    "birla": "https://www.tourism.rajasthan.gov.in/birla-temple.html",
    "sisodia": PORTAL + "Sisodia-Rani-Bagh",
    "vidhya": PORTAL + "Vidhyadhar-Garden",
    "isarlat": PORTAL + "isarlat",
    "stepwell": "https://en.wikipedia.org/wiki/Panna_Meena_ka_Kund",
}
# Place, neighbourhood, proposed activity
NOTES = {
    "bapu": (
        "Old City",
        "Browse printed textiles and footwear in the bazaar lanes. Keep shopping outside the visit allowance.",
    ),
    "birla": (
        "Moti Dungri",
        "Look for the details carved in white marble. Confirm current worship and visitor hours.",
    ),
    "centralpark": (
        "C Scheme",
        "Use the shaded paths for a morning walk before the museums open.",
    ),
    "galtaji": (
        "East Jaipur",
        "Allow time for the approach and follow visitor guidance near the temple tanks.",
    ),
    "hawa": (
        "Old City",
        "Look up at the honeycomb façade from across the street. Inside, compare the view from the lattice windows with the busy bazaar below.",
    ),
    "jantar": (
        "Old City",
        "Start at the giant sundial. Try reading its shadow before comparing the smaller astronomical instruments.",
    ),
    "city-jaipur": (
        "Old City",
        "Explore the decorated courtyard gates, then pick a museum gallery. Check which galleries your ticket covers before entering.",
    ),
    "isarlat": (
        "Old City",
        "Look for the tower above the rooftops. Check whether the stairway is open before planning a climb.",
    ),
    "ram": (
        "Ram Niwas",
        "Take a shaded garden walk and frame the museum façade from the central approach.",
    ),
    "albert": (
        "Ram Niwas",
        "Start with the decorative arts and local craft displays, then leave time to examine the arcades outside.",
    ),
    "gems": (
        "Ram Niwas",
        "Trace a stone from rough material to finished jewellery and compare the cuts. Confirm visiting access before leaving.",
    ),
    "amber": (
        "Amer",
        "Allow time for the uphill approach. Walk the courtyards and look for the mirror work in Sheesh Mahal.",
    ),
    "anokhi": (
        "Amer",
        "Follow the textile displays from block carving to printing. Ask about demonstrations and check holiday closures before travelling.",
    ),
    "stepwell": (
        "Amer",
        "Look down from the upper edge for the geometric pattern of the steps. Plan a viewpoint stop and respect access barriers.",
    ),
    "jal": (
        "Man Sagar",
        "Stay on the lakeshore and look across the water towards the palace. Leave time for photos of the surrounding hills.",
    ),
    "nahar": (
        "Nahargarh",
        "Explore the courtyards and city overlooks. Arrange a return ride before heading up the hill.",
    ),
    "gaitor": (
        "Gaitor",
        "Walk between the royal memorials and compare the carved details beneath the domes. Keep the visit quiet.",
    ),
    "sisodia": (
        "Ghat ki Guni",
        "Follow the terraces through the garden and look for painted pavilions and water channels.",
    ),
    "vidhya": (
        "Ghat ki Guni",
        "Take a slow garden walk and compare the views of the hillside from different terraces.",
    ),
    "jawahar": (
        "Jawahar Circle",
        "Look for the colourful painted arches of Patrika Gate, then take a walk around the garden.",
    ),
}


def enrich(place):
    key = place["id"]
    place["area"], place["tip"] = NOTES[key]
    place["source"] = LINKS.get(key, TOURISM)
    if key in POINTS:
        place["coords"] = POINTS[key]
    if key in HOURS:
        place["opens"], place["closes"], place["source"] = HOURS[key]
        place["hours_source"] = place["source"]
    if key in {"city-jaipur", "nahar", "isarlat", "gaitor", "stepwell"}:
        place["tags"].append("Architecture")
    if key in {"birla", "galtaji"}:
        place["tags"].extend(["Spiritual", "Architecture"])
    if key in {"sisodia", "vidhya", "centralpark"}:
        place["tags"].append("Gardens")
    if key == "jal":
        place["tags"].append("Waterfront")
