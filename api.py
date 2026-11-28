import asyncio
import csv
import io
import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Any

import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("meheditracker")

BASES = ["https://api.adsb.lol", "https://api.airplanes.live"]
POLL_SECONDS = 300  # stay within the public anonymous API quota
JET_TYPES = sorted(set("""
GLF2 GLF3 GLF4 GLF5 GLF6 GLF7 GLF7T GLEX GL5T GL6T GL7T GL8T GA5C GA6C GA7C GA8C
G150 G280 G500 G600 G650 G700 G800 GIV G450 G550 G650ER
CL30 CL35 CL60 CL65 CL2T C25A C25B C25C C25M C510 C525 C525A C525B C525C C550 C560 C56X C650 C680 C68A C700 C750
FA10 FA20 FA50 FA7X FA8X F900 F2TH F200 E50P E55P E545 E550
LJ35 LJ40 LJ45 LJ55 LJ60 LJ75 H25B HDJT BE40 PRM1 SF50 EA50 PC24 PC12
E35L E75L E75S
""".split()))

# Public-source associations are deliberately labelled as reported, not as proof of ownership.
PEOPLE = [
    {"name":"Max Verstappen","aliases":[],"aircraft":[{"reg":"PH-UTL","type":"Dassault Falcon 8X","status":"Publicly linked user"},{"reg":"PH-DTF","type":"Dassault Falcon 900EX","status":"Reported association"}]},
    {"name":"Cristiano Ronaldo","aliases":[],"aircraft":[{"reg":"EC-KBC","type":"Gulfstream G200","status":"Reported association"},{"reg":"LX-GOL","type":"Bombardier Global Express XRS","status":"Publicly linked user"}]},
    {"name":"Lewis Hamilton","aliases":[],"aircraft":[{"reg":"G-LCDH","type":"Bombardier Challenger 605","status":"Reported association"}]},
    {"name":"Jeff Bezos","aliases":[],"aircraft":[{"reg":"N11AF","type":"Gulfstream G700","status":"Publicly linked user"}]},
    {"name":"Bill Gates","aliases":[],"aircraft":[{"reg":"N194WM","type":"Gulfstream G650ER","status":"Publicly linked user"},{"reg":"N887WM","type":"Gulfstream G650ER","status":"Reported association"}]},
    {"name":"Kim Kardashian","aliases":[],"aircraft":[{"reg":"N1980K","type":"Gulfstream G650ER","status":"Publicly linked user"}]},
    {"name":"Rory McIlroy","aliases":[],"aircraft":[{"reg":"N1989R","type":"Gulfstream G650ER","status":"Publicly linked user"}]},
    {"name":"Jerry Jones","aliases":[],"aircraft":[{"reg":"N1DC","type":"Gulfstream V","status":"Registered to company"}]},
    {"name":"Michael Jordan","aliases":[],"aircraft":[{"reg":"N236MJ","type":"Gulfstream G650ER","status":"Registered to company"}]},
    {"name":"Taylor Swift","aliases":[],"aircraft":[{"reg":"N3200X","type":"Dassault Falcon 7X","status":"Publicly linked user"},{"reg":"N621MM","type":"Dassault Falcon 7X","status":"Reported association"},{"reg":"N898TS","type":"Dassault Falcon 900","status":"Reported association"}]},
    {"name":"Shaquille O'Neal","aliases":["Shaq"],"aircraft":[{"reg":"N3250N","type":"Bombardier Challenger 605","status":"Registered to company"}]},
    {"name":"Tyler Perry","aliases":[],"aircraft":[{"reg":"N378TP","type":"Bombardier Global 7500","status":"Registered to company"}]},
    {"name":"Jay-Z","aliases":["Shawn Carter"],"aircraft":[{"reg":"N44440","type":"Bombardier Global 7500","status":"Publicly linked user"}]},
    {"name":"Tiger Woods","aliases":[],"aircraft":[{"reg":"N517TW","type":"Gulfstream G550","status":"Publicly linked user"}]},
    {"name":"Oprah Winfrey","aliases":[],"aircraft":[{"reg":"N540W","type":"Gulfstream G700","status":"Publicly linked user"}]},
    {"name":"Elon Musk","aliases":[],"aircraft":[{"reg":"N628TS","type":"Gulfstream G650ER","status":"Registered to company"},{"reg":"N900SX","type":"Dassault Falcon 900B","status":"Reported association"}]},
    {"name":"Eric Schmidt","aliases":[],"aircraft":[{"reg":"N652WE","type":"Gulfstream G650ER","status":"Publicly linked user"}]},
    {"name":"Mark Zuckerberg","aliases":[],"aircraft":[{"reg":"N68885","type":"Gulfstream G650ER","status":"Publicly linked user"}]},
    {"name":"Travis Scott","aliases":[],"aircraft":[{"reg":"N713TS","type":"Embraer Lineage 1000","status":"Registered to company"}]},
    {"name":"Drake","aliases":["Aubrey Graham"],"aircraft":[{"reg":"N767CJ","type":"Boeing 767-24Q","status":"Publicly linked user"},{"reg":"N767KS","type":"Boeing 767-24Q","status":"Reported association"}]},
    {"name":"Kenny Chesney","aliases":[],"aircraft":[{"reg":"N7KC","type":"Dassault Falcon 900EX","status":"Registered to company"}]},
    {"name":"Jake Paul","aliases":[],"aircraft":[{"reg":"N801AD","type":"Bombardier Global Express","status":"Publicly linked user"}]},
    {"name":"Tom Cruise","aliases":[],"aircraft":[{"reg":"N51EW","type":"P-51 Mustang (not a jet)","status":"Reported association"},{"reg":"N808T","type":"Gulfstream IV","status":"Publicly linked user"}]},
    {"name":"Kylie Jenner","aliases":[],"aircraft":[{"reg":"N810KJ","type":"Bombardier Global 7500","status":"Publicly linked user"}]},
    {"name":"Mark Cuban","aliases":[],"aircraft":[{"reg":"N921MT","type":"Bombardier Global 6000","status":"Publicly linked user"}]},
    {"name":"Toto Wolff","aliases":[],"aircraft":[{"reg":"OE-LFS","type":"Bombardier Global 6000","status":"Reported association"},{"reg":"OE-LIT","type":"Bombardier Global 6000","status":"Publicly linked user"}]},
    {"name":"Neymar Jr.","aliases":["Neymar"],"aircraft":[{"reg":"PS-NJR","type":"Dassault Falcon 900LX","status":"Registered to company"}]},
    {"name":"Dwayne Johnson","aliases":["The Rock"],"source_url":"https://www.privjet.net/en/private-jet-tracker/stars/dwayne-johnson","aircraft":[{"reg":"N1089","type":"Bombardier Global 7500/8000","status":"Reported association"}]},
    {"name":"John Travolta","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker/stars/john-travolta","aircraft":[{"reg":"N905FJ","type":"Dassault Falcon 900","status":"Reported association"},{"reg":"N59DB","type":"Bombardier Global 6000/6500","status":"Reported association"}]},
    {"name":"Matt Damon","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker/n444wt","aircraft":[{"reg":"N444WT","type":"Bombardier Global 7500/8000","status":"Reported association"}]},
    {"name":"Mark Wahlberg","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker/stars/mark-wahlberg","aircraft":[{"reg":"N143MW","type":"Bombardier Global 6000/6500","status":"Reported association"}]},
    {"name":"George Lucas","aliases":[],"source_url":"https://www.celebplanes.com/celebrity/george-lucas","aircraft":[{"reg":"N138GL","type":"Gulfstream G700","status":"Reported association"}]},
    {"name":"Harrison Ford","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker/stars/harrison-ford","aircraft":[{"reg":"N6GU","type":"Cessna Citation Sovereign","status":"Reported association"},{"reg":"N28S","type":"Aircraft model not specified","status":"Reported association"},{"reg":"N6HY","type":"Aircraft model not specified","status":"Reported association"}]},
    {"name":"Vinod Khosla","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"N85NV","type":"Gulfstream V","status":"Reported association"},{"reg":"N604SB","type":"Bombardier Challenger 605","status":"Reported association"}]},
    {"name":"Lawrence Stroll","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"OE-LSS","type":"Bombardier Global 7500","status":"Reported association"}]},
    {"name":"Stephen Schwarzman","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"N112CS","type":"Gulfstream G650ER","status":"Reported association"}]},
    {"name":"Nassef Sawiris","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"M-YNNS","type":"Gulfstream G700","status":"Reported association"}]},
    {"name":"Paul Tudor Jones","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"N117TF","type":"Bombardier Global 7500","status":"Reported association"}]},
    {"name":"Andrew Forrest","aliases":[],"source_url":"https://www.privjet.net/en/private-jet-tracker","aircraft":[{"reg":"VH-FMG","type":"Bombardier Global 7500","status":"Reported association"}]},
    {"name":"Mike Cannon-Brookes","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N1711M","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Mukesh Ambani","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"VT-ASR","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Rodolphe Saade","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"OE-LYS","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Shahid Khan","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N919FG","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Stan Kroenke","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N729KF","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Yusaku Maezawa","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N555MZ","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Larry Ellison","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N817GS","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Marc Benioff","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N650HA","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Steve Ballmer","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N709DS","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Steven Spielberg","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N900KS","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Phil Knight","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N1KE","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"David Geffen","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N221DG","type":"Aircraft type from registry","status":"Reported association"}]},
    {"name":"Jody Allen","aliases":[],"source_url":"https://www.celebplanes.com/aircraft","aircraft":[{"reg":"N650AF","type":"Aircraft type from registry","status":"Reported association"}]},
]
PEOPLE_SOURCE = "https://www.aviorajets.com/registration"

live: dict[str, dict[str, Any]] = {}
flights: list[dict[str, Any]] = []
active: dict[str, dict[str, Any]] = {}
positions: dict[str, list[dict[str, Any]]] = {}
last_refresh: float = 0
refresh_lock = asyncio.Lock()
client: httpx.AsyncClient | None = None
history_client: httpx.AsyncClient | None = None
history_cache: dict[str, tuple[float, dict]] = {}
feed_source = "Not connected"
AIRPORTS_BY_IDENT: dict[str, dict[str, str]] = {}

app = FastAPI(title="MehediTracker Public Aircraft API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

def utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()

def normalize(ac: dict, now_ms: float) -> dict | None:
    hx = str(ac.get("hex") or "").lower()
    if not hx or hx.startswith("~") or ac.get("lat") is None or ac.get("lon") is None:
        return None
    alt = ac.get("alt_baro")
    return {
        "hex": hx, "reg": ac.get("r"), "type_code": ac.get("t"),
        "type": ac.get("desc"), "operator": ac.get("ownOp"),
        "callsign": (ac.get("flight") or "").strip(),
        "lat": ac.get("lat"), "lon": ac.get("lon"),
        "alt_ft": alt if isinstance(alt, (int, float)) else None,
        "on_ground": alt == "ground" or ac.get("gs") == 0,
        "gs": ac.get("gs"), "track": ac.get("track"),
        "last_seen": utc((now_ms / 1000) - float(ac.get("seen_pos") or 0)),
        "source": "Airplanes.live community ADS-B network",
    }

async def fetch_path(path: str) -> dict:
    global feed_source
    assert client
    last_error = None
    for base in BASES:
        try:
            response = await client.get(base + path)
            response.raise_for_status()
            feed_source = base
            return response.json()
        except Exception as exc:
            last_error = exc
            log.warning("ADS-B provider %s failed: %s", base, exc)
    raise RuntimeError(f"All live ADS-B providers failed: {last_error}")

async def poll_once() -> None:
    global last_refresh, feed_source
    async with refresh_lock:
        now = time.monotonic()
        if now - last_refresh < 15:
            return
        found: dict[str, dict] = {}
        # One comma-separated request keeps polling within the public anonymous API quota.
        try:
            payload = await fetch_path("/v2/type/" + ",".join(JET_TYPES))
            now_raw = float(payload.get("now") or time.time() * 1000)
            now_ms = now_raw if now_raw > 1_000_000_000_000 else now_raw * 1000
            for raw in payload.get("ac", []):
                item = normalize(raw, now_ms)
                if item:
                    found[item["hex"]] = item
        except Exception as exc:
            log.warning("Global ADS-B type feed failed: %s", exc)
            # adsb.fi does not expose a public global snapshot. Query a small
            # set of regional 250 NM windows, respecting its 1 req/sec limit.
            if client:
                regions = [
                    # North America
                    (47.45, -122.31), (49.19, -123.18), (37.62, -122.38),
                    (34.05, -118.25), (39.86, -104.67), (32.90, -97.04),
                    (41.98, -87.90), (40.64, -73.78), (38.85, -77.04),
                    (33.64, -84.43), (25.79, -80.29), (43.68, -79.63),
                    # Europe and Middle East
                    (51.47, -0.45), (48.86, 2.55), (47.46, 8.55),
                    (40.49, -3.57), (25.25, 55.36), (24.43, 54.65),
                    # Asia-Pacific and other hubs
                    (1.36, 103.99), (22.31, 113.91), (35.55, 139.78),
                    (-33.94, 151.18), (-23.43, -46.47), (-26.13, 28.24)
                ]
                for idx, (lat, lon) in enumerate(regions):
                    try:
                        if idx:
                            await asyncio.sleep(1.1)
                        response = await client.get(
                            f"https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/250"
                        )
                        response.raise_for_status()
                        payload = response.json()
                        now_raw = float(payload.get("now") or time.time() * 1000)
                        now_ms = now_raw if now_raw > 1_000_000_000_000 else now_raw * 1000
                        for raw in payload.get("ac", []):
                            item = normalize(raw, now_ms)
                            if item and item.get("type_code") in JET_TYPES:
                                item["source"] = "adsb.fi regional public ADS-B network"
                                found[item["hex"]] = item
                        feed_source = "adsb.fi regional public ADS-B network"
                    except Exception as region_exc:
                        log.warning("adsb.fi regional feed failed at %.2f,%.2f: %s", lat, lon, region_exc)
        now_ts = time.time()
        for hx, item in found.items():
            live[hx] = item
            hist = positions.setdefault(hx, [])
            hist.append({"ts": item["last_seen"], "lat": item["lat"], "lon": item["lon"], "alt_ft": item["alt_ft"]})
            if len(hist) > 500:
                del hist[:-500]
            is_air = not item["on_ground"]
            if is_air and hx not in active:
                active[hx] = {"hex":hx,"reg":item["reg"],"type_code":item["type_code"],"started_at":item["last_seen"],"first_lat":item["lat"],"first_lon":item["lon"],"open":True}
            elif not is_air and hx in active:
                row = active.pop(hx)
                row.update({"ended_at":item["last_seen"],"last_lat":item["lat"],"last_lon":item["lon"],"open":False})
                flights.insert(0, row)
        # Close flights after the aircraft disappears from the feed for 30 minutes.
        for hx, row in list(active.items()):
            seen = live.get(hx, {}).get("last_seen")
            if seen and now_ts - datetime.fromisoformat(seen).timestamp() > 1800:
                row.update({"ended_at":seen,"open":False})
                flights.insert(0, active.pop(hx))
        del flights[500:]
        last_refresh = time.monotonic()
        log.info("refresh complete: %d private/business aircraft", len(found))

async def poll_loop() -> None:
    while True:
        try:
            await poll_once()
        except Exception:
            log.exception("poll failed")
        await asyncio.sleep(POLL_SECONDS)

@app.on_event("startup")
async def startup():
    global client, history_client
    client = httpx.AsyncClient(timeout=25, headers={"User-Agent":"MehediTracker/1.0 (public aircraft research dashboard)"})
    history_client = httpx.AsyncClient(base_url="https://adsb.aero/api/v1", timeout=35, headers={"User-Agent":"MehediTracker/1.0"})
    # OurAirports provides airport municipality/city names for route labels.
    try:
        airport_response = await client.get(
            "https://raw.githubusercontent.com/davidmegginson/ourairports/master/data/airports.csv",
            timeout=25
        )
        airport_response.raise_for_status()
        reader = csv.DictReader(io.StringIO(airport_response.text))
        for row in reader:
            ident = (row.get("ident") or "").upper()
            if ident and row.get("latitude_deg") and row.get("longitude_deg"):
                AIRPORTS_BY_IDENT[ident] = {
                    "city": (row.get("municipality") or "").strip(),
                    "country": (row.get("iso_country") or "").strip(),
                    "name": (row.get("name") or "").strip(),
                    "iata": (row.get("iata_code") or "").strip()
                }
        log.info("Loaded %d airport city records", len(AIRPORTS_BY_IDENT))
    except Exception as exc:
        log.warning("Airport city database unavailable: %s", exc)
    asyncio.create_task(poll_loop())

@app.on_event("shutdown")
async def shutdown():
    if client:
        await client.aclose()
    if history_client:
        await history_client.aclose()


def add_route_cities(flight: dict) -> dict:
    """Attach city labels only when the archive identifies a nearby airport."""
    row = dict(flight)
    for side in ("start", "end"):
        ident = str(row.get(f"{side}_airport_ident") or "").upper()
        airport = AIRPORTS_BY_IDENT.get(ident, {})
        city = airport.get("city") or ""
        country = airport.get("country") or ""
        row[f"{side}_city"] = city or None
        row[f"{side}_country"] = country or None
        row[f"{side}_airport_label"] = (
            airport.get("name") or row.get(f"{side}_airport_name") or None
        )
    return row

@app.get("/api/health")
async def health():
    return {"ok":True,"source":feed_source,"last_refresh":utc(time.time() - (time.monotonic()-last_refresh)) if last_refresh else None,"aircraft_count":len(live)}

@app.get("/api/live")
async def get_live():
    if not last_refresh or time.monotonic() - last_refresh > POLL_SECONDS:
        asyncio.create_task(poll_once())
    cutoff = time.time() - 900
    rows = [x for x in live.values() if x.get("last_seen") and datetime.fromisoformat(x["last_seen"]).timestamp() >= cutoff]
    rows.sort(key=lambda x: x.get("last_seen") or "", reverse=True)
    return {"aircraft":rows,"count":len(rows),"airborne":sum(not x["on_ground"] for x in rows),"source":feed_source,"updated_at":utc(time.time() - (time.monotonic()-last_refresh)) if last_refresh else None}

@app.get("/api/search")
async def search(q: str = Query(min_length=2, max_length=80)):
    term = q.strip().lower()
    people = []
    for person in PEOPLE:
        names = [person["name"], *person["aliases"]]
        matched = any(term in n.lower() or n.lower() in term for n in names)
        aircraft_match = [a for a in person["aircraft"] if term in a["reg"].lower()]
        if matched or aircraft_match:
            people.append({**person,"source_url":person.get("source_url", PEOPLE_SOURCE),"association":"Publicly reported association","aircraft":[{**a,"live_seen":any((x.get("reg") or "").upper()==a["reg"] for x in live.values())} for a in person["aircraft"]]})
    aircraft = [a for a in live.values() if any(term in str(a.get(k) or "").lower() for k in ("reg","hex","type_code","type","operator","callsign"))]
    # Try the live aggregator's registration endpoint before the slower
    # registry lookup. This also works for international registrations.
    if not aircraft and len(term) >= 3 and any(ch.isdigit() for ch in term):
        try:
            payload = await fetch_path("/v2/reg/" + term.upper())
            now_ms = float(payload.get("now") or time.time() * 1000)
            aircraft = [item for raw in payload.get("ac", []) if (item := normalize(raw, now_ms))]
        except Exception as exc:
            log.info("No current ADS-B registration result for %s: %s", term, exc)
    # adsb.fi uses a different public registration endpoint from adsb.lol.
    if not aircraft and len(term) >= 3 and any(ch.isdigit() for ch in term) and client:
        try:
            rr = await client.get("https://opendata.adsb.fi/api/v2/registration/" + term.upper())
            if rr.status_code == 200:
                payload = rr.json()
                now_raw = float(payload.get("now") or time.time() * 1000)
                now_ms = now_raw if now_raw > 1_000_000_000_000 else now_raw * 1000
                aircraft = [item for raw in payload.get("ac", []) if (item := normalize(raw, now_ms))]
        except Exception as exc:
            log.info("adsb.fi registration lookup did not return a live position for %s: %s", term, exc)
    # Registry lookup still provides aircraft details when there is no current signal.
    if not aircraft and len(term) >= 3 and any(ch.isdigit() for ch in term):
        try:
            async with httpx.AsyncClient(timeout=15) as registry:
                rr = await registry.get("https://api.adsbdb.com/v0/aircraft/" + term.upper())
                if rr.status_code == 200:
                    record = rr.json().get("response", {}).get("aircraft", {})
                    if record:
                        aircraft = [{
                            "hex": (record.get("mode_s") or "").lower(),
                            "reg": record.get("registration") or term.upper(),
                            "type_code": record.get("icao_type"),
                            "type": record.get("type") or record.get("manufacturer"),
                            "operator": record.get("registered_owner"),
                            "lat": None, "lon": None, "alt_ft": None, "gs": None,
                            "on_ground": None, "last_seen": None,
                            "registry": record, "source": "ADSBdb aircraft registry"
                        }]
        except Exception as exc:
            log.warning("Registry lookup failed for %s: %s", term, exc)
    return {"people":people,"aircraft":aircraft}

@app.get("/api/people")
async def people():
    return {"people":[{**p,"source_url":p.get("source_url", PEOPLE_SOURCE),"association":"Publicly reported association"} for p in PEOPLE]}

@app.get("/api/aircraft/{hex}")
async def get_aircraft(hex: str):
    item = live.get(hex.lower())
    if item:
        return item
    try:
        payload = await fetch_path("/v2/hex/" + hex.lower())
        now_ms = float(payload.get("now") or time.time()*1000)
        result = [x for raw in payload.get("ac",[]) if (x:=normalize(raw,now_ms))]
        return result[0] if result else {"detail":"No recent ADS-B position found"}
    except Exception:
        return {"detail":"Aircraft not found in the current feed"}

@app.get("/api/history/{registration}")
async def get_history(registration: str, limit: int = Query(default=200, ge=1, le=1000)):
    reg = registration.strip().upper()
    cached = history_cache.get(reg)
    if cached and time.monotonic() - cached[0] < 1800:
        return cached[1]
    # Resolve the registration to its Mode-S hex using the public aircraft registry.
    aircraft_record = {}
    try:
        async with httpx.AsyncClient(timeout=15) as registry:
            rr = await registry.get("https://api.adsbdb.com/v0/aircraft/" + reg)
            if rr.status_code == 200:
                aircraft_record = rr.json().get("response", {}).get("aircraft", {}) or {}
    except Exception as exc:
        log.warning("Optional registry enrichment failed for %s: %s", reg, exc)
    hex_ = (aircraft_record.get("mode_s") or "").lower()
    try:
        assert history_client
        dr = await history_client.get("/data-range")
        dr.raise_for_status()
        date_range = dr.json()
        last_date = datetime.strptime(date_range["last_date"], "%Y-%m-%d").date()
        first_date = datetime.strptime(date_range["first_date"], "%Y-%m-%d").date()
        end_date = last_date + timedelta(days=1)
        start_date = first_date
        request_body = {
            "match":{"registration_prefix":reg},
            "limit":min(limit,1000),
            "include_path":False,
            "window_days":7,
            "start_from":start_date.isoformat()+"T00:00:00Z",
            "end_date":end_date.isoformat()+"T00:00:00Z"
        }
        results = []
        for _ in range(120):
            response = await history_client.post("/query", json=request_body)
            response.raise_for_status()
            page = response.json()
            results.extend(page.get("flights", []))
            if len(results) >= limit:
                break
            cursor = page.get("cursor")
            if cursor:
                request_body["cursor"] = cursor
                continue
            # The archive API advances in seven-day windows. Once a window is
            # exhausted, use its window_from as the next exclusive end date.
            window_from = page.get("window_from")
            if not window_from or window_from <= request_body["start_from"]:
                break
            request_body.pop("cursor", None)
            request_body["end_date"] = window_from
        results.sort(key=lambda row: row.get("start_ts") or "", reverse=True)
        result = {
            "registration":reg,
            "hex":hex_ or None,
            "aircraft":aircraft_record,
            "flights":[add_route_cities(row) for row in results[:limit]],
            "archive_start":start_date.isoformat(),
            "archive_end":last_date.isoformat(),
            "note":"Historical archive coverage ends "+last_date.isoformat()+". This is ADS-B-observed activity, not a complete record of every flight."
        }
        history_cache[reg] = (time.monotonic(), result)
        return result
    except Exception as exc:
        log.warning("Historical archive query failed for %s: %s", reg, exc)
        return {"registration":reg,"hex":hex_,"aircraft":aircraft_record,"flights":[],"note":"Historical archive is temporarily unavailable: "+str(exc)}

@app.get("/api/flights")
async def get_flights():
    # The Flight log tab should show actual archived observations, not only
    # flights inferred after this Render process started.
    try:
        assert history_client
        response = await history_client.post("/query", json={
            "limit": 200,
            "include_path": False,
            "window_days": 7
        })
        response.raise_for_status()
        page = response.json()
        rows = page.get("flights", [])
        return {
            "flights": [add_route_cities(row) for row in rows],
            "source": "adsb.aero historical ADS-B archive",
            "window_from": page.get("window_from"),
            "note": "Latest archived flight records. Search an aircraft registration to see its longer history."
        }
    except Exception as exc:
        log.warning("Historical flight log query failed: %s", exc)
        rows = list(flights) + list(active.values())
        return {
            "flights": rows[:200],
            "source": "Local live observations",
            "note": "The historical flight log is temporarily unavailable. Showing only observations collected since this service started."
        }
