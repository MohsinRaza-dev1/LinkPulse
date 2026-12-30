import os
import time
import datetime
import asyncio
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from sqlalchemy.pool import NullPool
import httpx

DB_URL = os.environ.get("DATABASE_URL", "").strip()
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DB_URL.startswith("postgresql://"):
    DB_URL = DB_URL.replace("postgresql://", "postgresql+psycopg://", 1)

if not DB_URL:
    raise RuntimeError("DATABASE_URL environment variable is not set.")

engine = create_engine(DB_URL, poolclass=NullPool, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Monitor(Base):
    __tablename__ = "monitors"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    url = Column(String, nullable=False)
    is_up = Column(Boolean, default=True)
    status_code = Column(Integer, default=200)
    response_time_ms = Column(Float, default=0.0)
    speed_bps = Column(Float, default=0.0)
    logs = relationship("PingLog", back_populates="monitor", cascade="all, delete-orphan")

class PingLog(Base):
    __tablename__ = "ping_logs"
    id = Column(Integer, primary_key=True, index=True)
    monitor_id = Column(Integer, ForeignKey("monitors.id", ondelete="CASCADE"))
    ms = Column(Float)
    bps = Column(Float, default=0.0)
    is_up = Column(Boolean)
    timestamp = Column(String)
    monitor = relationship("Monitor", back_populates="logs")

app = FastAPI(title="LinkPulse API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_tables_ready = False

def ensure_tables():
    global _tables_ready
    if not _tables_ready:
        Base.metadata.create_all(bind=engine)
        _tables_ready = True

def get_db():
    ensure_tables()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class SiteCreate(BaseModel):
    name: str
    url: str

async def ping_url(url: str):
    clean = url.strip()
    if not clean.startswith(("http://", "https://")):
        clean = "https://" + clean
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        )
    }
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers=headers) as client:
            res = await client.get(clean)
            elapsed = max(time.perf_counter() - start, 0.001)
            ms = round(elapsed * 1000, 1)
            bits = max(len(res.content), 256) * 8
            bps = round(bits / elapsed, 1)
            return clean, res.status_code < 400, res.status_code, ms, bps
    except Exception:
        ms = round((time.perf_counter() - start) * 1000, 1)
        return clean, False, 0, ms, 0.0

def serialize_monitor(m: Monitor):
    recent_logs = sorted(m.logs, key=lambda x: x.id)[-15:]
    return {
        "id": m.id,
        "name": m.name,
        "url": m.url,
        "is_up": m.is_up,
        "status_code": m.status_code,
        "response_time_ms": m.response_time_ms,
        "speed_bps": m.speed_bps or 0.0,
        "history": [
            {"time": l.timestamp, "ms": l.ms, "bps": l.bps or 0.0, "is_up": l.is_up}
            for l in recent_logs
        ],
    }

def prune_old_logs(db: Session, monitor_id: int, keep: int = 20):
    old_ids = (
        db.query(PingLog.id)
        .filter(PingLog.monitor_id == monitor_id)
        .order_by(PingLog.id.desc())
        .offset(keep)
        .all()
    )
    if old_ids:
        db.query(PingLog).filter(PingLog.id.in_([row[0] for row in old_ids])).delete(synchronize_session=False)

@app.get("/")
@app.get("/health")
@app.get("/api/health")
def health_check():
    ensure_tables()
    return {"status": "ok", "database": "postgres"}

@app.post("/monitors")
@app.post("/api/monitors")
async def add_monitor(site: SiteCreate, db: Session = Depends(get_db)):
    if not site.name.strip() or not site.url.strip():
        raise HTTPException(status_code=400, detail="Name and URL are required")

    results = await asyncio.gather(
        ping_url(site.url),
        ping_url(site.url),
        ping_url(site.url),
    )
    clean_url, is_up, code, ms, bps = results[-1]

    item = Monitor(
        name=site.name.strip(),
        url=clean_url,
        is_up=is_up,
        status_code=code,
        response_time_ms=ms,
        speed_bps=bps,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    for _, r_up, _, r_ms, r_bps in results:
        db.add(PingLog(monitor_id=item.id, ms=r_ms, bps=r_bps, is_up=r_up, timestamp=now))

    db.commit()
    db.refresh(item)
    return serialize_monitor(item)

@app.get("/monitors")
@app.get("/api/monitors")
def get_monitors(db: Session = Depends(get_db)):
    items = db.query(Monitor).order_by(Monitor.id.desc()).all()
    return [serialize_monitor(m) for m in items]

@app.post("/monitors/{monitor_id}/check")
@app.post("/api/monitors/{monitor_id}/check")
async def recheck_monitor(monitor_id: int, db: Session = Depends(get_db)):
    item = db.query(Monitor).filter(Monitor.id == monitor_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Monitor not found")

    _, is_up, code, ms, bps = await ping_url(item.url)
    item.is_up = is_up
    item.status_code = code
    item.response_time_ms = ms
    item.speed_bps = bps
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    db.add(PingLog(monitor_id=item.id, ms=ms, bps=bps, is_up=is_up, timestamp=now))
    prune_old_logs(db, item.id, keep=20)
    db.commit()
    db.refresh(item)
    return serialize_monitor(item)

@app.delete("/monitors/{monitor_id}")
@app.delete("/api/monitors/{monitor_id}")
def delete_monitor(monitor_id: int, db: Session = Depends(get_db)):
    item = db.query(Monitor).filter(Monitor.id == monitor_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Monitor not found")
    db.delete(item)
    db.commit()
    return {"deleted": True}
