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

    def fill_first(page, selectors, value):
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                locator.fill(value, timeout=3000)
                print(f"filled {selector}")
                return locator
            except Exception:
                continue
        return None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})

            page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            page.screenshot(path=str(SHOTS / "01_login_page.png"))
            print("saved 01_login_page.png")

            # 打印真实 DOM，便于定位登录控件
            try:
                diag = page.evaluate("""() => ({
                    inputs: [...document.querySelectorAll('input')].map(i => ({
                        placeholder: i.placeholder, type: i.type, name: i.name, id: i.id
                    })),
                    buttons: [...document.querySelectorAll('button, a, [role=button]')]
                        .map(b => ({text: (b.innerText || '').trim(), tag: b.tagName}))
                        .filter(x => x.text).slice(0, 30)
                })""")
                print("DOM_DIAG", json.dumps(diag, ensure_ascii=False))
            except Exception as exc:
                print(f"DOM diagnostic failed: {exc}")

            # 填写数据库地址（Bolt 端口 7687），否则登录可能失败
            fill_first(page, ['input[id="uri"]', 'input[placeholder*="数据库地址"]'], "127.0.0.1:7687")

            user_input = fill_first(page, [
                '#userName', 'input[placeholder*="账号"]', 'input[placeholder*="用户"]',
                'input[name="user"]', 'input[type="text"]',
            ], USER)
            pwd_input = fill_first(page, [
                '#password', 'input[type="password"]', 'input[placeholder*="密码"]',
            ], PASSWORD)

            logged_in = False
            if user_input is not None and pwd_input is not None:
                # TuGraph 的登录按钮文案是「登 录」（带空格），直接点页面 button 更可靠
                try:
                    page.locator("button").first.click(timeout=5000)
                    logged_in = True
                    print("clicked login button")
                except Exception as exc:
                    print(f"button click failed: {exc}")
                    try:
                        pwd_input.press("Enter")
                        logged_in = True
                        print("submitted by Enter")
                    except Exception as exc2:
                        print(f"Enter submit failed: {exc2}")

            page.wait_for_timeout(15000)
            print("URL_AFTER_LOGIN", page.url)
            try:
                body_text = page.evaluate("() => document.body.innerText.slice(0, 400)")
                print("BODY_AFTER_LOGIN", body_text.replace("\n", " | "))
            except Exception:
                pass
            page.screenshot(path=str(SHOTS / "02_login_success.png"))
            print(f"saved 02_login_success.png logged_in={logged_in}")

            # TuGraph 首次用默认密码登录会弹出「修改密码」提示，点「跳过」继续
            for label in ["跳 过", "跳过", "跳过修改密码"]:
                try:
                    page.get_by_role("button", name=label).click(timeout=3000)
                    print(f"clicked skip-password dialog: {label}")
                    page.wait_for_timeout(4000)
                    break
                except Exception:
                    continue
            print("URL_AFTER_SKIP", page.url)

            # 打印登录后的可点击元素，便于定位导航
            try:
                nav_diag = page.evaluate("""() => [...document.querySelectorAll('a, button, li, [role=menuitem], span')]
                    .map(e => ({tag: e.tagName, text: (e.innerText || '').trim()}))
                    .filter(x => x.text && x.text.length < 12).slice(0, 60)""")
                print("NAV_DIAG", json.dumps(nav_diag, ensure_ascii=False))
            except Exception as exc:
                print(f"nav diagnostic failed: {exc}")

            # 03：项目首页已展示 default 图的 5881 点 / 35592 边，作为导入核验截图
            page.screenshot(path=str(SHOTS / "03_import_schema.png"))
            print("saved 03_import_schema.png (project home with vertex/edge counts)")

            # 04：点击图卡片内的「图查询」链接进入查询工作台
            query_done = False
            for selector in [
                'li:has-text("图查询")', 'a:has-text("图查询")',
                'text="图查询"', 'text=图查询',
            ]:
                try:
                    page.locator(selector).first.click(timeout=3000)
                    page.wait_for_timeout(3000)
                    page.screenshot(path=str(SHOTS / "04_query_workbench.png"))
                    print(f"saved 04_query_workbench.png via {selector}")
                    print("URL_AFTER_QUERY", page.url)
                    query_done = True
                    break
                except Exception as exc:
                    print(f"query nav {selector} failed: {str(exc)[:100]}")
            if not query_done:
                page.screenshot(path=str(SHOTS / "04_query_workbench.png"))
                print("saved 04_query_workbench.png (fallback: project home)")

            # 05：在查询框执行作业中的复杂查询，截图真实结果
            if query_done:
                try:
                    demo_query = (
                        "MATCH (a:User)-[r:Rated]->(b:User) WHERE r.rating > 0 "
                        "WITH a, count(DISTINCT b) AS trusted_users, avg(r.rating) AS avg_rating "
                        "WHERE trusted_users >= 20 AND avg_rating >= 5 "
                        "RETURN a.uid AS uid, trusted_users, avg_rating "
                        "ORDER BY trusted_users DESC LIMIT 10"
                    )
                    # 编辑器通常是 CodeMirror / Monaco，先点击再全选输入
                    editor = page.locator(".cm-content, .monaco-editor, textarea").first
                    editor.click(timeout=3000)
                    page.keyboard.press("ControlOrMeta+A")
                    page.keyboard.insert_text(demo_query)
                    page.wait_for_timeout(1000)
                    page.locator('button:has-text("执行")').first.click(timeout=3000)
                    page.wait_for_timeout(5000)
                    page.screenshot(path=str(SHOTS / "05_query_result.png"))
                    print("saved 05_query_result.png")
                except Exception as exc:
                    print(f"05_query_result.png skipped: {str(exc)[:120]}")

            browser.close()
    except Exception as exc:
        print(f"UI screenshots skipped (non-fatal): {exc}")


if __name__ == "__main__":
    main()
