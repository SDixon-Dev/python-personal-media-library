# ==============================================================
# ROUTER: POSTERS — serves poster images from disk at /posters/{filename}
# ==============================================================

"""Serves poster images from disk at /posters/{filename}.

This is mounted WITHOUT the /api prefix in main.py (unlike every other
router) because poster URLs go straight into `<img src="...">` tags in the
frontend, so keeping them short and prefix-free is simpler than routing
image requests through /api too.
"""

from pathlib import Path

from fastapi import APIRouter, Response
from fastapi.responses import FileResponse

from backend.config import settings

router = APIRouter(tags=["posters"])

# Shown instead of a broken image whenever a film has no poster on disk yet.
_PLACEHOLDER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="300" height="450" viewBox="0 0 300 450">
<rect width="300" height="450" fill="#2a2a33"/>
<text x="150" y="215" text-anchor="middle" font-family="sans-serif" font-size="16" fill="#8a8a96">No Poster</text>
<text x="150" y="240" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#6a6a76">Available</text>
</svg>"""


@router.get("/posters/{filename}")
def get_poster(filename: str) -> Response:
    """Returns the poster file if it exists, otherwise the placeholder SVG above."""
    # Strip any directory components so a crafted filename can't escape poster_folder.
    safe_name = Path(filename).name
    file_path = settings.poster_folder / safe_name

    if file_path.is_file():
        return FileResponse(file_path)

    return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml")
