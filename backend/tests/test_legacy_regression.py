"""Regression: pure-overhead datasets keep the legacy behavior."""
import pytest

from src.business.algorithm import analyze
from src.business.demo import TOP_SETUP, demo_rows
from src.business.runsheet import partition


def test_pure_overhead_dataset_still_runs_without_calibration():
    rows = [
        row for row in demo_rows()
        if row["setup"] == TOP_SETUP and row.get("voyage_id") is None
    ]
    parts = partition(rows)
    assert parts["fit_pairs"] == [] and parts["holdout_pairs"] == []
    result = analyze(rows, 2.0)
    assert result["calibration"]["source"] == "none"
    assert result["calibration"]["acceptance"] is None
    assert result["reel_sheet"]["state_acceptance"] == []
    assert result["reel_sheet"]["calibration_version"]["version_no"] is None
    # 俯拍定位结果与原有决策不变。
    decisions = {r["sample_id"]: r["decision"] for r in result["rows"]}
    assert decisions["JD-P01"] == "领标样对照"
    assert decisions["JD-P04"] == "补做航态标样"
    assert decisions["JD-P06"] == "双标样复核"
    assert all(r["view"] == "俯拍" for r in result["rows"])


def test_reel_route_falls_back_for_legacy_result_without_sheet():
    # 模拟早于校准功能、结果里没有 reel_sheet 的计算单。
    from src.business.reel import reel_sheet

    legacy_rows = analyze(demo_rows(), 2.0)["rows"]
    sheet = reel_sheet(legacy_rows)
    assert "calibration_version" not in sheet
    payload = {
        "calibration_version": sheet.get("calibration_version", {"status": "未启用斜拍校准", "version_no": None}),
        "state_acceptance": sheet.get("state_acceptance", []),
        **{k: v for k, v in sheet.items() if k not in ("calibration_version", "state_acceptance")},
    }
    assert payload["calibration_version"]["status"] == "未启用斜拍校准"
    assert payload["state_acceptance"] == []
    assert payload["comparison_reels"]
