import copy

import pytest

from src.business.algorithm import REJECT_ISSUE, analyze
from src.business.demo import HOLDOUT_VOYAGES, OBLIQUE_SETUP, TOP_SETUP, demo_rows
from src.business.runsheet import STATES, partition


@pytest.fixture()
def rows():
    return demo_rows()


def by_id(rows, sample_id):
    return next(row for row in rows if row["sample_id"] == sample_id)


def test_demo_has_whole_voyage_holdout_and_synced_pairs(rows):
    parts = partition(rows)
    # 整趟留出：留出航次只出现在 holdout_pairs，拟合航次只出现在 fit_pairs。
    fit_voyages = {p["voyage_id"] for p in parts["fit_pairs"]}
    holdout_voyages = {p["voyage_id"] for p in parts["holdout_pairs"]}
    assert holdout_voyages == HOLDOUT_VOYAGES
    assert not (fit_voyages & holdout_voyages)
    for pair in parts["holdout_pairs"]:
        assert pair["top"]["setup"] == TOP_SETUP
        assert pair["oblique"]["setup"] == OBLIQUE_SETUP
        assert pair["top"]["state"] == pair["oblique"]["state"]
    # 三路数量：72 俯拍标样 + 24 组同步对（4 航次）+ 12 组留出对（2 航次）。
    assert len(parts["reference"]) == 72
    assert len(parts["fit_pairs"]) == 24
    assert len(parts["holdout_pairs"]) == 12


def test_unpaired_or_mismatched_sync_keys_are_rejected(rows):
    # 删掉一条斜拍，配对只剩俯拍 -> 无法配齐。
    broken = [row for row in rows if row["sample_id"] != "JD-O001"]
    with pytest.raises(ValueError, match="同步对须各含一条俯拍与一条斜拍"):
        partition(broken)

    # 同一航次测次两路用途不一致。
    mismatch = copy.deepcopy(rows)
    by_id(mismatch, "JD-O001")["split"] = "留出"
    with pytest.raises(ValueError, match="用途不一致"):
        partition(mismatch)

    # 航次与测次只填一个。
    half = copy.deepcopy(rows)
    by_id(half, "JD-O001")["measure_no"] = None
    with pytest.raises(ValueError, match="须同时填写或同时留空"):
        partition(half)


def test_voyage_cannot_straddle_fit_and_holdout(rows):
    moved = copy.deepcopy(rows)
    # 把一条原本拟合航次的同步对改成留出，制造同航次横跨拟合/留出。
    by_id(moved, "JD-T001")["split"] = "留出"
    by_id(moved, "JD-O001")["split"] = "留出"
    with pytest.raises(ValueError, match="不能同时进入拟合与留出"):
        partition(moved)


def test_synced_pairs_require_whole_voyage_holdout(rows):
    # 全部同步对都标为标样（拟合），没有整趟留出 -> 拒绝。
    no_holdout = copy.deepcopy(rows)
    for row in no_holdout:
        if row.get("voyage_id"):
            row["split"] = "标样"
    with pytest.raises(ValueError, match="必须保留整趟航行作为留出"):
        partition(no_holdout)


def test_holdout_must_cover_all_three_states(rows):
    # 让留出航次只保留一种航态的同步对，其余删除。
    thinned = [
        row for row in rows
        if not (row.get("voyage_id") in HOLDOUT_VOYAGES and row["state"] != "贴岸推行")
    ]
    with pytest.raises(ValueError, match="须覆盖三种航态"):
        partition(thinned)


def test_acceptance_counts_each_state_and_rejection_as_error(rows):
    parts = partition(rows)
    from src.business.calibration import Calibration
    from src.business.manifold import WakeMap

    wake_map = WakeMap(parts["reference"])
    calibration = Calibration.fit(wake_map, parts["fit_pairs"])
    report = calibration.evaluate(parts["holdout_pairs"], 2.0)
    assert report["accepted"] is True
    assert {item["state"] for item in report["states"]} == set(STATES)
    assert all(item["total"] == 4 and item["accuracy"] >= 0.8 for item in report["states"])


def test_analyze_accepts_and_auto_matches_oblique(rows):
    result = analyze(rows, 2.0)
    assert result["calibration"]["source"] == "fresh"
    assert result["calibration"]["acceptance"]["accepted"] is True
    p03 = by_id(result["rows"], "JD-P03")
    assert p03["view"] == "斜拍" and p03["decision"] == "领标样对照"
    # 超出有效校准覆盖的斜拍仍去补采。
    p07 = by_id(result["rows"], "JD-P07")
    assert p07["view"] == "斜拍" and p07["decision"] == "补做航态标样"


def _corrupt_holdout_oblique(data):
    """只污染留出航次的斜拍，拟合对保持干净，使整趟留出泛化失败。"""
    corrupted = copy.deepcopy(data)
    for row in corrupted:
        if row.get("voyage_id") in HOLDOUT_VOYAGES and row["setup"] == OBLIQUE_SETUP:
            row["symmetry"] = 0.99
            row["decay_ratio"] = 0.97
            row["wave_mm"] = 66.0
    return corrupted


def test_failed_new_calibration_falls_back_to_active_version(rows):
    good = analyze(rows, 2.0)
    active = {
        "version_no": 3, "setup": OBLIQUE_SETUP, "map_setup": TOP_SETUP,
        "params": good["calibration_params"], "created_at": "2026-11-20T00:00:00",
    }
    result = analyze(_corrupt_holdout_oblique(rows), 2.0, active_calibration=active)
    assert result["calibration"]["source"] == "fallback"
    assert result["calibration"]["acceptance"]["accepted"] is False
    block = result["reel_sheet"]["calibration_version"]
    assert block["version_no"] == 3 and "沿用已通过旧版" in block["status"]
    # 旧版仍能给常规斜拍自动配片。
    p03 = by_id(result["rows"], "JD-P03")
    assert p03["decision"] == "领标样对照"


def test_unaccepted_calibration_without_active_version_only_reshoots(rows):
    result = analyze(_corrupt_holdout_oblique(rows), 2.0, active_calibration=None)
    assert result["calibration"]["source"] == "unaccepted"
    assert result["calibration"]["acceptance"]["accepted"] is False
    for row in result["rows"]:
        if row["view"] == "斜拍":
            assert row["decision"] == "补做航态标样"
            assert row["reason"] == REJECT_ISSUE
    assert result["reel_sheet"]["calibration_version"]["version_no"] is None


def test_reel_sheet_carries_version_and_state_acceptance(rows):
    result = analyze(rows, 2.0)
    sheet = result["reel_sheet"]
    assert sheet["calibration_version"]["status"].startswith("本次验收通过")
    assert {item["state"] for item in sheet["state_acceptance"]} == set(STATES)
    assert all(item["passed"] for item in sheet["state_acceptance"])
    reel_views = {item["sample_id"]: item["view"] for item in sheet["comparison_reels"]}
    assert reel_views["JD-P03"] == "斜拍"
    needs = {item["sample_id"]: item["view"] for item in sheet["needs_reference"]}
    assert needs["JD-P07"] == "斜拍"
