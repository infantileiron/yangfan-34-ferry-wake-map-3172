from collections import Counter, defaultdict

FEATURES = ("crest_angle_deg", "wave_mm", "spacing_mm", "decay_ratio", "wake_offset_mm", "symmetry")
STATES = ("贴岸推行", "中槽直航", "弯槽调头")
TOP_SPLITS = ("标样", "留出")
ACCEPT_RATIO = 0.8


def _feature_tuple(row):
    return tuple(row[key] for key in FEATURES)


def _pair_key(row):
    return None if row["voyage_id"] is None else (row["voyage_id"], row["measure_no"])


def _validate_pair_fields(row):
    if (row["voyage_id"] is None) != (row["measure_no"] is None):
        raise ValueError(f"{row['sample_id']} 的航次编号与航次内测次序号须同时填写或同时留空。")


def partition(rows):
    """拆分俯拍标样/留出/待定位，并按（航次，测次）配齐俯拍与斜拍同步对。

    乱序到达的记录在这里重新归组；同一同步键必须正好各有一条俯拍与一条斜拍。
    """
    buckets = {"标样": [], "留出": [], "待定位": []}
    for row in rows:
        _validate_pair_fields(row)
        stage = row["split"]
        paired = row["voyage_id"] is not None
        if stage != "待定位" and row["state"] is None:
            raise ValueError(f"{row['sample_id']} 缺少船模航态标注。")
        if stage == "待定位" and row["state"] is not None:
            raise ValueError(f"{row['sample_id']} 的待定位航态须留空。")
        if stage == "标样" and not paired and (row["clip"] is None or row["clip_start_s"] is None):
            raise ValueError(f"{row['sample_id']} 的标样行需同时填写录像编号及起点。")
        if stage != "标样" and (row["clip"] is not None or row["clip_start_s"] is not None):
            raise ValueError(f"{row['sample_id']} 留出与待定位无需填写录像编号或起点。")
        if paired and (row["clip"] is not None or row["clip_start_s"] is not None):
            raise ValueError(f"{row['sample_id']} 为同步测次，录像卷号只登记在纯定位标样上。")
        buckets[stage].append(row)

    reference = sorted(
        (row for row in buckets["标样"] if row["voyage_id"] is None),
        key=lambda row: row["sample_id"],
    )
    if not reference:
        raise ValueError("至少需要俯拍定位标样才能建立尾波地图。")
    map_setup = reference[0]["setup"]
    if any(row["setup"] != map_setup for row in reference):
        raise ValueError("俯拍定位标样须采用同一水槽和镜头配置。")

    # 同步对按（航次，测次）归组，乱序记录在此配齐。
    paired = defaultdict(list)
    for row in rows:
        key = _pair_key(row)
        if key is not None:
            paired[key].append(row)

    fit_pairs, holdout_pairs = [], []
    for key, members in sorted(paired.items(), key=lambda item: (item[0][0], item[0][1])):
        top = [row for row in members if row["setup"] == map_setup]
        oblique = [row for row in members if row["setup"] != map_setup]
        label = "/".join(f"{row['sample_id']}({row['split']})" for row in members)
        if len(top) != 1 or len(oblique) != 1:
            raise ValueError(f"航次 {key[0]} 测次 {key[1]} 的同步对须各含一条俯拍与一条斜拍：{label}。")
        top_row, oblique_row = top[0], oblique[0]
        if {top_row["split"], oblique_row["split"]} - set(TOP_SPLITS):
            raise ValueError(f"航次 {key[0]} 测次 {key[1]} 的同步记录只能标为标样或留出，斜拍待定位不得预配对。")
        if top_row["split"] != oblique_row["split"]:
            raise ValueError(f"航次 {key[0]} 测次 {key[1]} 的俯拍与斜拍用途不一致，无法作为同一同步测次。")
        if top_row["state"] != oblique_row["state"]:
            raise ValueError(f"航次 {key[0]} 测次 {key[1]} 的俯拍与斜拍人工航态标注不一致。")
        pair = {"voyage_id": key[0], "measure_no": key[1], "state": top_row["state"],
                "top": top_row, "oblique": oblique_row}
        (holdout_pairs if top_row["split"] == "留出" else fit_pairs).append(pair)

    holdout_voyages = {pair["voyage_id"] for pair in holdout_pairs}
    fit_voyages = {pair["voyage_id"] for pair in fit_pairs}
    overlap = holdout_voyages & fit_voyages
    if overlap:
        raise ValueError(f"航次 {sorted(overlap)} 不能同时进入拟合与留出，验收须按整趟航行留出。")
    if fit_pairs and not holdout_pairs:
        raise ValueError("斜拍校准必须保留整趟航行作为留出，且留出航次的俯拍与斜拍都不进拟合。")
    if holdout_pairs and not fit_pairs:
        raise ValueError("只有留出同步对、没有拟合同步对，无法建立斜拍校准。")
    holdout_states = {pair["state"] for pair in holdout_pairs}
    missing_states = set(STATES) - holdout_states
    if holdout_pairs and missing_states:
        raise ValueError(f"整趟留出航次须覆盖三种航态，缺少：{'、'.join(sorted(missing_states))}。")

    holdout = sorted(buckets["留出"], key=lambda row: row["sample_id"])
    pending = sorted(buckets["待定位"], key=lambda row: row["sample_id"])
    for row in holdout:
        if row["setup"] != map_setup and _pair_key(row) is None:
            raise ValueError(f"{row['sample_id']} 为斜拍留出记录，须与同航次同测次的俯拍配齐。")
    for row in pending:
        if row["setup"] != map_setup and _pair_key(row) is not None:
            raise ValueError(f"{row['sample_id']} 为斜拍待定位，不应预填航次配对；校准通过后自动配片。")

    if len(reference) < 30 or len(holdout) < 12 or not pending:
        raise ValueError("至少需 30 个定位标样、12 个留出记录与 1 条待定位尾波。")
    if len(reference) > 240:
        raise ValueError("一张地图最多 240 个标样，建议按水槽配置分别建图。")
    counts = Counter(row["state"] for row in reference)
    if any(counts[state] < 6 for state in STATES):
        raise ValueError("三种航态各需要至少 6 个定位标样。")
    if len({_feature_tuple(row) for row in reference}) != len(reference):
        raise ValueError("定位标样存在完全重复的尾波观测。")

    # 整趟留出航次里的俯拍观测也不允许进标样拟合。
    holdout_top_ids = {pair["top"]["sample_id"] for pair in holdout_pairs}
    if holdout_top_ids & {row["sample_id"] for row in reference}:
        raise ValueError("留出航次的俯拍观测不能作为定位标样进入拟合。")

    return {
        "reference": reference,
        "holdout": holdout,
        "pending": pending,
        "map_setup": map_setup,
        "fit_pairs": fit_pairs,
        "holdout_pairs": holdout_pairs,
    }
