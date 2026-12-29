# 💓 LinkPulse — Real-Time Website Uptime & Latency ECG Monitor

LinkPulse is a full-stack website health, uptime, and response-speed monitoring dashboard built with **Next.js** and **FastAPI**. Instead of static tables, it visualizes each monitored URL as a live, medical-grade **ECG pulse stream** whose beat rate, color, and waveform adapt dynamically to real server latency.

---

## ✨ Key Features
- **Live ECG Pulse Stream:** Custom HTML5 `<canvas>` oscilloscope rendering real-time latency spikes and heartbeat cadence (`BPM`) per monitored URL.
- **Dynamic Speed Classification:** Automatically categorizes live endpoints into `FAST` (`< 200 ms`), `MODERATE` (`200–500 ms`), `SLOW` (`> 500 ms`), or `DOWN / TIMEOUT`.
- **Independent Asynchronous Polling:** Each website streams and updates its own metrics independently without blocking other monitors.
- **Persistent Ping History:** Stores historical latency logs per monitor in SQLite via SQLAlchemy and computes rolling average response times.
- **Full CRUD Monitoring:** Add new endpoints, trigger instant manual pulse checks, pause/resume live streaming, or remove monitors cleanly.

---

## 🛠️ Tech Stack
- **Frontend:** Next.js (App Router), React, Tailwind CSS, Lucide Icons, HTML5 Canvas
- **Backend:** Python, FastAPI, Uvicorn, HTTPX (async HTTP client), SQLAlchemy, SQLite
- **Deployment Ready:** Configured for Vercel (Frontend) and Render/Railway/Vercel (Backend)

---

## 📂 Project Structure
```text
LinkPulse/
├── backend/
│   ├── main.py              # FastAPI endpoints, async pinger & SQLAlchemy models
│   └── requirements.txt     # Python dependencies
├── frontend/
│   ├── src/
│   │   └── app/
│   │       └── page.js      # Dashboard UI & live HTML5 Canvas ECG engine
│   └── package.json
├── .gitignore
└── README.md

git clone https://github.com
cd LinkPulse
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
cd frontend
npm install
npm run dev

🔌 API Endpoints


Method	Endpoint	Description
GET
	/api/monitors	Fetch all monitored URLs with their last 15 ping logs
POST
	/api/monitors	Add a new URL and run 3 live baseline latency pings
POST
	/api/monitors/{id}/check	Trigger a live ping check and record a new log
DELETE
	/api/monitors/{id}	Remove a monitor and its ping history


👨‍💻 Author

Mohsin Raza
• GitHub: @MohsinRaza-dev1
• Portfolio: mohsinrazakhan.vercel.app
---

### Step 3: Create the Repository on GitHub
1. Go to [GitHub](https://github.com "GitHub") and click **New** (or **+** → **New repository**).
2. Set **Repository name** to `LinkPulse`.
3. Keep it **Public** so you can showcase it on your portfolio and resume.
4. Leave **Add a README file**, **Add .gitignore**, and **Choose a license** unchecked (you already created them locally).
5. Click **Create repository**.

---

### Step 4: Push Your Code to GitHub (Terminal Commands)
Open your terminal in the **main root folder (`LinkPulse/`)**—not inside `backend` or `frontend`—and run these commands one by one:

```bash
# 1. Initialize Git in the root folder
git init

# 2. Verify tracked files (confirm venv/, node_modules/, and linkpulse.db are NOT listed)
git status

# 3. Stage all files
git add .

# 4. Commit with a clear message
git commit -m "Initial commit: LinkPulse real-time uptime and ECG latency monitor"

# 5. Switch branch name to main
git branch -M main

# 6. Connect your local repository to GitHub
git remote add origin https://github.com

# 7. Push to GitHub
git push -u origin main
