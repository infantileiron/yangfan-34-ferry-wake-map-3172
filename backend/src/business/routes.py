from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Stage
from src.services import calibrations
from src.services.runs import require

router = APIRouter()


@router.get("/domain/wake-reel/{run_id}", summary="读取当前尾波与参考短片的逐条对照回放单")
def read_reel_sheet(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "计算完成后才能生成缩比尾波回放单。")
        result = run.result
        sheet = result.get("reel_sheet")
        if sheet is None:
            # 兼容早于校准功能的计算单：按结果行即时重算回放单。
            from src.business.reel import reel_sheet

            sheet = reel_sheet(result["rows"])
        return {
            "run_id": run.id,
            "calibration_version": sheet.get("calibration_version", {"status": "未启用斜拍校准", "version_no": None}),
            "state_acceptance": sheet.get("state_acceptance", []),
            **{key: value for key, value in sheet.items()
               if key not in ("calibration_version", "state_acceptance")},
        }


@router.get("/domain/calibration-versions", summary="查询斜拍校准的有效与历史版本")
def list_calibration_versions():
    return {"versions": calibrations.list_versions()}


@router.get("/domain/calibration-versions/{version_no}", summary="读取单个校准版本及验收结果")
def read_calibration_version(version_no: int):
    return calibrations.require_version(version_no)
