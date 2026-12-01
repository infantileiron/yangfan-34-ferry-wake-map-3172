from .manifold import WakeMap
from .reel import interpret, reel_sheet
from .runsheet import partition


def analyze(rows, parameter):
    reference, holdout, pending = partition(rows)
    wake_map = WakeMap(reference)
    metrics = wake_map.metrics(holdout, parameter)
    output = sorted(
        (interpret(row, wake_map.lookup(row, parameter)) for row in pending),
        key=lambda row: row["sample_id"],
    )
    sheet = reel_sheet(output)
    return {
        "summary": f"{len(output)} 条尾波，{len(sheet['comparison_reels'])} 条可领片对照。",
        "rows": output, "metrics": metrics,
        "notes": [
            "用标样训练标准化和二维 Isomap，留出与待定位均走同一张地图。",
            "水槽镜头变更先补标；原始空间过远或不同航态距离过近时进入复核。",
            "帆场看片记录用于缩比水槽演示，拍摄条件与标样资料一起存档。",
        ],
    }
