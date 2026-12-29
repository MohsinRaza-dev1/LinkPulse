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

RAW_DB_URL = os.environ.get("DATABASE_URL", "").strip()

if not RAW_DB_URL:
    DB_URL = "sqlite:////tmp/linkpulse.db" if os.environ.get("VERCEL") else "sqlite:///./linkpulse.db"
else:
    DB_URL = RAW_DB_URL.replace("postgres://", "postgresql://", 1)
    if "supabase.com" in DB_URL and "sslmode=" not in DB_URL:
        sep = "&" if "?" in DB_URL else "?"
        DB_URL = f"{DB_URL}{sep}sslmode=require"

if DB_URL.startswith("sqlite"):
    engine = create_engine(DB_URL, connect_args={"check_same_thread": False})
else:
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
    logs = relationship("PingLog", back_populates="monitor", cascade="all, delete-orphan")

class PingLog(Base):
    __tablename__ = "ping_logs"
    id = Column(Integer, primary_key=True, index=True)
    monitor_id = Column(Integer, ForeignKey("monitors.id", ondelete="CASCADE"))
    ms = Column(Float)
    is_up = Column(Boolean)
    timestamp = Column(String)
    monitor = relationship("Monitor", back_populates="logs")

app = FastAPI(title="LinkPulse API", docs_url="/api/docs", openapi_url="/api/openapi.json")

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
        async with httpx.AsyncClient(timeout=3.5, follow_redirects=True, headers=headers) as client:
            res = await client.get(clean)
            ms = round((time.perf_counter() - start) * 1000, 1)
            return clean, res.status_code < 400, res.status_code, ms
    except Exception:
        ms = round((time.perf_counter() - start) * 1000, 1)
        return clean, False, 0, ms

def serialize_monitor(m: Monitor):
    recent_logs = sorted(m.logs, key=lambda x: x.id)[-15:]
    return {
        "id": m.id,
        "name": m.name,
        "url": m.url,
        "is_up": m.is_up,
        "status_code": m.status_code,
        "response_time_ms": m.response_time_ms,
        "history": [{"time": l.timestamp, "ms": l.ms, "is_up": l.is_up} for l in recent_logs],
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
@app.get("/api/health")
def health_check():
    try:
        ensure_tables()
        return {
            "status": "ok",
            "database": "postgres" if not DB_URL.startswith("sqlite") else "sqlite",
        }
    except Exception as e:
        return {
            "status": "db_error",
            "database": "postgres" if not DB_URL.startswith("sqlite") else "sqlite",
            "error": str(e),
        }

@app.post("/api/monitors")
async def add_monitor(site: SiteCreate, db: Session = Depends(get_db)):
    if not site.name.strip() or not site.url.strip():
        raise HTTPException(status_code=400, detail="Name and URL are required")

    results = await asyncio.gather(
        ping_url(site.url),
        ping_url(site.url),
        ping_url(site.url),
    )
    clean_url, is_up, code, ms = results[-1]

    item = Monitor(
        name=site.name.strip(),
        url=clean_url,
        is_up=is_up,
        status_code=code,
        response_time_ms=ms,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    for _, r_up, _, r_ms in results:
        db.add(PingLog(monitor_id=item.id, ms=r_ms, is_up=r_up, timestamp=now))

    db.commit()
    db.refresh(item)
    return serialize_monitor(item)

@app.get("/api/monitors")
def get_monitors(db: Session = Depends(get_db)):
    items = db.query(Monitor).order_by(Monitor.id.desc()).all()
    return [serialize_monitor(m) for m in items]

@app.post("/api/monitors/{monitor_id}/check")
async def recheck_monitor(monitor_id: int, db: Session = Depends(get_db)):
    item = db.query(Monitor).filter(Monitor.id == monitor_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Monitor not found")

    _, is_up, code, ms = await ping_url(item.url)
    item.is_up = is_up
    item.status_code = code
    item.response_time_ms = ms
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    db.add(PingLog(monitor_id=item.id, ms=ms, is_up=is_up, timestamp=now))
    prune_old_logs(db, item.id, keep=20)
    db.commit()
    db.refresh(item)
    return serialize_monitor(item)

@app.delete("/api/monitors/{monitor_id}")
def delete_monitor(monitor_id: int, db: Session = Depends(get_db)):
    item = db.query(Monitor).filter(Monitor.id == monitor_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Monitor not found")
    db.delete(item)
    db.commit()
    return {"deleted": True}
