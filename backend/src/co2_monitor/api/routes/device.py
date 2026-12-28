"""端末への鍵の設定（FR-0009）と、記録の取り込みの履歴（FR-0026）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from co2_monitor.api.dependencies import (
    BeforeDateTimeQuery,
    DeviceDep,
    DevicePairingDep,
    ImportSchedulerDep,
)
from co2_monitor.api.schemas import DeviceImportLogOut, DevicePairingErrorOut, DevicePairingOut
from co2_monitor.models import DeviceImportLog, DevicePairingError, DevicePairingErrorCode

router = APIRouter(prefix="/device", tags=["device"])

HISTORY_LIMIT_MAX = 100
HistoryLimitQuery = Annotated[
    int, Query(ge=1, le=HISTORY_LIMIT_MAX, description="返す件数（新しい順）")
]


@router.post(
    "/pairing",
    response_model=DevicePairingOut,
    summary="端末に鍵を設定する",
    responses={
        status.HTTP_409_CONFLICT: {"model": DevicePairingErrorOut},
        status.HTTP_502_BAD_GATEWAY: {"model": DevicePairingErrorOut},
    },
)
async def pair_device(pairing: DevicePairingDep, scheduler: ImportSchedulerDep) -> DevicePairingOut:
    """設定できたら、すぐに最初の取り込みを始める。すでに同じ鍵が入っていても成功にする。"""
    try:
        await pairing.pair()
    except DevicePairingError as exc:
        unreachable = exc.code is DevicePairingErrorCode.UNREACHABLE
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY if unreachable else status.HTTP_409_CONFLICT,
            detail=exc.code.value,
        ) from exc
    scheduler.import_now()
    return DevicePairingOut(device_paired=True)


@router.get("/imports", response_model=list[DeviceImportLogOut], summary="取り込みの履歴")
async def list_device_imports(
    device: DeviceDep, limit: HistoryLimitQuery = 10, before: BeforeDateTimeQuery = None
) -> list[DeviceImportLog]:
    """新しい順に返す。続きは、最後に受け取った行の ts を before に指定して読む。"""
    return await device.list_imports(limit, before)
