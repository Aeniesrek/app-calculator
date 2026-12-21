"""電卓（ブラウザで操作）＋計算履歴。

計算は app/calculator.py（構文木を検証する安全な四則演算）、画面は app/static/ が担当する。
app-hosting-kit の約束事 5章の要件:
  - GET /health はデータストアに依存せず 200 を返す
  - データストアは hosting_kit.storage（ストレージアダプター）経由でのみ使う。boto3 などを直接呼ばない
  - ログは標準出力に出す。永続化が必要なデータはデータストアに置く（実行環境は毎晩削除される）

データ形式は旧リポジトリ（aws-calculator）と同じ:
  pk = "HISTORY"、sk = "<created_at>#<id>"、属性 = id / expression / result / created_at
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from hosting_kit.storage import Store, get_store
from pydantic import BaseModel, Field

from app.calculator import MAX_EXPRESSION_LENGTH, CalculationError, calculate

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("app")

APP_NAME = os.getenv("APP_NAME", "local")
APP_VERSION = os.getenv("APP_VERSION", "local")
STATIC = Path(__file__).parent / "static"
PARTITION = "HISTORY"  # 計算履歴はすべてこのパーティションキーに格納する

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@lru_cache(maxsize=1)
def _store() -> Store:
    return get_store()


def store_dep() -> Store:
    return _store()


StoreDep = Annotated[Store, Depends(store_dep)]


class CalculateRequest(BaseModel):
    expression: str = Field(max_length=MAX_EXPRESSION_LENGTH)


class CalculateResponse(BaseModel):
    expression: str
    result: str


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict:
    # データストアには接続しない（データストアの障害でタスクが異常と判定され再起動されるのを防ぐ）
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.post("/api/calculate", response_model=CalculateResponse)
def api_calculate(req: CalculateRequest, store: StoreDep) -> CalculateResponse:
    try:
        result = calculate(req.expression)
    except CalculationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    entry = {
        "id": uuid.uuid4().hex,
        "expression": req.expression,
        "result": result,
        "created_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
    }
    try:
        # sk を「作成日時#id」にすると、降順の query が新しい順になる
        store.put(PARTITION, f"{entry['created_at']}#{entry['id']}", entry)
    except Exception:
        # 履歴の保存に失敗しても計算結果は返す
        log.exception("履歴の保存に失敗しました")
    return CalculateResponse(expression=req.expression, result=result)


@app.get("/api/history")
def api_history(store: StoreDep, limit: int = 20) -> list[dict]:
    limit = max(1, min(limit, 100))
    try:
        records = store.query(PARTITION, descending=True, limit=limit)
    except Exception as exc:
        log.exception("履歴の取得に失敗しました")
        raise HTTPException(status_code=503, detail="履歴を取得できませんでした") from exc
    return [{k: r.data[k] for k in ("id", "expression", "result", "created_at")} for r in records]
