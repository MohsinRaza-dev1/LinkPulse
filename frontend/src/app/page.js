"use client";
import { useState, useEffect, useRef } from "react";
import { Activity, RefreshCw, Trash2, Plus, Radio, Gauge } from "lucide-react";

function getSpeedMeta(ms, isUp) {
  if (!isUp) {
    return {
      label: "DOWN / TIMEOUT",
      badgeClass: "bg-red-500/10 text-red-400 border-red-500/30",
      bpm: 0,
    };
  }
  if (ms < 200) {
    return {
      label: "FAST",
      badgeClass: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
      bpm: Math.round(95 - (ms / 200) * 20), // 75–95 BPM for fast sites
    };
  }
  if (ms <= 500) {
    return {
      label: "MODERATE",
      badgeClass: "bg-amber-500/10 text-amber-400 border-amber-500/30",
      bpm: Math.round(74 - ((ms - 200) / 300) * 18), // 56–74 BPM
    };
  }
  return {
    label: "SLOW",
    badgeClass: "bg-orange-500/10 text-orange-400 border-orange-500/30",
    bpm: Math.max(32, Math.round(55 - ((ms - 500) / 1000) * 20)), // 32–55 BPM
  };
}

function LiveEcgCanvas({ site }) {
  const canvasRef = useRef(null);
  const pulseQueueRef = useRef([]);
  const latestMsRef = useRef(site.response_time_ms);
  const isUpRef = useRef(site.is_up);
  const historyRef = useRef(site.history || []);
  const lastHistoryLenRef = useRef(0);

  useEffect(() => {
    latestMsRef.current = site.response_time_ms;
    isUpRef.current = site.is_up;
    historyRef.current = site.history || [];

    // Enqueue a real spike whenever new ping data arrives for THIS specific site
    const hist = site.history || [];
    const latestEntry = hist[hist.length - 1];
    const ms = latestEntry ? latestEntry.ms : site.response_time_ms;
    const up = latestEntry ? latestEntry.is_up : site.is_up;

    // Scale spike amplitude and width based on actual response speed
    const spikeHeight = up
      ? Math.min(Math.max(14 + (ms / 18), 16), 44)
      : 40;

    if (up) {
      if (ms < 200) {
        // Sharp, tight QRS complex for fast responses
        pulseQueueRef.current.push(0, 3, -5, spikeHeight, -spikeHeight * 0.4, 0, 5, 2, 0);
      } else if (ms <= 500) {
        // Medium width wave for moderate latency
        pulseQueueRef.current.push(0, 2, 4, -6, spikeHeight * 0.85, spikeHeight, -spikeHeight * 0.35, 0, 4, 7, 4, 1, 0);
      } else {
        // Wide, sluggish wave for slow responses
        pulseQueueRef.current.push(0, 2, 4, 5, -5, spikeHeight * 0.6, spikeHeight * 0.9, spikeHeight, -spikeHeight * 0.3, 0, 3, 6, 8, 6, 3, 1, 0);
      }
    } else {
      // Erratic flatline/fibrillation spike when site is down
      pulseQueueRef.current.push(0, -14, 22, -26, 18, -10, 4, 0);
    }

    lastHistoryLenRef.current = hist.length;
  }, [site.response_time_ms, site.is_up, site.history]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let animationId;

    const totalPoints = 220;
    const points = new Array(totalPoints).fill(0);

    // Pre-seed initial waveform from this site's actual history so each graph looks distinct on load
    const initialHistory = historyRef.current;
    initialHistory.forEach((entry, idx) => {
      const pos = Math.min(totalPoints - 15, (idx + 1) * Math.floor(totalPoints / (initialHistory.length + 1)));
      const amp = entry.is_up ? Math.min(Math.max(14 + entry.ms / 18, 16), 44) : 36;
      if (pos > 2 && pos < totalPoints - 3) {
        points[pos - 1] = -5;
        points[pos] = amp;
        points[pos + 1] = -amp * 0.35;
        points[pos + 2] = 4;
      }
    });

    let tick = 0;

    const render = () => {
      tick++;
      const currentMs = latestMsRef.current || 150;
      const currentUp = isUpRef.current;

      // Scroll speed adapts slightly to site responsiveness
      const frameStep = currentMs < 200 ? 2 : 3;

      if (tick % frameStep === 0) {
        points.shift();
        if (pulseQueueRef.current.length > 0) {
          points.push(pulseQueueRef.current.shift());
        } else {
          // Subtle live micro-jitter scaled by the site's actual latency
          const jitterScale = currentUp ? Math.min(Math.max(currentMs / 250, 0.6), 3.2) : 12;
          const baseline = (Math.random() - 0.5) * jitterScale;
          points.push(baseline);
        }
      }

      const w = canvas.width;
      const h = canvas.height;
      const midY = h * 0.58;
      const color = !currentUp
        ? "#ef4444"
        : currentMs < 200
        ? "#10b981"
        : currentMs <= 500
        ? "#f59e0b"
        : "#f97316";

      ctx.clearRect(0, 0, w, h);

      // Hairline background grid
      ctx.strokeStyle = "#1e293b";
      ctx.lineWidth = 0.5;
      for (let x = 0; x < w; x += 30) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
      for (let y = 0; y < h; y += 25) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }

      // Razor-thin glowing ECG waveform
      ctx.beginPath();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.25;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.shadowColor = color;
      ctx.shadowBlur = 6;

      const stepX = w / (totalPoints - 1);
      points.forEach((val, i) => {
        const x = i * stepX;
        const y = midY - val;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();

      // Pinpoint glowing tip dot
      const lastX = (totalPoints - 1) * stepX;
      const lastY = midY - points[points.length - 1];
      ctx.beginPath();
      ctx.fillStyle = "#ffffff";
      ctx.arc(lastX, lastY, 2, 0, Math.PI * 2);
      ctx.fill();

      ctx.shadowBlur = 0;
      animationId = requestAnimationFrame(render);
    };

    render();
    return () => cancelAnimationFrame(animationId);
  }, [site.id]);

  const history = site.history || [];
  const avgMs =
    history.length > 0
      ? Math.round(history.reduce((sum, item) => sum + item.ms, 0) / history.length)
      : Math.round(site.response_time_ms);

  const speedMeta = getSpeedMeta(site.response_time_ms, site.is_up);

  return (
    <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 relative overflow-hidden space-y-2">
      <div className="flex flex-wrap justify-between items-center gap-2 text-[11px] font-mono text-slate-400">
        <span className="flex items-center gap-2">
          <span className={`w-2 h-2 rounded-full ${site.is_up ? "bg-emerald-400 animate-ping" : "bg-red-500"}`} />
          LIVE PULSE • <strong className="text-slate-200">{speedMeta.bpm} BPM</strong>
        </span>

        <div className="flex items-center gap-3">
          <span className="text-slate-400">
            AVG: <strong className="text-slate-200">{avgMs} ms</strong>
          </span>
          <span className={`px-2 py-0.5 rounded border text-[10px] font-bold flex items-center gap-1 ${speedMeta.badgeClass}`}>
            <Gauge className="w-3 h-3" />
            {speedMeta.label} • {site.is_up ? `${site.response_time_ms} ms` : "TIMEOUT"}
          </span>
        </div>
      </div>

      <canvas ref={canvasRef} width={700} height={115} className="w-full h-28 rounded-lg block" />
    </div>
  );
}

export default function LinkPulse() {
  const [monitors, setMonitors] = useState([]);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [liveMode, setLiveMode] = useState(true);

  const API = `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/monitors`;

  const loadMonitors = async () => {
    try {
      const res = await fetch(API);
      if (res.ok) setMonitors(await res.json());
    } catch {
      console.log("Waiting for backend...");
    }
  };

  useEffect(() => {
    loadMonitors();
  }, []);

  useEffect(() => {
    if (!liveMode || monitors.length === 0) return;
    let active = true;

    const streamPings = async () => {
      while (active) {
        // Ping each site independently and update its own state as soon as it responds
        await Promise.all(
          monitors.map(async (m) => {
            try {
              const res = await fetch(`${API}/${m.id}/check`, { method: "POST" });
              if (res.ok && active) {
                const updatedSite = await res.json();
                setMonitors((prev) =>
                  prev.map((item) => (item.id === updatedSite.id ? updatedSite : item))
                );
              }
            } catch {
              // Ignore transient network hiccups during live polling
            }
          })
        );
        if (!active) break;
        await new Promise((r) => setTimeout(r, 1500));
      }
    };

    streamPings();
    return () => {
      active = false;
    };
  }, [liveMode, monitors.length]);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name || !url) return;
    setLoading(true);
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, url }),
      });
      if (res.ok) {
        setName("");
        setUrl("");
        await loadMonitors();
      }
    } catch (err) {
      console.error("Failed to add monitor:", err);
    } finally {
      setLoading(false);
    }
  };

  const handleRecheck = async (id) => {
    const res = await fetch(`${API}/${id}/check`, { method: "POST" });
    if (res.ok) {
      const updatedSite = await res.json();
      setMonitors((prev) =>
        prev.map((item) => (item.id === updatedSite.id ? updatedSite : item))
      );
    }
  };

  const handleDelete = async (id) => {
    await fetch(`${API}/${id}`, { method: "DELETE" });
    setMonitors((prev) => prev.filter((item) => item.id !== id));
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-6">
      <div className="max-w-4xl mx-auto space-y-6">
        <header className="flex flex-wrap justify-between items-center gap-4 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <Activity className="w-7 h-7 text-emerald-400" />
            <div>
              <h1 className="text-2xl font-bold tracking-tight">LinkPulse</h1>
              <p className="text-xs text-slate-400">Live Website Uptime, Pulse Rate & Response Speed Monitor</p>
            </div>
          </div>

          <button
            onClick={() => setLiveMode(!liveMode)}
            className={`flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-semibold border transition ${
              liveMode
                ? "bg-emerald-500/10 border-emerald-500/40 text-emerald-400"
                : "bg-slate-900 border-slate-700 text-slate-400"
            }`}
          >
            <Radio className={`w-3.5 h-3.5 ${liveMode ? "animate-ping" : ""}`} />
            {liveMode ? "Live Stream: ON" : "Live Stream: PAUSED"}
          </button>
        </header>

        <form onSubmit={handleAdd} className="flex flex-col sm:flex-row gap-3 bg-slate-900 p-4 rounded-xl border border-slate-800">
          <input
            type="text"
            placeholder="Site Name (e.g. Mohsin Portfolio)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="bg-slate-800 px-3 py-2 rounded-lg text-sm flex-1 outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <input
            type="text"
            placeholder="URL (e.g. mohsinrazakhan.vercel.app)"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            className="bg-slate-800 px-3 py-2 rounded-lg text-sm flex-1 outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="bg-emerald-500 hover:bg-emerald-600 text-slate-950 font-semibold px-4 py-2 rounded-lg text-sm flex items-center justify-center gap-1"
          >
            <Plus className="w-4 h-4" />
            {loading ? "Connecting..." : "Monitor"}
          </button>
        </form>

        <div className="space-y-4">
          {monitors.map((site) => (
            <div key={site.id} className="bg-slate-900 border border-slate-800 p-5 rounded-xl space-y-4">
              <div className="flex justify-between items-center">
                <div className="flex items-center gap-3">
                  <span className={`w-3 h-3 rounded-full ${site.is_up ? "bg-emerald-400 animate-pulse" : "bg-red-500"}`} />
                  <div>
                    <h2 className="font-semibold text-lg">{site.name}</h2>
                    <a href={site.url} target="_blank" rel="noreferrer" className="text-xs text-slate-400 hover:underline">
                      {site.url}
                    </a>
                  </div>
                </div>

                <div className="flex items-center gap-4">
                  <span className={`text-xs font-bold px-2.5 py-1 rounded ${site.is_up ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400"}`}>
                    {site.is_up ? `ONLINE • HTTP ${site.status_code}` : "OFFLINE"}
                  </span>

                  <button onClick={() => handleRecheck(site.id)} className="text-slate-400 hover:text-white p-1" title="Manual Pulse">
                    <RefreshCw className="w-4 h-4" />
                  </button>
                  <button onClick={() => handleDelete(site.id)} className="text-slate-400 hover:text-red-400 p-1" title="Remove">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <LiveEcgCanvas site={site} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
