"""DB-layer integration for calibration versioning, using an in-process SQLite engine."""
import copy

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.business.algorithm import analyze
from src.business.demo import HOLDOUT_VOYAGES, OBLIQUE_SETUP, TOP_SETUP, demo_rows
from src.models.base import Base
from src.services import audit, calibrations


@pytest.fixture()
def db_session(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Session = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(calibrations, "Session", Session)
    monkeypatch.setattr(audit, "Session", Session)
    Base.metadata.create_all(engine)
    yield Session, calibrations
    Base.metadata.drop_all(engine)


def _fresh_result():
    return analyze(demo_rows(), 2.0)


def _corrupt(data):
    corrupted = copy.deepcopy(data)
    for row in corrupted:
        if row.get("voyage_id") in HOLDOUT_VOYAGES and row["setup"] == OBLIQUE_SETUP:
            row["symmetry"] = 0.99
            row["decay_ratio"] = 0.97
            row["wave_mm"] = 66.0
    return corrupted


def test_publish_only_on_acceptance_and_keeps_history(db_session):
    Session, calibrations = db_session
    result = _fresh_result()
    with Session() as db:
        payload = calibrations.publish(
            "run-1", result, "worker", map_setup=TOP_SETUP, oblique_setup=OBLIQUE_SETUP
        )
    assert payload["version_no"] == 1 and payload["is_active"] is True
    assert payload["setup"] == OBLIQUE_SETUP and payload["map_setup"] == TOP_SETUP

    with Session() as db:
        second = calibrations.publish(
            "run-2", result, "worker", map_setup=TOP_SETUP, oblique_setup=OBLIQUE_SETUP
        )
    assert second["version_no"] == 2
    versions = calibrations.list_versions()
    assert [v["version_no"] for v in versions] == [2, 1]
    assert calibrations.load_active(OBLIQUE_SETUP, TOP_SETUP)["version_no"] == 2


def test_failed_run_does_not_overwrite_active_version(db_session):
    Session, calibrations = db_session
    with Session() as db:
        calibrations.publish(
            "run-1", _fresh_result(), "worker", map_setup=TOP_SETUP, oblique_setup=OBLIQUE_SETUP
        )

    active = calibrations.load_active(OBLIQUE_SETUP, TOP_SETUP)
    failed = analyze(_corrupt(demo_rows()), 2.0, active_calibration=active)
    assert failed["calibration"]["source"] == "fallback"
    with Session() as db:
        assert calibrations.publish(
            "run-2", failed, "worker", map_setup=TOP_SETUP, oblique_setup=OBLIQUE_SETUP
        ) is None
    still_active = calibrations.load_active(OBLIQUE_SETUP, TOP_SETUP)
    assert still_active["version_no"] == 1
    assert len(calibrations.list_versions()) == 1


def test_hydrated_version_reproduces_matching(db_session):
    Session, calibrations = db_session
    with Session() as db:
        payload = calibrations.publish(
            "run-1", _fresh_result(), "worker", map_setup=TOP_SETUP, oblique_setup=OBLIQUE_SETUP
        )
    from src.business.calibration import Calibration
    from src.business.manifold import WakeMap
    from src.business.runsheet import partition

    parts = partition(demo_rows())
    wake_map = WakeMap(parts["reference"])
    calibration = calibrations.hydrate(wake_map, payload)
    oblique_pending = next(row for row in parts["pending"] if row["sample_id"] == "JD-P03")
    candidate = wake_map.lookup(calibration.to_overhead(oblique_pending), 2.0)
    assert candidate["issue"] is None and candidate["match"]["state"] == "中槽直航"
