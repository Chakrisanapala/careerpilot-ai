from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import User
from app.services.analytics_service import get_full_analytics
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
def analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_full_analytics(db, user=current_user)
