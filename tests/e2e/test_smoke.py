"""E2E テスト（デプロイワークフローの手順4）。BASE_URL のアプリに実際にリクエストする。

  BASE_URL=http://127.0.0.1:8000 pytest tests/e2e

書き込みは score=0 で行う（0 点はランキングに表示されないため、実データの表示に混ざらない）。
"""

import os
import uuid

import httpx
import pytest

BASE_URL = os.getenv("BASE_URL", "").rstrip("/")
pytestmark = pytest.mark.skipif(not BASE_URL, reason="BASE_URL が未設定のため実環境のテストは実行しない")


def test_health():
    res = httpx.get(f"{BASE_URL}/health", timeout=10)
    assert res.status_code == 200 and res.json()["status"] == "ok"


def test_index_page():
    res = httpx.get(BASE_URL, timeout=10)
    assert res.status_code == 200 and "<title>2048</title>" in res.text


def test_write_score_and_read_ranking():
    name = f"e2e-{uuid.uuid4().hex[:6]}"
    res = httpx.post(f"{BASE_URL}/api/scores", json={"name": name, "score": 0, "max_tile": 2}, timeout=10)
    assert res.status_code == 201 and res.json()["name"] == name  # データストアへの書き込みが成功している
    ranking = httpx.get(f"{BASE_URL}/api/scores", timeout=10)
    assert ranking.status_code == 200 and all(r["score"] > 0 for r in ranking.json())
