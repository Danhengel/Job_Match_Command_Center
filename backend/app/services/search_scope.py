"""Conservative geographic triage for the two personal assistant searches.

City aliases approximate the Tampa Bay market; no distance or US remote
eligibility is inferred from the provider's flags. Check the employer listing.
"""
import re

TAMPA_MARKET = (
    "tampa", "tampa bay", "st petersburg", "saint petersburg", "clearwater",
    "brandon", "riverview", "valrico", "lithia", "fishhawk", "fish hawk",
    "plant city", "wesley chapel", "lando lakes", "land o lakes", "lutz",
    "temple terrace", "seffner", "gibsonton", "apollo beach", "ruskin",
    "sun city center", "wimauma", "odessa", "oldsmar", "safety harbor",
    "dunedin", "palm harbor", "tarpon springs", "new port richey",
    "port richey", "holiday", "trinity", "pinellas park", "largo",
    "seminole", "belleair",
    "zephyrhills",
)

def _normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+", (value or "").lower()))

# City names are discovery hints, not exact office coordinates.
# Counties, large metros and boundary communities need address verification.
BOUNDARY_OR_BROAD = ("bradenton", "palmetto", "lakeland", "dade city", "sarasota",
                     "hillsborough county", "pinellas county", "pasco county",
                     "new port richey", "port richey", "tarpon springs", "holiday",
                     "zephyrhills", "plant city", "sun city center", "tampa bay")

def location_bucket(location, remote, home_location):
    if remote:
        return "remote"
    normalized = _normalize(location)
    if not normalized:
        return "unverified"
    home = _normalize((home_location or "").split(",")[0])
    aliases = TAMPA_MARKET if home in {"tampa", "tampa bay", "riverview"} else (home,)
    padded = " " + normalized + " "
    if home in {"tampa", "tampa bay", "riverview"} and any(" " + alias + " " in padded for alias in BOUNDARY_OR_BROAD):
        return "unverified"
    if any(alias and " " + alias + " " in padded for alias in aliases):
        return "local"
    if normalized in {"fl", "florida", "united states", "us", "usa", "hybrid", "onsite", "on site", "multiple locations"}:
        return "unverified"
    return "outside"

def in_saved_scope(row, search_name, location):
    bucket = location_bucket(row.get("location"), row.get("remote"), location)
    if search_name == "Career assistant: remote":
        return bucket == "remote"
    if search_name == "Career assistant: local":
        return bucket in {"local", "unverified"}
    return True
