from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.database import get_db, SessionLocal
from app.db.models import Link
from app.core.redis_client import get_cached_url, set_cached_url

router = APIRouter()


def _increment_clicks_by_code(short_code: str):
    """Background helper to increment clicks for a short_code using a fresh DB session."""
    db = SessionLocal()
    try:
        link = db.query(Link).filter(Link.short_code == short_code).first()
        if link:
            link.clicks += 1
            db.commit()
    finally:
        db.close()


@router.get("/{short_code}")
async def redirect(short_code: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    # Try cache first
    cached = get_cached_url(short_code)
    if cached:
        # increment clicks asynchronously
        background_tasks.add_task(_increment_clicks_by_code, short_code)
        return RedirectResponse(url=cached)

    link = db.query(Link).filter(Link.short_code == short_code).first()

    if not link:
        raise HTTPException(status_code=404, detail="Short URL not found")

    link.clicks += 1
    db.commit()

    # populate cache for faster subsequent redirects
    try:
        set_cached_url(short_code, link.original_url)
    except Exception:
        # cache best-effort only
        pass

    return RedirectResponse(url=link.original_url)