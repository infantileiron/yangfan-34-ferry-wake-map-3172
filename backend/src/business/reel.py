def formatted(value):
    return round(value, 4) if value is not None else None


def interpret(row, candidate):
    issue, match = candidate["issue"], candidate.get("match")
    first = match if issue is None and candidate["gap"] >= 0.08 else None
    is_oblique = row.get("view") == "斜拍"
    if first:
        decision = "领标样对照"
    elif issue:
        decision = "补做航态标样"
    else:
        decision = "双标样复核"
    return {
        "sample_id": row["sample_id"], "capture": row["capture"], "setup": row["setup"],
        "view": row.get("view", "俯拍"),
        "nearest_candidate_id": match["sample_id"] if match else None,
        "reference_id": first["sample_id"] if first else None,
        "navigation_state": first["state"] if first else None,
        "clip": first["clip"] if first else None,
        "clip_start_s": first["clip_start_s"] if first else None,
        "alternate_id": candidate["alternative"]["sample_id"] if match else None,
        "normalized_distance": formatted(candidate.get("raw_distance")),
        "manifold_distance": formatted(candidate.get("distance")),
        "state_gap": formatted(candidate.get("gap")),
        "peak_wave_mm": row["wave_mm"],
        "decision": decision,
        "reason": "跨航态距离有足够间隔" if first else issue or "异航态标样的距离间隔不足 0.08",
    }


def reel_sheet(rows):
    return {
        "rows": rows,
        "comparison_reels": [
            {
                "sample_id": row["sample_id"], "current_capture": row["capture"],
                "view": row["view"], "reference_id": row["reference_id"], "clip": row["clip"],
                "clip_from_s": row["clip_start_s"], "clip_to_s": round(row["clip_start_s"] + 6, 2),
                "playback_speed": 0.5,
            }
            for row in rows if row["reference_id"] is not None
        ],
        "needs_reference": [
            {"sample_id": row["sample_id"], "setup": row["setup"], "view": row["view"], "reason": row["reason"]}
            for row in rows if row["decision"] == "补做航态标样"
        ],
        "dual_reference_reviews": [
            {"sample_id": row["sample_id"], "candidate_ids": [row["nearest_candidate_id"], row["alternate_id"]]}
            for row in rows if row["decision"] == "双标样复核"
        ],
    }
