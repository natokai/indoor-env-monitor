"""体調記録（FR-0035）と、保存するときの空欄の埋め（FR-0042）。"""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter

from co2_monitor.api.dependencies import (
    ConditionRepositoryDep,
    FromDateQuery,
    SettingsDep,
    ToDateQuery,
    ensure_valid_range,
)
from co2_monitor.api.schemas import DailyConditionIn, DailyConditionOut
from co2_monitor.models import ConditionEntry, DailyCondition

router = APIRouter(prefix="/conditions", tags=["conditions"])


@router.get("", response_model=list[DailyConditionOut], summary="体調記録の一覧")
async def list_conditions(
    repository: ConditionRepositoryDep,
    start: FromDateQuery,
    end: ToDateQuery,
) -> list[DailyCondition]:
    ensure_valid_range(start, end, inclusive=True)
    return await repository.list_range(start, end)


@router.put("/{date}", response_model=DailyConditionOut, summary="体調記録の登録・更新")
async def put_condition(
    date: dt.date,
    body: DailyConditionIn,
    repository: ConditionRepositoryDep,
    settings: SettingsDep,
) -> DailyCondition:
    entry = ConditionEntry(
        date=date,
        condition=body.condition,
        body_temp_c=body.body_temp_c,
        sleep_hours=body.sleep_hours,
        memo=body.memo,
    )
    # 自動の記録を始めた日からは、空の体温・睡眠時間・メモを、それより前で値のある
    # 一番近い日の値で埋めて保存する（FR-0042）
    since = settings.condition_auto_fill_since
    if since is not None and date >= since:
        entry = entry.with_blanks_filled(await repository.latest_details_before(date))
    return await repository.upsert(entry)
