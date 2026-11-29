"""P9-6: whole-product walkthrough through the real UI."""
import json, re, uuid, sys
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3081"
S = []
def step(name, ok, detail=""):
    S.append((name, ok, detail)); print(f"{'PASS' if ok else '*** FAIL ***':14} {name}  {detail}")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 1000})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    pg.goto(f"{BASE}/login"); pg.wait_for_load_state("networkidle")
    pg.get_by_role("button", name="注册", exact=True).click()
    pg.wait_for_timeout(300)
    pg.locator("input:not([type=email]):not([type=password])").first.fill("走查测试员")
    pg.locator("input[type=email]").fill(f"walk{uuid.uuid4().hex[:8]}@example.com")
    pg.locator("input[type=password]").fill("correct-horse-1")
    submit = pg.get_by_role("button", name="创建工作区")
    step("注册按钮可点击", submit.is_enabled())
    submit.click()
    pg.wait_for_timeout(3000)
    step("注册成功进入工作台", "dashboard" in pg.url, pg.url)
    pg.screenshot(path="/tmp/p9_dashboard.png", full_page=True)

    # 侧边栏每个入口都能打开
    pages = [("品牌中心","/brands"),("内容项目","/projects"),("内容创作","/contents"),
             ("内容日历","/calendar"),("资产中心","/assets"),("增长分析","/analytics"),
             ("经验库","/knowledge"),("AI 内容团队","/ai-team"),("设置","/settings")]
    for label, path in pages:
        link = pg.get_by_role("link", name=re.compile(label))
        ok_nav = link.count() > 0
        if ok_nav:
            link.first.click(); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(700)
            ok_nav = path in pg.url
        step(f"侧边栏 {label} 可到达", ok_nav, pg.url.replace(BASE,""))
    pg.screenshot(path="/tmp/p9_nav.png", full_page=True)

    step("全程无 JS 错误", len(errs) == 0, str(errs[:2]))
    b.close()

bad = [s for s in S if not s[1]]
print(f"\n{len(S)-len(bad)}/{len(S)} passed")
sys.exit(1 if bad else 0)
