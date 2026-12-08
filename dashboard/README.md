# TrustCore AI Dashboard (React + Vite)

Screens: Overview (summary, run a scenario), Decisions, Decision detail (with history),
Escalation queue (human approve/reject) and review history. Light and dark mode.

## Run

1. Install Node.js 18 or newer (the LTS version from https://nodejs.org).
2. Start the API from the project root (first terminal):
   `python -m uvicorn backend.main:create_app --factory --reload`
3. Start the dashboard (second terminal, in this folder):
   ```
   npm install
   npm run dev
   ```
4. Open http://localhost:5173

The dashboard must run on port 5173, because the API only allows that origin (CORS).
If the API is elsewhere, copy `.env.example` to `.env` and change `VITE_API_URL`.
