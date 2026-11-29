"""P9-6 part 3b: actually generate and approve Brand DNA through the UI."""
import re, sys, uuid, json
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3081"  # web 与 api 需先启动
S = []
def step(n, ok, d=""):
    S.append((n, ok, d)); print(f"{'PASS' if ok else '*** FAIL ***':14} {n}  {d}")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 1200})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))

    pg.goto(f"{BASE}/login"); pg.wait_for_load_state("networkidle")
    pg.get_by_role("button", name="注册", exact=True).click(); pg.wait_for_timeout(300)
    pg.locator("input:not([type=email]):not([type=password])").first.fill("DNA测试")
    pg.locator("input[type=email]").fill(f"dna{uuid.uuid4().hex[:8]}@example.com")
    pg.locator("input[type=password]").fill("correct-horse-1")
    pg.get_by_role("button", name="创建工作区").click(); pg.wait_for_timeout(3000)

    pg.goto(f"{BASE}/brands"); pg.wait_for_load_state("networkidle")
    pg.get_by_role("button", name="新建品牌").first.click(); pg.wait_for_timeout(400)
    pg.locator("input").nth(0).fill("DNA品牌")
    pg.get_by_role("button", name="创建", exact=True).click(); pg.wait_for_timeout(2000)
    pg.get_by_role("link", name=re.compile("DNA品牌")).first.click()
    pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(1000)

    gen = pg.get_by_role("button", name=re.compile("生成 Brand DNA"))
    step("有「生成 Brand DNA 草稿」入口", gen.count() > 0)
    gen.first.click(); pg.wait_for_timeout(12000)
    pg.screenshot(path="/tmp/p9_dna_before.png", full_page=True)

    # 可能有「待批准」提示，需要点批准
    approve = pg.get_by_role("button", name=re.compile("批准|通过|采用"))
    step("生成后出现批准入口", approve.count() > 0, f"count={approve.count()}")
    if approve.count():
        approve.first.click(); pg.wait_for_timeout(2500)
    body = pg.inner_text("body")
    step("DNA 已批准", ("已批准" in body) or ("正式版" in body), body[:60].replace("\n"," "))
    pg.screenshot(path="/tmp/p9_dna_after.png", full_page=True)

    step("无 JS 错误", len(errs) == 0, str(errs[:2]))
    b.close()

bad=[s for s in S if not s[1]]
print(f"\n{len(S)-len(bad)}/{len(S)} passed")
sys.exit(1 if bad else 0)
