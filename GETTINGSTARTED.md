# TrustCore AI: Getting Started

How to download, run and try the full application (orchestration and decision control,
the Confidence Intelligence Engine, the API and the dashboard) on your own computer.
Works on Windows, macOS and Linux. Everything runs locally on simulated data, and
no real operational action is ever executed.

## 1. What you need

| Tool | Version | Check with |
|---|---|---|
| Git | any recent | `git --version` |
| Python | 3.10 or newer | `python --version` (on Windows you can also use `py --version`) |
| Node.js | 18 or newer (LTS recommended, from https://nodejs.org) | `node --version` |

## 2. Download the code

The complete application, including both parts, is on the `integration` branch.

```
git clone https://github.com/Meghna2508/TrustCore-AI.git
cd TrustCore-AI
git checkout integration
```

Check that you are on the right branch and that the confidence engine is there:

```
git branch --show-current        # should print: integration
```

The folder should contain `agents/`, `backend/`, `confidence_engine/`, `dashboard/`,
`decision_engine/`, `shared/` and `tests/`.

## 3. Install the Python packages

A virtual environment keeps the packages separate from the rest of your system.

**Windows (PowerShell)**
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If PowerShell refuses to run the activate script, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first and try again.

**macOS / Linux**
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You should see `(.venv)` at the start of your prompt while it is active.

## 4. Check that everything works

Run these from the project folder (the one that contains `demo.py`):

```
python -m pytest -q
python demo.py
```

- The tests should all pass (200 at the time of writing; the number grows as tests are added).
- `demo.py` should print `Confidence engine: ConfidenceEngine`, one line per scenario, and end with
  `7/7 scenarios behaved as expected`.

Use `python -m pytest`, not just `pytest`, so Python can find the project's modules.

## 5. Start the application

You need **two terminals**, both opened in the project folder.

**Terminal 1: the API**
```
python -m uvicorn backend.main:create_app --factory --reload
```
(Activate the virtual environment first if it is a new terminal.) Leave it running.
Interactive API docs: http://127.0.0.1:8000/docs

**Terminal 2: the dashboard**
```
cd dashboard
npm install
npm run dev
```
Open http://localhost:5173 in your browser. The first `npm install` takes a minute.

## 6. Try it

1. On the **Overview** page, click **Run** next to `industrial`. You land on the decision detail:
   confidence is high, but the decision is `HUMAN_ESCALATION` because the action is safety-critical.
   Confidence alone never authorizes a high-impact action.
2. Go back and run `routine` (it ends in `ANSWER`), `cyber` (`VERIFY`), `outage` (`SPECIALIST_REVIEW`),
   `contradictory` (`REASSESS`) and `no_evidence` (`CLARIFY`) and `adversarial` (`HUMAN_ESCALATION`, via a security finding). Then look at the **Security** and **Analytics** pages.
3. Open **Escalations**, press **Approve** or **Reject**, enter your name and a note, and confirm.
   The review appears in the history. Nothing is executed; it is only recorded.
4. Open **Decisions** to see the audit trail. Running the same scenario again adds a new revision.
5. Use the **Dark mode** button at the top right to switch themes.

## 7. Everyday tasks

| Task | How |
|---|---|
| Get the latest changes | `git pull` (on the `integration` branch) |
| Reset the demo data | Stop the API, delete `trustcore_audit.db`, start the API again |
| Run without the confidence engine | `python demo.py --engine stub`, or set `TRUSTCORE_ENGINE=stub` before starting the API |
| Stop a server | Press `Ctrl+C` in its terminal |
| Run only the confidence engine's tests | `python -m pytest tests/test_adversarial.py tests/test_confidence.py tests/test_dependencies.py tests/test_trust.py -q` |

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognized (Windows) | Use `py` instead of `python`, or reinstall Python and tick "Add Python to PATH" |
| `ModuleNotFoundError: No module named 'pydantic'` (or `fastapi`) | The virtual environment is not active, or packages are not installed: activate it and run `pip install -r requirements.txt` |
| `ModuleNotFoundError: No module named 'shared'` or `'agents'` | You are not in the project folder, or you ran `pytest` instead of `python -m pytest` |
| `Package 'confidence_engine' not found` | You are on the wrong branch. Run `git checkout integration`, or use `--engine stub` |
| Dashboard says "Cannot reach the API" | The API is not running. Start Terminal 1 and press Retry |
| Browser console shows a CORS error | The dashboard must run on port 5173. Close whatever else uses that port and restart `npm run dev` (it refuses to use another port on purpose) |
| `Address already in use` for port 8000 | Another program uses port 8000. Stop it, or start the API with `--port 8001` and put `VITE_API_URL=http://127.0.0.1:8001` in `dashboard/.env` |
| `npm install` fails or complains about the Node version | Install the current LTS version of Node.js and run it again |
| Everything looks empty | No scenario has been run yet. Click Run on the Overview page |

## 9. Where to read more

`README.md` explains the design: the decision rules, the risk engine, the data contract with the
confidence engine, the audit log, the API and the known limits.