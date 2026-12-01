from datetime import datetime

from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class CalibrationVersion(Base):
    """斜拍校准的一个已通过整趟留出验收的有效版本。"""

    __tablename__ = "calibration_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version_no: Mapped[int] = mapped_column(unique=True)
    setup: Mapped[str] = mapped_column(String(120), index=True)
    map_setup: Mapped[str] = mapped_column(String(120))
    params: Mapped[dict] = mapped_column(JSON)
    acceptance: Mapped[dict] = mapped_column(JSON)
    fit_pair_count: Mapped[int]
    holdout_pair_count: Mapped[int]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    source_run_id: Mapped[str] = mapped_column(String(36), index=True)
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
