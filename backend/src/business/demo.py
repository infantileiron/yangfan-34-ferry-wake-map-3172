from math import cos, sin
from random import Random

from .runsheet import FEATURES, STATES

SETUP = "J3水槽·L24俯拍"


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


def record(sid, stage, setup, signals, tagged=None, clip=None, start=None):
    return {
        "sample_id": sid, "split": stage, "capture": f"{sid}.mp4", "setup": setup,
        "state": tagged, "clip": clip, "clip_start_s": start,
        **dict(zip(FEATURES, signals, strict=True)),
    }


def demo_rows():
    rng = Random(291134)
    rows = []
    for index in range(72):
        t = index / 71
        values = observation(t, rng, 0.42)
        sid = f"JD-R{index + 1:03}"
        rows.append(record(sid, "标样", SETUP, values, state(t), f"J3-A{index // 8 + 1:02}", 12 + 18 * (index % 8)))
    for index in range(30):
        t = (index + 0.5) / 30
        rows.append(record(f"JD-H{index + 1:03}", "留出", SETUP, observation(t, rng, 0.45), state(t)))
    rows.extend([
        record("JD-P01", "待定位", SETUP, observation(0.22, rng, 0.08)),
        record("JD-P02", "待定位", SETUP, observation(0.81, rng, 0.08)),
        record("JD-P03", "待定位", "J3水槽·L50斜拍", observation(0.52, rng, 0.08)),
        record("JD-P04", "待定位", SETUP, [20.9, 4.8, 19.8, 0.71, 12.3, 0.80]),
        record("JD-P05", "待定位", SETUP, observation(0.50, rng, 0.08)),
        record("JD-P06", "待定位", SETUP, observation(0.337, rng, 0)),
    ])
    return rows
