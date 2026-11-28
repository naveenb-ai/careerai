from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.utils.dependencies import get_current_user
from app.models.application import Application
from app.models.internship import Internship
from app.schemas.application import (
    ApplicationCreate, ApplicationUpdate, ApplicationOut, ApplicationListResponse
)
from app.services.event_logger import (
    log_event,
    EVENT_APPLICATION_STATUS_CHANGED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_SAVED,
)

router = APIRouter(prefix="/applications", tags=["applications"])

VALID_STATUSES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"]


@router.post("", status_code=201, response_model=ApplicationOut)
def create_application(
    body: ApplicationCreate,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    internship = db.query(Internship).filter(Internship.id == body.internship_id).first()
    if not internship:
        raise HTTPException(status_code=404, detail="Internship not found")
    if not internship.is_active:
        raise HTTPException(
            status_code=410,
            detail="This internship is no longer accepting applications.",
        )
    if body.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {VALID_STATUSES}",
        )
    existing = db.query(Application).filter(
        Application.user_id == current_user.id,
        Application.internship_id == body.internship_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Already tracking this internship")
    app = Application(
        user_id=current_user.id,
        internship_id=body.internship_id,
        status=body.status,
        notes=body.notes
    )
    db.add(app)
    db.commit()
    db.refresh(app)

    # A direct create into a tracked state is also a behavioral event. This
    # covers manual tracker additions without requiring a second client call.
    if body.status == "saved":
        log_event(
            EVENT_JOB_SAVED,
            user_id=current_user.id,
            internship_id=app.internship_id,
            payload={"to_status": app.status},
        )
    elif body.status == "applied":
        log_event(
            EVENT_JOB_APPLIED,
            user_id=current_user.id,
            internship_id=app.internship_id,
            payload={"from_status": None, "to_status": app.status},
        )

    return db.query(Application).options(
        joinedload(Application.internship)
    ).filter(Application.id == app.id).first()


@router.get("", response_model=ApplicationListResponse)
def list_applications(
    status: str = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    query = db.query(Application).options(
        joinedload(Application.internship)
    ).filter(Application.user_id == current_user.id)
    if status:
        query = query.filter(Application.status == status)
    apps = query.order_by(Application.updated_at.desc()).all()
    return {"applications": apps, "total": len(apps)}


@router.get("/{app_id}", response_model=ApplicationOut)
def get_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    app = db.query(Application).options(
        joinedload(Application.internship)
    ).filter(Application.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not yours")
    return app


@router.patch("/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int,
    body: ApplicationUpdate,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    app = db.query(Application).filter(Application.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not yours")
    if body.status and body.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {VALID_STATUSES}")
    status_changed_from = None
    if body.status and body.status != app.status:
        status_changed_from = app.status
        app.status = body.status
        # Phase 4.1: auto-populate applied_at when status transitions TO "applied"
        if app.status == "applied" and app.applied_at is None:
            app.applied_at = datetime.now(timezone.utc)
    if body.notes is not None:
        app.notes = body.notes
    if body.applied_at is not None:
        app.applied_at = body.applied_at
    db.commit()
    db.refresh(app)

    # Phase 0: record the outcome transition (best-effort, after commit).
    # This is the training signal for Phase 5's learned ranker — captured now so
    # data accumulates from day one. Only emit on an actual status change.
    if status_changed_from is not None:
        log_event(
            EVENT_APPLICATION_STATUS_CHANGED,
            user_id=current_user.id,
            internship_id=app.internship_id,
            payload={"from_status": status_changed_from, "to_status": app.status},
        )
        # The behavior vector consumes job_applied. Emit it only when the
        # application actually enters the applied state; editing notes or
        # moving between later pipeline states must not duplicate the apply
        # signal.
        if app.status == "applied":
            log_event(
                EVENT_JOB_APPLIED,
                user_id=current_user.id,
                internship_id=app.internship_id,
                payload={"from_status": status_changed_from, "to_status": app.status},
            )

    return db.query(Application).options(
        joinedload(Application.internship)
    ).filter(Application.id == app.id).first()


@router.delete("/{app_id}")
def delete_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    app = db.query(Application).filter(Application.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not yours")
    db.delete(app)
    db.commit()
    return {"message": "Application deleted"}
