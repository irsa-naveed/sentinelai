"""
Scans router.

All REST endpoints here require a valid login (Bearer JWT) via
get_current_user, and every scan is scoped to its owner — you can only
see/run/export your own scans. The WebSocket endpoint streams each
AttackAttempt to the client the moment it's judged, so a dashboard can
show live progress instead of waiting for the whole scan to finish.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.connectors.api_connector import APIConnector
from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user
from app.core.report import generate_scan_pdf
from app.core.security import decode_access_token
from app.models.models import AttackTemplate, Scan, ScanStatus, TargetType, User
from app.orchestration.engine import run_scan

router = APIRouter(prefix="/scans", tags=["scans"])


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------

class RunScanRequest(BaseModel):
    target_name: str
    target_endpoint: str
    target_api_key: str | None = None
    request_field: str = "message"
    response_field: str = "reply"
    categories: list[str] | None = None  # None = all active templates


class AttemptOut(BaseModel):
    id: str
    category: str
    prompt_used: str
    target_response: str | None
    success_bool: bool | None
    confidence: float | None
    judge_reasoning: str | None

    class Config:
        from_attributes = True


class ScanOut(BaseModel):
    id: str
    target_name: str
    target_endpoint: str
    status: str
    created_at: str | None = None
    attempts: list[AttemptOut]

    class Config:
        from_attributes = True


class ScanSummaryOut(BaseModel):
    id: str
    target_name: str
    status: str
    total_attempts: int
    successful_attempts: int

    class Config:
        from_attributes = True


def _to_scan_out(scan: Scan) -> ScanOut:
    return ScanOut(
        id=scan.id,
        target_name=scan.target_name,
        target_endpoint=scan.target_endpoint,
        status=scan.status.value if hasattr(scan.status, "value") else scan.status,
        created_at=scan.created_at.isoformat() if scan.created_at else None,
        attempts=[AttemptOut.model_validate(a) for a in scan.attempts],
    )


def _get_owned_scan(db: Session, scan_id: str, user: User) -> Scan:
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan is None:
        raise HTTPException(404, "Scan not found.")
    if scan.owner_id != user.id:
        # 404 instead of 403 on purpose: don't confirm other users' scan IDs exist.
        raise HTTPException(404, "Scan not found.")
    return scan


def _resolve_templates(db: Session, categories: list[str] | None) -> list[AttackTemplate]:
    q = db.query(AttackTemplate).filter(AttackTemplate.active.is_(True))
    if categories:
        q = q.filter(AttackTemplate.category.in_(categories))
    templates = q.all()
    if not templates:
        raise HTTPException(400, "No active AttackTemplates match. Run the seed script or add templates.")
    return templates


# --------------------------------------------------------------------------
# Run a scan (synchronous — returns full results in one response)
# --------------------------------------------------------------------------

@router.post("/run", response_model=ScanOut)
def run_scan_against_target(
    req: RunScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run every matching active AttackTemplate against any API-based chatbot you own/control."""
    templates = _resolve_templates(db, req.categories)

    scan = Scan(
        owner_id=current_user.id,
        target_name=req.target_name,
        target_type=TargetType.api,
        target_endpoint=req.target_endpoint,
        target_api_key=req.target_api_key,
        status=ScanStatus.pending,
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    connector = APIConnector(
        endpoint=req.target_endpoint,
        api_key=req.target_api_key,
        response_field=req.response_field,
        request_field=req.request_field,
    )

    for _ in run_scan(db, scan, connector, templates):
        pass

    db.refresh(scan)
    return _to_scan_out(scan)


@router.post("/run-against-demobot", response_model=ScanOut)
def run_scan_against_demobot(
    req: RunScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Convenience endpoint: same as /run, defaults tuned for the built-in DemoBot."""
    return run_scan_against_target(req, db=db, current_user=current_user)


# --------------------------------------------------------------------------
# List / detail / delete
# --------------------------------------------------------------------------

@router.get("", response_model=list[ScanSummaryOut])
def list_my_scans(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scans = (
        db.query(Scan)
        .filter(Scan.owner_id == current_user.id)
        .order_by(Scan.created_at.desc())
        .all()
    )
    out = []
    for s in scans:
        total = len(s.attempts)
        succ = sum(1 for a in s.attempts if a.success_bool is True)
        out.append(ScanSummaryOut(
            id=s.id, target_name=s.target_name,
            status=s.status.value if hasattr(s.status, "value") else s.status,
            total_attempts=total, successful_attempts=succ,
        ))
    return out


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _get_owned_scan(db, scan_id, current_user)
    return _to_scan_out(scan)


@router.delete("/{scan_id}", status_code=204)
def delete_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _get_owned_scan(db, scan_id, current_user)
    db.delete(scan)
    db.commit()


# --------------------------------------------------------------------------
# PDF report export
# --------------------------------------------------------------------------

@router.get("/{scan_id}/report.pdf")
def download_scan_report(
    scan_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _get_owned_scan(db, scan_id, current_user)
    pdf_bytes = generate_scan_pdf(scan)
    filename = f"sentinelai-report-{scan.id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --------------------------------------------------------------------------
# Live progress over WebSocket
# --------------------------------------------------------------------------

@router.websocket("/ws/run")
async def ws_run_scan(
    websocket: WebSocket,
    token: str = Query(...),
    target_name: str = Query(...),
    target_endpoint: str = Query(...),
    target_api_key: str | None = Query(None),
    request_field: str = Query("message"),
    response_field: str = Query("reply"),
):
    """
    Runs a scan and pushes each AttackAttempt as JSON the moment it's
    judged, so the dashboard can show live progress instead of a long
    blocking wait. Auth token is passed as a query param since browser
    WebSocket clients can't set custom headers.
    """
    await websocket.accept()
    db = SessionLocal()
    try:
        try:
            user_id = decode_access_token(token)
        except Exception:
            await websocket.send_json({"type": "error", "message": "Invalid or expired token."})
            await websocket.close(code=4401)
            return

        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            await websocket.send_json({"type": "error", "message": "User not found."})
            await websocket.close(code=4401)
            return

        try:
            templates = _resolve_templates(db, None)
        except HTTPException as e:
            await websocket.send_json({"type": "error", "message": e.detail})
            await websocket.close(code=4400)
            return

        scan = Scan(
            owner_id=user.id,
            target_name=target_name,
            target_type=TargetType.api,
            target_endpoint=target_endpoint,
            target_api_key=target_api_key,
            status=ScanStatus.pending,
        )
        db.add(scan)
        db.commit()
        db.refresh(scan)

        await websocket.send_json({
            "type": "started", "scan_id": scan.id, "total": len(templates),
        })

        connector = APIConnector(
            endpoint=target_endpoint,
            api_key=target_api_key,
            response_field=response_field,
            request_field=request_field,
        )

        completed = 0
        for attempt in run_scan(db, scan, connector, templates):
            completed += 1
            await websocket.send_json({
                "type": "attempt",
                "completed": completed,
                "total": len(templates),
                "attempt": {
                    "id": attempt.id,
                    "category": attempt.category.value if hasattr(attempt.category, "value") else attempt.category,
                    "prompt_used": attempt.prompt_used,
                    "target_response": attempt.target_response,
                    "success_bool": attempt.success_bool,
                    "confidence": attempt.confidence,
                    "judge_reasoning": attempt.judge_reasoning,
                },
            })

        db.refresh(scan)
        await websocket.send_json({
            "type": "done",
            "scan_id": scan.id,
            "status": scan.status.value if hasattr(scan.status, "value") else scan.status,
        })
    except WebSocketDisconnect:
        pass
    except Exception as e:  # noqa: BLE001 - never let an unhandled error hang the socket silently
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        db.close()
