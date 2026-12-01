from fastapi import HTTPException
from sqlalchemy import func, select, update

from src.business.calibration import Calibration
from src.config.settings import Session
from src.models.calibration import CalibrationVersion
from src.services.audit import record


def _payload(version):
    return {
        "version_no": version.version_no,
        "setup": version.setup,
        "map_setup": version.map_setup,
        "params": version.params,
        "acceptance": version.acceptance,
        "fit_pair_count": version.fit_pair_count,
        "holdout_pair_count": version.holdout_pair_count,
        "is_active": version.is_active,
        "source_run_id": version.source_run_id,
        "actor": version.actor,
        "note": version.note,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }


def active_for(db, setup, map_setup):
    """返回斜拍配置当前有效的校准版本；没有则 None（该视角只能补采）。"""
    version = db.scalar(
        select(CalibrationVersion).where(
            CalibrationVersion.is_active.is_(True),
            CalibrationVersion.setup == setup,
            CalibrationVersion.map_setup == map_setup,
        ).order_by(CalibrationVersion.version_no.desc())
    )
    return _payload(version) if version else None


def load_active(setup, map_setup):
    with Session() as db:
        return active_for(db, setup, map_setup)


def hydrate(wake_map, payload):
    return Calibration.from_params(wake_map, payload["params"])


def publish(run_id, result, actor, map_setup=None, oblique_setup=None):
    """验收通过才落新版本；未通过时保留旧版，不做任何覆盖。"""
    block = result.get("calibration") or {}
    if block.get("source") != "fresh":
        return None
    acceptance = block.get("acceptance")
    if not acceptance or not acceptance.get("accepted"):
        return None
    fit_pairs = block.get("fit_pair_count", 0)
    holdout_pairs = block.get("holdout_pair_count", 0)
    if oblique_setup is None or map_setup is None:
        return None
    with Session.begin() as db:
        next_no = (db.scalar(select(func.coalesce(func.max(CalibrationVersion.version_no), 0))) or 0) + 1
        # 同一斜拍配置只保留一个有效版本，新版通过后旧版自动失效但记录保留。
        db.execute(
            update(CalibrationVersion)
            .where(CalibrationVersion.setup == oblique_setup, CalibrationVersion.is_active.is_(True))
            .values(is_active=False)
        )
        version = CalibrationVersion(
            version_no=next_no, setup=oblique_setup, map_setup=map_setup,
            params=result["calibration_params"], acceptance=acceptance,
            fit_pair_count=fit_pairs, holdout_pair_count=holdout_pairs,
            is_active=True, source_run_id=run_id, actor=actor,
            note="整趟航行留出验收通过，自动开通斜拍配片。",
        )
        db.add(version)
        db.flush()
        record(db, actor, "calibration_published", f"v{next_no}")
        return _payload(version)


def list_versions():
    with Session() as db:
        versions = db.scalars(
            select(CalibrationVersion).order_by(
                CalibrationVersion.setup, CalibrationVersion.version_no.desc()
            )
        )
        return [_payload(version) for version in versions]


def require_version(version_no):
    with Session() as db:
        version = db.scalar(
            select(CalibrationVersion).where(CalibrationVersion.version_no == version_no)
        )
        if version is None:
            raise HTTPException(404, "校准版本不存在。")
        return _payload(version)
