"""Audit trail routes — queryable log of every significant system event."""

import logging
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, Query


router = APIRouter()

logger = logging.getLogger(__name__)


def _require_audit_user(authorization: Optional[str]):
    from app.main import app_state
    auth = app_state.get("auth")
    if not auth:
        raise HTTPException(status_code=503, detail="Auth service unavailable.")
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    user = auth.validate_token(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


@router.get("/audit/logs")
async def get_audit_logs(
    user_id: Optional[str] = Query(None),
    application_id: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    limit: int = Query(default=100, ge=1, le=500),
    authorization: Optional[str] = Header(None),
):
    """Get audit logs with optional filtering — alias for /audit/trail."""
    _require_audit_user(authorization)
    from app.main import app_state
    db = app_state.get("database")
    if not db:
        return {"data": {"logs": [], "total": 0}}
    try:
        logs = db.get_audit_trail(
            user_id=user_id,
            application_id=application_id,
            event_type=event_type,
            limit=limit,
        )
        return {"data": {"logs": logs, "total": len(logs)}}
    except Exception as e:
        logger.error(f"Failed to get audit logs: {e}")
        return {"error": str(e)}


@router.get("/audit/trail")
async def get_audit_trail(
    user_id: Optional[str] = Query(None),
    application_id: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    limit: int = Query(default=100, ge=1, le=500),
):
    """Get the full audit trail for an application or user (primary endpoint)."""
    from app.main import app_state
    db = app_state.get("database")
    if not db:
        return {"data": {"audit_trail": [], "total": 0}}
    try:
        trail = db.get_audit_trail(
            user_id=user_id,
            application_id=application_id,
            event_type=event_type,
            limit=limit,
        )
        return {"data": {"audit_trail": trail, "total": len(trail)}}
    except Exception as e:
        logger.error(f"Failed to get audit trail: {e}")
        return {"error": str(e)}


@router.get("/audit/events")
async def get_audit_events(
    user_id: Optional[str] = Query(None),
    limit: int = Query(default=50, ge=1, le=200),
):
    """Get recent audit events aggregated by event type for monitoring dashboards."""
    from app.main import app_state
    db = app_state.get("database")
    if not db:
        return {"data": {"events": [], "total": 0}}
    try:
        # Group events by type for trend tracking
        events = db.get_audit_trail(user_id=user_id, limit=limit)
        event_counts = {}
        for event in events:
            et = event["event_type"]
            event_counts[et] = event_counts.get(et, 0) + 1
        return {
            "data": {
                "events": events[:20],  # Recent events
                "counts": event_counts,  # Aggregated counts
                "total": len(events),
            }
        }
    except Exception as e:
        logger.error(f"Failed to get audit events: {e}")
        return {"error": str(e)}
