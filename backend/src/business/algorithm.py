from .calibration import Calibration
from .manifold import WakeMap
from .reel import interpret, reel_sheet
from .runsheet import partition

REJECT_ISSUE = "斜拍视角未经有效校准，仅能补采同步俯拍/斜拍测次"


def _build_calibration(parts, wake_map, parameter, active):
    """返回（可用于配片的校准、来源、本次验收结果）。

    只有整趟留出验收通过的校准才允许自动配片；未通过且无旧版时返回 None，斜拍仅补采。
    """
    fit_pairs, holdout_pairs = parts["fit_pairs"], parts["holdout_pairs"]
    fresh = Calibration.fit(wake_map, fit_pairs) if fit_pairs else None
    acceptance = fresh.evaluate(holdout_pairs, parameter) if (fresh is not None and holdout_pairs) else None

    if fresh is not None and acceptance is not None and acceptance["accepted"]:
        return fresh, "fresh", acceptance
    if active is not None:
        restored = Calibration.from_params(wake_map, active["params"])
        if acceptance is not None:
            acceptance["active_version_no"] = active["version_no"]
        return restored, "fallback", acceptance
    if fresh is not None:
        # 验收未通过且无旧版：该次拟合不得用于自动配片，仅保留验收诊断。
        return None, "unaccepted", acceptance
    return None, "none", None


def analyze(rows, parameter, active_calibration=None):
    parts = partition(rows)
    wake_map = WakeMap(parts["reference"])
    calibration, source, acceptance = _build_calibration(parts, wake_map, parameter, active_calibration)

    metrics = wake_map.metrics(parts["holdout"], parameter)
    if acceptance is not None:
        metrics.append({"label": "斜拍校准验收", "value": "通过" if acceptance["accepted"] else "未通过（保留旧版补采）"})
        for state in acceptance["states"]:
            metrics.append({
                "label": f"斜拍留出{state['state']}正确率（%）",
                "value": round(100 * state["accuracy"], 2),
            })

    output = []
    for row in parts["pending"]:
        candidate, view = None, "俯拍"
        if row["setup"] == parts["map_setup"]:
            candidate = wake_map.lookup(row, parameter)
        else:
            view = "斜拍"
            if calibration is None:
                candidate = {"issue": REJECT_ISSUE}
            else:
                candidate = wake_map.lookup(calibration.to_overhead(row), parameter)
        interpreted = interpret(row, candidate)
        interpreted["view"] = view
        output.append(interpreted)
    output.sort(key=lambda row: row["sample_id"])

    sheet = reel_sheet(output)
    calibration_block = {
        "source": source,
        "fit_pair_count": len(parts["fit_pairs"]),
        "holdout_pair_count": len(parts["holdout_pairs"]),
        "acceptance": acceptance,
        "active_version": None,
    }
    if source == "fresh":
        result_params = calibration.to_params()
    else:
        result_params = None
    if active_calibration is not None:
        calibration_block["active_version"] = {
            "version_no": active_calibration["version_no"],
            "setup": active_calibration["setup"],
            "map_setup": active_calibration["map_setup"],
            "created_at": active_calibration["created_at"],
        }
    result = {
        "summary": f"{len(output)} 条尾波，{len(sheet['comparison_reels'])} 条可领片对照。",
        "rows": output, "metrics": metrics,
        "calibration": calibration_block,
        "calibration_params": result_params,
        "notes": [
            "俯拍标样训练标准化和二维 Isomap；斜拍经同步测次仿射校准后才能进同一张地图。",
            "乱序记录按航次与测次配齐俯拍/斜拍对；验收按整趟航行留出，两路观测都不进该次拟合。",
            "三种航态留出正确率均达 80% 才开通斜拍自动配片，拒配也算错；未通过则保留旧版、其余补采。",
        ],
    }
    result["reel_sheet"] = {
        **sheet,
        "calibration_version": _version_block(calibration, source, active_calibration, acceptance),
        "state_acceptance": acceptance["states"] if acceptance else [],
    }
    return result


def _version_block(calibration, source, active, acceptance):
    if source == "fresh":
        return {"status": "本次验收通过，待签发为新版本", "version_no": None}
    if source == "fallback":
        return {
            "status": "新版未通过验收，沿用已通过旧版",
            "version_no": active["version_no"],
            "created_at": active["created_at"],
        }
    if source == "unaccepted":
        return {"status": "校准未通过整趟留出验收，斜拍仅补采", "version_no": None}
    return {"status": "尚无有效校准版本，斜拍仅补采", "version_no": None}
