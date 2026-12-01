from collections import Counter

FEATURES = ("crest_angle_deg", "wave_mm", "spacing_mm", "decay_ratio", "wake_offset_mm", "symmetry")
STATES = ("贴岸推行", "中槽直航", "弯槽调头")


def partition(rows):
    partitions = {"标样": [], "留出": [], "待定位": []}
    for row in rows:
        stage = row["split"]
        if stage != "待定位" and row["state"] is None:
            raise ValueError(f"{row['sample_id']} 缺少船模航态标注。")
        if stage == "待定位" and row["state"] is not None:
            raise ValueError(f"{row['sample_id']} 的待定位航态须留空。")
        if stage == "标样" and (row["clip"] is None or row["clip_start_s"] is None):
            raise ValueError(f"{row['sample_id']} 的标样行需同时填写录像编号及起点。")
        if stage != "标样" and (row["clip"] is not None or row["clip_start_s"] is not None):
            raise ValueError(f"{row['sample_id']} 留出与待定位无需填写录像编号或起点。")
        partitions[stage].append(row)
    reference, holdout, pending = partitions.values()
    if len(reference) < 30 or len(holdout) < 12 or not pending:
        raise ValueError("至少需 30 个定位标样、12 个留出记录与 1 条待定位尾波。")
    if len(reference) > 240:
        raise ValueError("一张地图最多 240 个标样，建议按水槽配置分别建图。")
    setup = reference[0]["setup"]
    if any(row["setup"] != setup for row in (*reference, *holdout)):
        raise ValueError("标样与留出须采用同一水槽和镜头配置。")
    counts = Counter(row["state"] for row in reference)
    if any(counts[state] < 6 for state in STATES):
        raise ValueError("三种航态各需要至少 6 个定位标样。")
    if len({tuple(row[key] for key in FEATURES) for row in reference}) != len(reference):
        raise ValueError("定位标样存在完全重复的尾波观测。")
    return reference, holdout, pending
