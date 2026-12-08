"""Public entity discovery, separate from job posting discovery.
Fixed official endpoints only; no redirects, credentials, or address publication.
FDIC branches use their coordinates; real-estate firms use Census ZIP-area
representative points (approximate, not address geocoding)."""
import csv
import io
import json
import math
import re
import zipfile
import requests
from datetime import datetime, timezone
from app.services.cache_service import get_json, set_json
from app.services.job_sources import employer_catalog

CENTER = (27.9475, -82.4584)  # downtown Tampa reference point
RADIUS = 25
CACHE_KEY = "local-employers:tampa:25:v8"
FDIC = "https://api.fdic.gov/banks/locations"
DBPR = "https://www2.myfloridalicense.com/sto/file_download/extracts/RealEstateCorpLicense.csv"
ZCTA = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2026/MapServer/2/query"

CU_BASE="https://creditunions.online/data/downloads/"
CU_MANIFEST=CU_BASE+"manifest.json"

OFR_FILES = {
    "Mortgage broker": "https://real.flofr.gov/Public/MBR/MortgageFirms_MBR-MBRB_Monthly.zip",
    "Mortgage lender": "https://real.flofr.gov/Public/MLD/MortgageFirms_MLD-MLDB_Monthly.zip",
    "Consumer finance": "https://real.flofr.gov/Public/CASFCF/CF_Business_Monthly.zip",
    "Sales finance": "https://real.flofr.gov/Public/CASFCF/SF_Business_Monthly.zip",
    "Securities and investment advisory (A-I)": "https://real.flofr.gov/Public/SECURITY/Firms_Branches_AI_Monthly.zip",
    "Securities and investment advisory (J-Z)": "https://real.flofr.gov/Public/SECURITY/Firms_Branches_JZ_Monthly.zip",
}

def distance_miles(lat, lon):
    a,b = map(math.radians,CENTER)
    c,d = map(math.radians,(float(lat),float(lon)))
    h = math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 3958.76*2*math.asin(math.sqrt(min(1,max(0,h))))

def _download(url, params=None, cap=32_000_000):
    if url not in {FDIC,DBPR,ZCTA,CU_MANIFEST,*OFR_FILES.values()} and not re.fullmatch(re.escape(CU_BASE)+r"ncua-(?:5300|branches)-[0-9]{4}-[0-9]{2}\.csv",url):
        raise ValueError("Unknown registry URL")
    with requests.Session() as session:
        session.trust_env=False
        with session.get(url,params=params,timeout=(10,60),allow_redirects=False,stream=True) as r:
            if 300<=r.status_code<400:
                raise ValueError("Registry redirect refused: "+("DBPR" if url==DBPR else "Census" if url==ZCTA else "FDIC"))
            r.raise_for_status()
            data=bytearray()
            for chunk in r.iter_content(65536):
                data.extend(chunk)
                if len(data)>cap:
                    raise ValueError("Registry payload too large")
            return bytes(data)

def fdic_banks():
    banks={}
    offset=0
    while True:
        data=json.loads(_download(FDIC,{"filters":"STALP:FL",
            "fields":"NAME,CERT,CITY,STALP,ZIP,LATITUDE,LONGITUDE","limit":1000,"offset":offset,"sort_by":"UNINUM","sort_order":"ASC","format":"json"}))
        records=data.get("data")
        if not isinstance(records,list):
            raise ValueError("Unexpected FDIC format")
        for item in records:
            row=item.get("data",{})
            try:
                lat,lon=float(row["LATITUDE"]),float(row["LONGITUDE"])
                dist=distance_miles(lat,lon)
            except (ValueError,TypeError,KeyError):
                continue
            if not math.isfinite(dist) or dist>RADIUS or not row.get("NAME") or not row.get("CERT"):
                continue
            key=str(row["CERT"])
            entry=banks.setdefault(key,{"name":row["NAME"],"category":"Bank","source":"FDIC","location_precision":"branch coordinates","distance_miles":round(dist,2),"local_offices":0})
            entry["local_offices"]+=1
            entry["distance_miles"]=min(entry["distance_miles"],round(dist,2))
        offset+=len(records)
        total=data.get("meta",{}).get("total")
        if not records or len(records)<1000 or (isinstance(total,int) and offset>=total):
            break
        if offset>=20000:
            raise ValueError("Unexpected registry pagination")
    if not banks:
        raise ValueError("FDIC statewide query yielded no local institutions")
    return list(banks.values())

def zip_points():
    # Census TIGERweb's documented ZIP-area internal points, queried over
    # an envelope wider than the 25-mile circle. Filter by distance later.
    result={}
    params={"where":"1=1","geometry":"-82.90,27.55,-82.00,28.35",
            "geometryType":"esriGeometryEnvelope","inSR":4326,
            "spatialRel":"esriSpatialRelIntersects",
            "outFields":"ZCTA5,INTPTLAT,INTPTLON","returnGeometry":"false",
            "f":"json","resultRecordCount":1000}
    data=json.loads(_download(ZCTA,params,cap=4_000_000))
    if data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("Incomplete Census ZIP-area query")
    for feature in data.get("features",[]):
        row=feature.get("attributes",{})
        try:
            code=str(row["ZCTA5"])
            lat,lon=float(row["INTPTLAT"]),float(row["INTPTLON"])
        except (KeyError,TypeError,ValueError):
            continue
        if len(code)==5 and code.isdigit() and math.isfinite(lat) and math.isfinite(lon):
            result[code]=(lat,lon)
    if len(result)<20 or "33602" not in result:
        raise ValueError("Incomplete Tampa ZIP-area reference points")
    return result

def real_estate_firms():
    try:
        points=zip_points()
    except Exception as exc:
        raise ValueError("Census ZIP lookup failed: "+type(exc).__name__) from exc
    firms={}
    try:
        data=_download(DBPR,cap=128_000_000).decode("utf-8-sig",errors="replace")
    except Exception as exc:
        raise ValueError("DBPR download failed: "+type(exc).__name__) from exc
    valid=0
    active_florida=0
    zip_matched=0
    for row in csv.reader(io.StringIO(data)):
        if len(row)<14:
            continue
        # Live DBPR extract uses labels such as "2502 Real Estate Corporation"
        # rather than bare numeric license codes.
        code=row[0].strip().split(maxsplit=1)
        if not code or code[0] not in {"2502","2503","2504"}:
            continue
        valid+=1
        if row[8].strip().upper()!="FL" or row[12].strip().upper() not in {"C","CURRENT"} or row[13].strip().upper() not in {"A","ACTIVE"}:
            continue
        active_florida+=1
        name=(row[1] or "").strip()
        point=points.get(row[9].strip()[:5])
        if not name or not point:
            continue
        zip_matched+=1
        dist=distance_miles(*point)
        if dist>RADIUS:
            continue
        key=" ".join(name.casefold().split())
        entry=firms.setdefault(key,{"name":name,"category":"Real estate business","source":"Florida DBPR","location_precision":"ZIP-area representative point; address unverified","distance_miles":round(dist,2),"local_offices":0})
        entry["local_offices"]+=1
        entry["distance_miles"]=min(entry["distance_miles"],round(dist,2))
    if not valid or not firms:
        raise ValueError(f"DBPR parser counts: licensed={valid}, active_florida={active_florida}, ZIP_matches={zip_matched}")
    return list(firms.values())

def credit_unions():
    """NCUA quarterly files republished by Credit Union Ledger (CC BY 4.0).
    Data attribution: https://creditunions.online/data/
    Join branch offices to charter records; use approximate ZIP-area points.
    """
    manifest=json.loads(_download(CU_MANIFEST,cap=1_000_000))
    datasets={x["name"]:x for x in manifest["datasets"]}
    charter_data=datasets["ncua-5300"]
    branch_data=datasets["ncua-branches"]
    if charter_data["as_of"]!=branch_data["as_of"]:
        raise ValueError("Mismatched credit union data quarters")
    def read(dataset,prefix):
        name=dataset["file_csv"]
        if not re.fullmatch(prefix+r"-[0-9]{4}-[0-9]{2}\.csv",name):
            raise ValueError("Unexpected dataset filename")
        rows=list(csv.DictReader(io.StringIO(_download(CU_BASE+name,cap=12_000_000).decode("utf-8-sig"))))
        if not rows or len(rows)!=int(dataset["rows"]):
            raise ValueError("Incomplete credit union data")
        return rows
    charters={row["charter"]:row["name_as_filed"] for row in read(charter_data,"ncua-5300")}
    points=zip_points()
    result={}
    for row in read(branch_data,"ncua-branches"):
        if row.get("state","").upper()!="FL":
            continue
        charter=row.get("charter")
        name=charters.get(charter)
        point=points.get(row.get("zip","")[:5])
        if not name or not point:
            continue
        dist=distance_miles(*point)
        if dist>RADIUS:
            continue
        entry=result.setdefault(charter,{"name":name,"category":"Credit union","source":"NCUA via Credit Union Ledger (creditunions.online)","source_url":"https://creditunions.online/data/","data_as_of":branch_data["as_of"],"location_precision":"ZIP-area representative point; address unverified","distance_miles":round(dist,2),"local_offices":0})
        entry["local_offices"]+=1
        entry["distance_miles"]=min(entry["distance_miles"],round(dist,2))
    if not result:
        raise ValueError("No local credit union records")
    return list(result.values())

def ofr_entities(category):
    """Business-only public registration downloads; never ingest individual loan originators."""
    points=zip_points()
    entities={}
    try:
        payload=_download(OFR_FILES[category],cap=48_000_000)
    except Exception as exc:
        raise ValueError("OFR archive download failed: "+type(exc).__name__) from exc
    aliases={
        "name":("businessname","legalname","companyname","firmname","licenseename","entityname","organizationname","registrantname","name"),
        "state":("businessstate","physicalstate","locationstate","addressstate","branchstate","state","statecode"),
        "zip":("businesszip","physicalzip","physicalzipcode","locationzip","branchzip","zipcode","zip","postalcode"),
        "status":("licensestatus","registrationstatus","currentstatus","statusdescription","licensestatusdescription","status"),
    }
    def norm(s):
        return re.sub(r"[^a-z0-9]","",str(s or "").lower())
    recognized=0
    active=0
    seen_columns=set()
    recognized_status=set()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for member in archive.infolist():
            if member.is_dir() or not member.filename.lower().endswith((".csv",".txt",".tsv")):
                continue
            if member.file_size>160_000_000:
                raise ValueError("OFR file exceeds decompression limit")
            with archive.open(member) as raw:
                content=raw.read().decode("utf-8-sig",errors="replace")
            try:
                dialect=csv.Sniffer().sniff(content[:10000],delimiters=",\t|")
            except csv.Error:
                dialect=csv.excel
            reader=csv.DictReader(io.StringIO(content),dialect=dialect)
            header={norm(h):h for h in (reader.fieldnames or [])}
            columns={k:next((header[x] for x in names if x in header),None) for k,names in aliases.items()}
            seen_columns.update(k for k,v in columns.items() if v)
            if not all(columns.values()):
                continue
            recognized+=1
            for row in reader:
                if str(row.get(columns["state"],"")).strip().upper() not in {"FL","FLORIDA"}:
                    continue
                status=norm(row.get(columns["status"]))
                if status in {"active","approved","approvedactive","licensed","registered","current","inactive","terminated","expired","withdrawn","pending"}:
                    recognized_status.add(status)
                if status not in {"active","approved","approvedactive","licensed","registered","current"}:
                    continue
                active+=1
                name=str(row.get(columns["name"],"")).strip()
                point=points.get(str(row.get(columns["zip"],"")).strip()[:5])
                if not name or not point:
                    continue
                dist=distance_miles(*point)
                if dist>RADIUS:
                    continue
                key=" ".join(name.casefold().split())
                entry=entities.setdefault(key,{"name":name,"category":category,"source":"Florida OFR","source_url":"https://flofr.gov/education/public-information/registration-data-download","location_precision":"ZIP-area representative point; address unverified","distance_miles":round(dist,2),"local_offices":0})
                entry["local_offices"]+=1
                entry["distance_miles"]=min(entry["distance_miles"],round(dist,2))
    if not recognized:
        raise ValueError("OFR recognized column types: "+",".join(sorted(seen_columns)))
    if not active:
        raise ValueError("OFR recognized Florida status categories: "+",".join(sorted(recognized_status)))
    return list(entities.values())

def discover_local_employers():
    previous=get_json(CACHE_KEY)
    if previous:
        return previous
    rows=[]
    statuses=[]
    loaders=[("FDIC",fdic_banks),("Florida DBPR",real_estate_firms),("NCUA via Credit Union Ledger",credit_unions)]
    loaders.extend(("Florida OFR / "+category,lambda category=category:ofr_entities(category)) for category in OFR_FILES)
    for source,loader in loaders:
        try:
            found=loader()
            rows.extend(found)
            statuses.append({"source":source,"status":"success","entities":len(found)})
        except Exception as exc:
            status={"source":source,"status":"failed","error_type":type(exc).__name__}
            # Only these fixed diagnostics are safe to log; never raw provider responses.
            if source=="Florida DBPR" and type(exc) is ValueError and str(exc).startswith(("Census ZIP lookup failed: ","DBPR download failed: ","DBPR parser counts: ")):
                status["diagnostic"]=str(exc)
            if source.startswith("Florida OFR / ") and type(exc) is ValueError and str(exc).startswith(("OFR archive download failed: ","OFR recognized column types: ","OFR recognized Florida status categories: ")):
                status["diagnostic"]=str(exc)
            statuses.append(status)
    boards={ " ".join(x["name"].casefold().split()) for group in employer_catalog().values() for x in group if isinstance(x,dict) and x.get("name") }
    for row in rows:
        row["catalog_name_match"]=" ".join(row["name"].casefold().split()) in boards
    result={"center":{"latitude":CENTER[0],"longitude":CENTER[1]},"radius_miles":RADIUS,
        "as_of":datetime.now(timezone.utc).isoformat(),"sources":statuses,
        "entities":sorted(rows,key=lambda x:(x["category"],x["name"].casefold())),
        "note":"Discovery only; license mailing addresses and ZIP-area locations are approximate. A local company is not evidence of a local job or an active hiring connector."}
    set_json(CACHE_KEY,result,86400 if all(x["status"]=="success" for x in statuses) else 21600)
    return result
