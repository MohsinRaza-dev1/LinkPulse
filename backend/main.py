import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
import httpx
import time
import datetime
import asyncio

DB_URL = os.environ.get("DATABASE_URL", "sqlite:///./linkpulse.db")
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DB_URL.startswith("sqlite") else {}
engine = create_engine(DB_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class Monitor(Base):
    __tablename__ = "monitors"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    url = Column(String)
    is_up = Column(Boolean, default=True)
    status_code = Column(Integer, default=200)
    response_time_ms = Column(Float, default=0.0)
    logs = relationship("PingLog", back_populates="monitor", cascade="all, delete-orphan")


class PingLog(Base):
    __tablename__ = "ping_logs"
    id = Column(Integer, primary_key=True, index=True)
    monitor_id = Column(Integer, ForeignKey("monitors.id"))
    ms = Column(Float)
    is_up = Column(Boolean)
    timestamp = Column(String)
    monitor = relationship("Monitor", back_populates="logs")


Base.metadata.create_all(bind=engine)

app = FastAPI(title="LinkPulse API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class SiteCreate(BaseModel):
    name: str
    url: str


async def ping_url(url: str):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=headers) as client:
            res = await client.get(url)
            ms = round((time.perf_counter() - start) * 1000, 1)
            return url, res.status_code < 400, res.status_code, ms
    except Exception:
        ms = round((time.perf_counter() - start) * 1000, 1)
        return url, False, 0, ms


def serialize_monitor(m: Monitor):
    recent_logs = sorted(m.logs, key=lambda x: x.id)[-15:]  # Last 15 pings
    return {
        "id": m.id,
        "name": m.name,
        "url": m.url,
        "is_up": m.is_up,
        "status_code": m.status_code,
        "response_time_ms": m.response_time_ms,
        "history": [{"time": l.timestamp, "ms": l.ms, "is_up": l.is_up} for l in recent_logs],
    }


@app.post("/api/monitors")
async def add_monitor(site: SiteCreate, db: Session = Depends(get_db)):
    clean_url, is_up, code, ms = await ping_url(site.url)
    item = Monitor(
        name=site.name,
        url=clean_url,
        is_up=is_up,
        status_code=code,
        response_time_ms=ms,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    # Record 3 real sequential live pings so each monitor starts with its own distinct graph
    for i in range(3):
        if i > 0:
            await asyncio.sleep(0.35)
            _, is_up, code, ms = await ping_url(clean_url)
        now = datetime.datetime.now().strftime("%H:%M:%S")
        db.add(PingLog(monitor_id=item.id, ms=ms, is_up=is_up, timestamp=now))

    item.is_up = is_up
    item.status_code = code
    item.response_time_ms = ms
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
    if item:
        _, is_up, code, ms = await ping_url(item.url)
        item.is_up = is_up
        item.status_code = code
        item.response_time_ms = ms
        now = datetime.datetime.now().strftime("%H:%M:%S")
        db.add(PingLog(monitor_id=item.id, ms=ms, is_up=is_up, timestamp=now))
        db.commit()
        db.refresh(item)
        return serialize_monitor(item)
    return {}


@app.delete("/api/monitors/{monitor_id}")
def delete_monitor(monitor_id: int, db: Session = Depends(get_db)):
    db.query(Monitor).filter(Monitor.id == monitor_id).delete()
    db.commit()
    return {"deleted": True}
