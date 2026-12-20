"""ユニットテスト（クラウド不要）。データストアはアダプターのインメモリ実装を使う。"""

from fastapi.testclient import TestClient
from hosting_kit.storage import MemoryStore

from app.main import app, sort_key, store_dep


def client() -> TestClient:
    store = MemoryStore()
    app.dependency_overrides[store_dep] = lambda: store
    return TestClient(app)


def post(c: TestClient, name: str, score: int, max_tile: int = 128):
    return c.post("/api/scores", json={"name": name, "score": score, "max_tile": max_tile})


def test_health_does_not_need_storage():
    app.dependency_overrides.clear()
    res = TestClient(app).get("/health")
    assert res.status_code == 200 and res.json()["status"] == "ok"


def test_index_page():
    res = client().get("/")
    assert res.status_code == 200 and "<title>2048</title>" in res.text


def test_ranking_is_highest_first():
    c = client()
    for name, score in [("alice", 1200), ("bob", 20000), ("carol", 980), ("dave", 20000)]:
        assert post(c, name, score).status_code == 201
    ranking = c.get("/api/scores").json()
    assert [r["score"] for r in ranking] == [20000, 20000, 1200, 980]
    assert {ranking[0]["name"], ranking[1]["name"]} == {"bob", "dave"}


def test_sort_key_orders_numerically_not_lexically():
    # 文字列比較で 980 > 1200 にならないよう、スコアをゼロ埋めしている
    assert sort_key(1200, "t", "a") > sort_key(980, "t", "a")


def test_limit_and_zero_score_excluded():
    c = client()
    post(c, "e2e", 0, 2)
    for i in range(1, 13):
        post(c, f"p{i}", i * 100)
    ranking = c.get("/api/scores").json()
    assert len(ranking) == 10 and ranking[0]["score"] == 1200
    assert all(r["score"] > 0 for r in c.get("/api/scores?limit=50").json())


def test_name_is_trimmed():
    assert post(client(), "  ひろ  ", 500).json()["name"] == "ひろ"


def test_rejects_invalid_input():
    c = client()
    assert post(c, "   ", 100).status_code == 422
    assert post(c, "あ" * 13, 100).status_code == 422
    assert post(c, "x", -1).status_code == 422
    assert post(c, "x", 100, 3).status_code == 422  # 2 のべき乗でない
    assert post(c, "x", 100, 262144).status_code == 422  # 4x4 では到達できない
