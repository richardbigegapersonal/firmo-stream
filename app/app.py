import os, json, time, random, threading, datetime
from typing import List
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from pathlib import Path

from .painpoints import INDUSTRY_PAINPOINTS

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
CURRENT_FILE = DATA_DIR / "current.json"
STREAM_FILE = DATA_DIR / "stream.ndjson"

WRITE_LOCK = threading.Lock()
STOP_EVENT = threading.Event()

COMPANY_WORDS = [
    "Nimbus", "Vertex", "Quanta", "Auralis", "Trappez", "DataForge", "Bluemont",
    "Cinder", "Onyx", "Helix", "Cortex", "Aurora", "Atlas", "Vector", "Pioneer"
]
CITIES = ["Austin, TX", "Chicago, IL", "San Francisco, CA", "Seattle, WA", "New York, NY", "Atlanta, GA"]
REGIONS = ["US-East", "US-West", "US-Central", "EU-West", "APAC"]
TECHS = ["Python", "R", "Spark", "dbt", "Airflow", "AWS", "GCP", "Azure", "Kafka", "Snowflake", "Postgres", "Redis"]

INDUSTRIES = list(INDUSTRY_PAINPOINTS.keys())

class FirmoRecord(BaseModel):
    timestamp: str = Field(..., description="ISO-8601 timestamp, UTC")
    company: str
    website: str
    industry: str
    employee_count: int
    revenue_range: str
    hq_city: str
    region: str
    tech_stack: List[str]
    business_line: str
    pain_points: List[str]
    intent_score: float

def _random_company() -> str:
    import random
    a = random.choice(COMPANY_WORDS)
    b = random.choice(["Labs", "Tech", "Systems", "Dynamics", "Logix", "Analytics", "AI"])
    suffix = random.choice(["", "", "", f"-{random.randint(10,99)}"])
    return f"{a} {b}{suffix}"

def _revenue_range() -> str:
    ranges = ["<$5M", "$5M-$20M", "$20M-$50M", "$50M-$200M", "$200M-$1B", ">$1B"]
    return random.choice(ranges)

def _business_line(industry: str) -> str:
    options = {
        "Retail": ["E-Commerce", "Stores", "Marketplace", "Wholesale"],
        "Fintech": ["Payments", "Lending", "Wealth", "Insurance"],
        "Healthcare": ["Provider", "Payer", "Pharma", "MedTech"],
        "SaaS": ["DevTools", "Collaboration", "Security", "Data"],
        "Manufacturing": ["Discrete", "Process", "Automotive", "Electronics"],
        "Logistics": ["Parcel", "Freight", "3PL", "Cold Chain"]
    }
    return random.choice(options.get(industry, ["General"]))

def _website(name: str) -> str:
    slug = "".join(ch.lower() for ch in name if ch.isalnum())
    tld = random.choice([".com", ".io", ".ai"])
    return f"https://www.{slug}{tld}"

def _pick_techs():
    return random.sample(TECHS, k=random.randint(3, 7))

def _record() -> FirmoRecord:
    industry = random.choice(INDUSTRIES)
    pains = INDUSTRY_PAINPOINTS[industry]
    company = _random_company()
    rec = FirmoRecord(
        timestamp=datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).isoformat(),
        company=company,
        website=_website(company),
        industry=industry,
        employee_count=int(max(2, round(abs(random.gauss(200, 300))))),
        revenue_range=_revenue_range(),
        hq_city=random.choice(CITIES),
        region=random.choice(REGIONS),
        tech_stack=_pick_techs(),
        business_line=_business_line(industry),
        pain_points=random.sample(pains, k=min(len(pains), random.randint(2,4))),
        intent_score=round(min(1.0, max(0.0, random.random() * 0.7 + 0.15)), 3),
    )
    return rec

def _atomic_write_json(path: Path, payload):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":" ))
    os.replace(tmp, path)

def _append_ndjson(path: Path, payload):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")

def generator_loop(min_ms: int = 5, max_ms: int = 50):
    while not STOP_EVENT.is_set():
        rec = _record().model_dump()
        with WRITE_LOCK:
            _atomic_write_json(CURRENT_FILE, rec)
            _append_ndjson(STREAM_FILE, rec)
        delay_s = random.uniform(min_ms/1000.0, max_ms/1000.0)
        time.sleep(delay_s)

app = FastAPI(title="Firmo Stream", version="1.0.0", description="Continuously refreshed firmographic JSON feed")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def _startup():
    t = threading.Thread(target=generator_loop, kwargs={"min_ms": int(os.getenv("MIN_MS", "5")), "max_ms": int(os.getenv("MAX_MS", "50"))}, daemon=True)
    t.start()

@app.on_event("shutdown")
def _shutdown():
    STOP_EVENT.set()

@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok"

@app.get("/current")
def get_current():
    if not CURRENT_FILE.exists():
        raise HTTPException(status_code=404, detail="No data yet")
    with open(CURRENT_FILE, "r", encoding="utf-8") as f:
        return JSONResponse(json.load(f))

@app.get("/stream")
def get_stream(tail: int = 100):
    if not STREAM_FILE.exists():
        raise HTTPException(status_code=404, detail="No stream yet")
    with open(STREAM_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    lines = lines[-tail:] if tail > 0 else lines
    records = [json.loads(x) for x in lines]
    return JSONResponse(records)

@app.get("/download/current.json")
def download_current():
    if not CURRENT_FILE.exists():
        raise HTTPException(status_code=404, detail="No data yet")
    return FileResponse(CURRENT_FILE)

@app.get("/download/stream.ndjson")
def download_stream():
    if not STREAM_FILE.exists():
        raise HTTPException(status_code=404, detail="No stream yet")
    return FileResponse(STREAM_FILE)


@app.get("/one-line", response_class=PlainTextResponse)
def get_one_line():
    """Return the latest JSON as a single compact line (minified), text/plain."""
    if not CURRENT_FILE.exists():
        raise HTTPException(status_code=404, detail="No data yet")
    with open(CURRENT_FILE, "r", encoding="utf-8") as f:
        # The file is already minified via atomic writer; but ensure no whitespace
        import json as _json
        try:
            payload = _json.load(f)
        except Exception:
            raise HTTPException(status_code=503, detail="Data is being refreshed, try again")
    return _json.dumps(payload, separators=(",", ":"))
