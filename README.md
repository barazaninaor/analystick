# Analystick

Type a stock symbol and get a full analysis. Every section links to a lesson on the Knowledge page.

- `backend/`: Python (FastAPI). Collects data from Yahoo Finance, SEC EDGAR, Finviz, the US Treasury and Damodaran's tables, then calculates everything.
- `frontend/`: React (Vite, TypeScript). The lessons are in `frontend/src/knowledge/`.
- Login: the same account as Nalpha. The server reads the `users` table of the Nalpha database (`DATABASE_URL`) and never writes to it. Set the login itself in Nalpha. Results are cached for a short time; your checklist answers stay in your browser.
- `docs/` is private study material. It is excluded from git and from the Docker image.

## Run it

First time:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
```

`.env` needs `DATABASE_URL`, the same value as in Nalpha. It is never pushed to git.

Then build the site and start it on http://localhost:8010:

```powershell
npm --prefix frontend run build
backend/.venv/Scripts/python -m uvicorn app.main:app --app-dir backend --port 8010 --env-file .env
```

While changing the frontend, also run `npm --prefix frontend run dev` and open http://localhost:5180.

## Test

```powershell
cd backend; .venv/Scripts/python -m pytest
npm --prefix ../frontend test
```

The company list behind the search suggestions refreshes itself: GitHub downloads it from the SEC every Sunday, checks it,
publishes it and commits it. Run `git pull` before you change code. To refresh at once: GitHub, Actions, "Publish site to GitHub Pages", Run workflow.
The model portfolios are listed in `backend/app/portfolio_list.py` (funds) and `stock_list.py` (stocks). `python -m app.portfolios` (inside `backend`) stores fresh monthly prices for them;
the server also updates itself after every completed month. After adding a symbol, run it once.
`python -m app.reference` (inside `backend`) refreshes the stored copy of the market tables, used when the live pages are down.

## Deploy

- **Site:** GitHub Pages, https://barazaninaor.github.io/analystick/. Every push to `main` publishes it (`.github/workflows/pages.yml`).
- **Python server:** one free Render web service, described by `render.yaml`. The site calls it at the `VITE_API_URL` set in the workflow, and the server accepts the site through `ALLOWED_ORIGINS`. `DATABASE_URL` is set by hand in Render (Environment); without it nobody can log in.

A free server sleeps when unused, so the first analysis can take about a minute longer. Yahoo sometimes blocks cloud servers;
the server then uses Finviz and SEC data where it can and shows a note. For the fullest data run it on your computer.

For learning only. Not investment advice.
