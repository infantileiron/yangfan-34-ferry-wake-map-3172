from math import cos, sin
from random import Random

from .runsheet import FEATURES, STATES

TOP_SETUP = "J3水槽·L24俯拍"
OBLIQUE_SETUP = "J3水槽·L50斜拍"
# 演示固定的斜拍镜头仿射畸变：斜拍观测 = A·俯拍观测 + b + 噪声
WARP_A = (
    (1.12, 0.03, -0.02, 0.01, 0.04, 0.00),
    (-0.01, 0.93, 0.02, 0.00, -0.03, 0.01),
    (0.05, -0.02, 1.08, 0.03, 0.01, -0.02),
    (0.00, 0.01, 0.00, 0.88, 0.00, 0.02),
    (-0.04, 0.02, 0.03, -0.01, 1.15, 0.01),
    (0.01, 0.00, -0.02, 0.01, 0.00, 0.95),
)
WARP_B = (2.5, -0.4, 3.0, 0.03, -1.8, -0.02)
OBLIQUE_NOISE = (0.50, 0.15, 0.60, 0.012, 0.60, 0.006)
# 斜拍仪器读数仍受各尾波字段物理量纲约束，投影后做饱和截断。
FIELD_BOUNDS = {
    "crest_angle_deg": (0, 90), "wave_mm": (0, 70), "spacing_mm": (-100, 120),
    "decay_ratio": (0, 1), "wake_offset_mm": (-90, 90), "symmetry": (0, 1),
}
# 每个航次 6 个测次，三航态各 2 个；V5/V6 整趟留出验收。
VOYAGES = {
    "JD-V1": (0.10, 0.25, 0.45, 0.60, 0.78, 0.90),
    "JD-V2": (0.05, 0.30, 0.50, 0.65, 0.72, 0.95),
    "JD-V3": (0.15, 0.20, 0.40, 0.55, 0.80, 0.88),
    "JD-V4": (0.08, 0.33, 0.48, 0.62, 0.75, 0.92),
    "JD-V5": (0.12, 0.28, 0.42, 0.58, 0.77, 0.85),
    "JD-V6": (0.18, 0.22, 0.52, 0.66, 0.82, 0.97),
}
HOLDOUT_VOYAGES = {"JD-V5", "JD-V6"}


def state(t):
    return STATES[0] if t < 0.34 else STATES[1] if t < 0.69 else STATES[2]


def observation(t, rng, noise):
    signals = (
        (16 + 20 * sin(3.1 * t), 0.40),
        (3.8 + 12 * t * t, 0.12),
        (22 + 31 * cos(2.8 * t), 0.50),
        (0.18 + 0.62 * t, 0.010),
        (-14 + 25 * sin(4.5 * t), 0.50),
        (0.87 - 0.58 * (t - 0.38) ** 2, 0.005),
    )
    return [round(value + noise * rng.gauss(0, scale), 4) for value, scale in signals]


def oblique_view(top_values, rng, noise):
    warped = [
        sum(WARP_A[i][j] * top_values[j] for j in range(6)) + WARP_B[i]
        + noise * rng.gauss(0, OBLIQUE_NOISE[i])
        for i in range(6)
    ]
    return [
        round(min(max(value, FIELD_BOUNDS[key][0]), FIELD_BOUNDS[key][1]), 4)
        for key, value in zip(FEATURES, warped, strict=True)
    ]


def record(sid, stage, setup, signals, tagged=None, clip=None, start=None, voyage=None, measure=None):
    return {
        "sample_id": sid, "split": stage, "capture": f"{sid}.mp4", "setup": setup,
        "voyage_id": voyage, "measure_no": measure,
        "state": tagged, "clip": clip, "clip_start_s": start,
        **dict(zip(FEATURES, signals, strict=True)),
    }


def demo_rows():
    rng = Random(291134)
    rows = []
    # 俯拍标样地图（不含同步配对键，保持纯标样角色）。
    for index in range(72):
        t = index / 71
        values = observation(t, rng, 0.42)
        sid = f"JD-R{index + 1:03}"
        rows.append(record(sid, "标样", TOP_SETUP, values, state(t), f"J3-A{index // 8 + 1:02}", 12 + 18 * (index % 8)))
    # 俯拍留出（地图自身的留出评估，不参与斜拍配对）。
    for index in range(30):
        t = (index + 0.5) / 30
        rows.append(record(f"JD-H{index + 1:03}", "留出", TOP_SETUP, observation(t, rng, 0.45), state(t)))

    # 俯拍/斜拍同步测次：按航次与测次配齐；留出航次两路都不进拟合。
    pair_index = 0
    for voyage, params in VOYAGES.items():
        stage = "留出" if voyage in HOLDOUT_VOYAGES else "标样"
        for measure, t in enumerate(params, start=1):
            pair_index += 1
            top_values = observation(t, rng, 0.30)
            oblique_values = oblique_view(top_values, rng, 0.30)
            rows.append(record(
                f"JD-T{pair_index:03}", stage, TOP_SETUP, top_values, state(t),
                voyage=voyage, measure=measure,
            ))
            rows.append(record(
                f"JD-O{pair_index:03}", stage, OBLIQUE_SETUP, oblique_values, state(t),
                voyage=voyage, measure=measure,
            ))

    # 待定位：俯拍常规测次 + 斜拍（校准通过后自动配片，超覆盖仍补采）。
    rows.extend([
        record("JD-P01", "待定位", TOP_SETUP, observation(0.22, rng, 0.08)),
        record("JD-P02", "待定位", TOP_SETUP, observation(0.81, rng, 0.08)),
        record("JD-P03", "待定位", OBLIQUE_SETUP, oblique_view(observation(0.52, rng, 0.08), rng, 0.08)),
        record("JD-P04", "待定位", TOP_SETUP, [20.9, 4.8, 19.8, 0.71, 12.3, 0.80]),
        record("JD-P05", "待定位", TOP_SETUP, observation(0.50, rng, 0.08)),
        record("JD-P06", "待定位", TOP_SETUP, observation(0.337, rng, 0)),
        record("JD-P07", "待定位", OBLIQUE_SETUP, [88.0, 68.0, 118.0, 0.98, 88.0, 0.99]),
    ])
    return rows
