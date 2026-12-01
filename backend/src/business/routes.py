from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Stage
from src.services.runs import require

from .reel import reel_sheet

router = APIRouter()


@router.get("/domain/wake-reel/{run_id}", summary="读取当前尾波与参考短片的逐条对照回放单")
def read_reel_sheet(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "计算完成后才能生成缩比尾波回放单。")
        return {"run_id": run.id, **reel_sheet(run.result["rows"])}
