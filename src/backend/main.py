# ==============================================================
# MAIN — FastAPI app entry point: wires routers, serves the frontend
# ==============================================================

"""App entry point - this is the file `uvicorn backend.main:app` runs.

All it does is: create the FastAPI app, wire in each router (one per group
of related endpoints - films, editions, search, scan, posters), and serve
the frontend (the `frontend/` folder's static files, plus index.html for
the homepage). There's no business logic here - that all lives in
services/*.py, called from routers/*.py.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.db import init_db
from backend.routers import editions, films, posters, scan, search

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts up (everything before `yield`) and
    once when it shuts down (everything after - there's nothing to do here).
    Creating the DB tables here means a fresh checkout "just works" on first
    run, with no separate migration step to remember."""
    init_db()
    yield


app = FastAPI(title="Personal Media Library", lifespan=lifespan)

# Every route a router defines is mounted under /api, e.g. films.py's "" route
# becomes GET /api/films. Posters are the exception - see posters.py for why.
app.include_router(films.router, prefix="/api")
app.include_router(editions.router, prefix="/api")
app.include_router(search.router, prefix="/api")
app.include_router(scan.router, prefix="/api")
app.include_router(posters.router)

# Serves everything under frontend/static/ (CSS, JS, icons) at /static/...
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """The homepage - just hands back the single index.html file. Everything
    after that is the frontend's own JS fetching data from the /api routes."""
    return FileResponse(FRONTEND_DIR / "index.html")
