from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml.train_fraud_model import get_dataset_and_model_status, train_and_evaluate_emscad
from app.ml.transformer_classifier import get_transformer_status
from app.models.entities import Job, MLModelRun, User
from app.models.schemas import TrainModelRequest
from app.services.auth_service import get_current_user
from app.services.fraud_detection import evaluate_job_fraud
from app.utils import safe_json_dumps

router = APIRouter(prefix="/fraud", tags=["fraud"])


@router.get("/status")
def fraud_status(_current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    runs = db.query(MLModelRun).filter(MLModelRun.is_test_fixture.is_(False)).order_by(MLModelRun.trained_at.desc()).limit(10).all()
    return {
        "emscad": get_dataset_and_model_status(),
        "transformer": get_transformer_status(),
        "history": [
            {
                "id": r.id,
                "model_name": r.model_name,
                "dataset_name": r.dataset_name,
                "dataset_rows": r.dataset_rows,
                "precision": r.precision,
                "recall": r.recall,
                "f1_score": r.f1_score,
                "roc_auc": r.roc_auc,
                "false_negative_rate": r.false_negative_rate,
                "trained_at": r.trained_at.isoformat(),
                "is_active": r.is_active,
            }
            for r in runs
        ],
    }


@router.post("/train")
def train_fraud_models(req: TrainModelRequest, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        csv_path = Path(req.dataset_path) if req.dataset_path else None
        report = train_and_evaluate_emscad(
            dataset_path=csv_path,
            test_size=req.test_size,
            random_state=req.random_state,
            is_test_fixture=False,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    db.query(MLModelRun).update({"is_active": False})
    for m in report["models"]:
        db.add(
            MLModelRun(
                model_name=m["model_name"],
                dataset_name=report["dataset_name"],
                dataset_rows=report["dataset_rows"],
                train_rows=m["train_rows"],
                test_rows=m["test_rows"],
                precision=m["precision"],
                recall=m["recall"],
                f1_score=m["f1_score"],
                roc_auc=m["roc_auc"],
                false_negative_rate=m["false_negative_rate"],
                confusion_matrix_json=safe_json_dumps(m["confusion_matrix"]),
                artifact_path=report["artifact_path"],
                is_active=(m["model_name"] == report["selected_model"]),
                is_test_fixture=False,
                notes="Held-out stratified test evaluation.",
            )
        )
    db.commit()
    return report


@router.post("/reevaluate-all")
def reevaluate_all_jobs(_current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    jobs = db.query(Job).filter(Job.is_test_fixture.is_(False)).all()
    counts: dict[str, int] = {}
    for j in jobs:
        fa = evaluate_job_fraud(db, j)
        counts[fa.classification] = counts.get(fa.classification, 0) + 1
    db.commit()
    return {"evaluated": len(jobs), "classifications": counts}
