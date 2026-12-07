"""在 TuGraph 服务就绪后，通过 REST API 执行实验查询并保存结果。

同时用 Playwright 打开 TuGraph Web 界面，保存登录与导入核验截图。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
SHOTS = ROOT / "screenshots"
BASE = os.environ.get("TUGraph_BASE", "http://127.0.0.1:7070")
USER = os.environ.get("TUGraph_USER", "admin")
PASSWORD = os.environ.get("TUGraph_PASSWORD", "73@TuGraph")

QUERIES = {
    "user_count": "MATCH (n:User) RETURN count(n) AS user_count",
    "edge_count": "MATCH ()-[r:Rated]->() RETURN count(r) AS edge_count",
    "labels": "CALL db.vertexLabels() YIELD label RETURN label UNION ALL CALL db.edgeLabels() YIELD label RETURN label",
    "basic_user": "MATCH (u:User {uid: 6}) RETURN u",
    "basic_edges": (
        "MATCH (a:User)-[r:Rated]->(b:User) WHERE r.rating > 0 AND a.uid = 6 "
        "RETURN a.uid AS src, b.uid AS dst, r.rating AS rating, r.datetime AS datetime "
        "ORDER BY r.rating DESC LIMIT 10"
    ),
    "rating_dist": (
        "MATCH ()-[r:Rated]->() RETURN r.rating AS rating, count(r) AS cnt "
        "ORDER BY rating"
    ),
    "complex_trust": (
        "MATCH (a:User)-[r:Rated]->(b:User) WHERE r.rating > 0 "
        "WITH a, count(DISTINCT b) AS trusted_users, avg(r.rating) AS avg_rating "
        "WHERE trusted_users >= 20 AND avg_rating >= 5 "
        "RETURN a.uid AS uid, trusted_users, avg_rating "
        "ORDER BY trusted_users DESC, avg_rating DESC LIMIT 10"
    ),
}


def wait_server(timeout: int = 180) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            requests.get(f"{BASE}/", timeout=3)
            return
        except requests.RequestException:
            time.sleep(3)
    raise RuntimeError("TuGraph web server did not start in time")


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    wait_server()

    login = requests.post(
        f"{BASE}/login", json={"user": USER, "password": PASSWORD}, timeout=30
    )
    login.raise_for_status()
    payload = login.json()
    token = payload.get("jwt") or payload.get("authorization")
    if not token:
        raise RuntimeError(f"login failed: {payload}")
    headers = {"Authorization": f"Bearer {token}"}

    output: dict[str, object] = {}
    for name, query in QUERIES.items():
        try:
            resp = requests.post(
                f"{BASE}/cypher",
                json={"graph": "default", "script": query, "timeout": 60000},
                headers=headers,
                timeout=120,
            )
            resp.raise_for_status()
            output[name] = {"query": query, "response": resp.json()}
            print(f"[{name}] ok")
        except Exception as exc:
            output[name] = {"query": query, "error": str(exc)}
            print(f"[{name}] ERROR: {exc}")

    (RESULTS / "queries.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright not installed; skip UI screenshots")
        return

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})

            page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)
            page.screenshot(path=str(SHOTS / "01_login_page.png"))

            # TuGraph Browser 使用中文标签：账号 / 密码 / 登录
            page.get_by_placeholder("账号").fill(USER, timeout=10000)
            page.get_by_placeholder("密码").fill(PASSWORD, timeout=10000)
            page.get_by_role("button", name="登录").click(timeout=10000)
            page.wait_for_timeout(5000)
            page.screenshot(path=str(SHOTS / "02_login_success.png"))

            # 建模页面展示 User / Rated 两个标签，作为导入成功的证据
            try:
                page.get_by_text("建模", exact=True).first.click(timeout=5000)
                page.wait_for_timeout(2000)
                page.screenshot(path=str(SHOTS / "03_import_schema.png"))
            except Exception as exc:  # pragma: no cover - 仅用于 CI 截图容错
                print(f"schema screenshot skipped: {exc}")

            # 查询页面截图
            try:
                page.get_by_text("查询", exact=True).first.click(timeout=5000)
                page.wait_for_timeout(1500)
                page.screenshot(path=str(SHOTS / "04_query_workbench.png"))
            except Exception as exc:  # pragma: no cover
                print(f"query screenshot skipped: {exc}")

            browser.close()
    except Exception as exc:
        print(f"UI screenshots skipped (non-fatal): {exc}")


if __name__ == "__main__":
    main()
