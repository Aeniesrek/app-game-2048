"""2048 パズル（ブラウザで遊ぶ）＋ハイスコアランキング。

ゲームの処理はすべてブラウザ側（app/static/index.html）で行い、サーバーはスコアの保存と取得だけを担当する。
app-hosting-kit の約束事 5章の要件:
  - GET /health はデータストアに依存せず 200 を返す
  - データストアは hosting_kit.storage（ストレージアダプター）経由でのみ使う。boto3 などを直接呼ばない
  - ログは標準出力に出す。永続化が必要なデータはデータストアに置く（実行環境は毎晩削除される）

注意: スコアはクライアントの自己申告で、改ざん対策はしていない（練習用アプリのため）。
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from hosting_kit.storage import Store, get_store
from pydantic import BaseModel, Field, field_validator

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("app")

APP_NAME = os.getenv("APP_NAME", "local")
APP_VERSION = os.getenv("APP_VERSION", "local")
STATIC = Path(__file__).parent / "static"
PARTITION = "SCORE"  # スコアはすべてこのパーティションキーに格納する
MAX_SCORE = 9_999_999_999  # sk のゼロ埋め桁数（10桁）に収まる上限
MAX_TILE = 131_072  # 4x4 盤面で理論上到達できる最大タイル

app = FastAPI(title=APP_NAME)


@lru_cache(maxsize=1)
def _store() -> Store:
    return get_store()


def store_dep() -> Store:
    return _store()


StoreDep = Annotated[Store, Depends(store_dep)]


class ScoreRequest(BaseModel):
    name: str = Field(min_length=1, max_length=12)
    score: int = Field(ge=0, le=MAX_SCORE)
    max_tile: int = Field(ge=2, le=MAX_TILE)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("名前を入力してください")
        return v

    @field_validator("max_tile")
    @classmethod
    def _power_of_two(cls, v: int) -> int:
        if v & (v - 1):
            raise ValueError("max_tile は 2 のべき乗にしてください")
        return v


def sort_key(score: int, created_at: str, score_id: str) -> str:
    """sk を「ゼロ埋めスコア#作成日時#id」にする。降順の query がそのままスコアの高い順になる。"""
    return f"{score:010d}#{created_at}#{score_id}"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict:
    # データストアには接続しない（データストアの障害でタスクが異常と判定され再起動されるのを防ぐ）
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.get("/api/scores")
def top_scores(store: StoreDep, limit: int = 10) -> list[dict]:
    """スコアの高い順に返す。0 点（E2E テストの書き込みを含む）はランキングに含めない。
    0 点は降順の末尾に並ぶため、limit 件を取得してから除外しても上位の欠けは生じない。"""
    limit = max(1, min(limit, 50))
    return [
        {k: r.data[k] for k in ("id", "name", "score", "max_tile", "created_at")}
        for r in store.query(PARTITION, descending=True, limit=limit)
        if r.data["score"] > 0
    ]


@app.post("/api/scores", status_code=201)
def add_score(req: ScoreRequest, store: StoreDep) -> dict:
    entry = {
        "id": uuid.uuid4().hex[:8],
        "name": req.name,
        "score": req.score,
        "max_tile": req.max_tile,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    store.put(PARTITION, sort_key(req.score, entry["created_at"], entry["id"]), entry)
    log.info("score added id=%s score=%d max_tile=%d", entry["id"], req.score, req.max_tile)
    return entry
