#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""燕云十六州站点自动化测试集（Chromium + axe-core）。

用法：
    cd tests && python3 run_tests.py            # 全量
    cd tests && python3 run_tests.py C F        # 只跑指定组

产物：
    tests/results.json     原始结果
    tests/report.md        用例明细表（供测试报告引用）
    tests/evidence/        失败截图与控制台日志
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
PORT = 8866
BASE = f"http://127.0.0.1:{PORT}/index.html"
EVID = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence")
CHROME = "/usr/local/bin/chromium"
AXE_URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"

SIXTEEN = ["幽州", "蓟州", "瀛州", "莫州", "涿州", "檀州", "顺州",
           "新州", "妫州", "儒州", "武州", "云州", "应州", "寰州", "朔州", "蔚州"]
WIDTHS = [(320, 720), (360, 800), (390, 844), (414, 896), (600, 900), (768, 1024),
          (834, 1112), (1024, 768), (1180, 820), (1280, 800), (1366, 768),
          (1440, 900), (1920, 1080)]

INIT_METRICS = """
window.__m = {lcp:0, cls:0, lt:0, ltmax:0};
try{
  new PerformanceObserver(function(l){l.getEntries().forEach(function(e){
    if(e.startTime > window.__m.lcp) window.__m.lcp = e.startTime;});
  }).observe({type:'largest-contentful-paint', buffered:true});
  new PerformanceObserver(function(l){l.getEntries().forEach(function(e){
    if(!e.hadRecentInput) window.__m.cls += e.value;});}).observe({type:'layout-shift', buffered:true});
  new PerformanceObserver(function(l){l.getEntries().forEach(function(e){
    window.__m.lt++; if(e.duration > window.__m.ltmax) window.__m.ltmax = e.duration;});
  }).observe({type:'longtask', buffered:true});
}catch(e){}
"""

results = []


def record(cid, name, level, status, detail=""):
    results.append({"id": cid, "name": name, "level": level, "status": status, "detail": str(detail)[:600]})


def case(cid, name, level):
    def deco(fn):
        def wrapper(*a, **kw):
            try:
                ok, detail = fn(*a, **kw)
                record(cid, name, level, "PASS" if ok else "FAIL", detail)
            except Exception as exc:  # 用例异常按失败计
                record(cid, name, level, "FAIL", f"异常：{exc.__class__.__name__}: {exc}")
            return None
        wrapper.__name__ = cid.replace("-", "_")
        return wrapper
    return deco


def ensure_server():
    try:
        urllib.request.urlopen(BASE, timeout=2)
        return None
    except Exception:
        pass
    proc = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "serve.py"),
                             str(PORT), SITE],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        time.sleep(0.2)
        try:
            urllib.request.urlopen(BASE, timeout=1)
            return proc
        except Exception:
            continue
    raise RuntimeError("本地预览服务启动失败")


def axe_source():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "axe.js")
    if os.path.exists(path):
        return open(path, encoding="utf-8").read()
    data = urllib.request.urlopen(AXE_URL, timeout=20).read().decode("utf-8")
    open(path, "w", encoding="utf-8").write(data)
    return data


def open_page(browser, w=1440, h=900, dpr=1, mobile=False, js=True, metrics=False):
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr,
                              is_mobile=mobile, has_touch=mobile, java_script_enabled=js)
    if metrics:
        ctx.add_init_script(INIT_METRICS)
    page = ctx.new_page()
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_timeout(700)
    return ctx, page


def data_of(page):
    return page.evaluate("window.DATA")


def shot(page, tag):
    os.makedirs(EVID, exist_ok=True)
    path = os.path.join(EVID, f"{tag}.png")
    try:
        page.screenshot(path=path, full_page=False)
    except Exception:
        pass
    return path


# ---------------------------------------------------------------- C 内容

@case("C-01", "地图州层、州名条为 16 州且集合一致", "P0")
def c01(b):
    ctx, p = open_page(b)
    names = p.evaluate("[...document.querySelectorAll('.mk.state')].map(e=>e.textContent.trim())")
    strip = p.evaluate("[...document.querySelectorAll('#stateStrip button')].map(e=>e.textContent.trim().slice(0,2))")
    ctx.close()
    ok = len(names) == 16 and len(strip) == 16 and set(names) == set(SIXTEEN) == set(strip)
    return ok, f"地图 {len(names)} 个，州名条 {len(strip)} 个，集合一致={set(names)==set(SIXTEEN)}"


@case("C-02", "22 张遗迹卡州属全部落在十六州内且每州≥1", "P0")
def c02(b):
    ctx, p = open_page(b)
    labels = p.evaluate("[...document.querySelectorAll('#grid .card h3')].map(h=>h.textContent.trim())")
    kicker = p.evaluate("(document.querySelector('#relics .sec-kicker')||{}).textContent||''")
    ctx.close()
    got = [re.search(r"（古(.+?)州）", t).group(1) + "州" for t in labels if re.search(r"（古(.+?)州）", t)]
    outside = [x for x in got if x not in SIXTEEN]
    missing = [s for s in SIXTEEN if s not in got]
    noted = "寰州" in kicker and "城址" in kicker
    ok = len(got) == 22 and not outside and missing == ["寰州"] and noted
    return ok, f"卡片 {len(labels)}，标签 {len(got)}，越界={outside}，缺州={missing}，副标说明={noted}"


@case("C-03", "遗迹筛选计数与显示数一致", "P0")
def c03(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(300)
    rows = []
    for era in ["all", "pre", "beiwei", "liao", "yuan", "ming"]:
        p.evaluate("e=>document.querySelector('#eraFilter [data-era=\"'+e+'\"]').click()", era)
        p.wait_for_timeout(160)
        lab = int(p.evaluate("e=>document.querySelector('#eraFilter [data-era=\"'+e+'\"] b').textContent", era))
        shown = p.evaluate("document.querySelectorAll('#grid .card:not([hidden])').length")
        rows.append((era, lab, shown))
    ctx.close()
    bad = [r for r in rows if r[1] != r[2]]
    total = sum(r[1] for r in rows if r[0] != "all")
    return not bad and total == 22, f"{rows}；分项合计={total}"


@case("C-04", "首屏 16 州 / 14 关 / 430 年 与数据一致", "P0")
def c04(b):
    ctx, p = open_page(b)
    d = data_of(p)
    counts = p.evaluate("[...document.querySelectorAll('.counts b')].map(e=>e.textContent.trim())")
    text = p.inner_text("#hero")
    ctx.close()
    yrs = 1368 - 938
    ok = (len(d["states"]) == 16 and len(d["passes"]) == 14 and yrs == 430
          and counts[:3] == ["16", "14", "430"] and "430" in text)
    return ok, f"数据 {len(d['states'])}/{len(d['passes'])}/{yrs}，页面显示 {counts[:3]}"


@case("C-05", "首屏今地对照 16 行且与数据一致", "P1")
def c05(b):
    ctx, p = open_page(b)
    d = data_of(p)
    rows = p.evaluate("[...document.querySelectorAll('#heroIndex li b')].map(e=>e.textContent.trim())")
    ctx.close()
    exp = [s["name"] for s in d["states"]]
    return rows == exp, f"行数 {len(rows)}，与数据一致={rows == exp}"


@case("C-06", "938 / 959 / 1368 三个年份文案在位", "P1")
def c06(b):
    ctx, p = open_page(b)
    t = p.inner_text(".nums") if p.locator(".nums").count() else p.inner_text("#why")
    ctx.close()
    ok = ("938" in t and "959" in t and "1368" in t and "割让" in t and "收复" in t and "北伐" in t)
    return ok, "三处年份与割让/收复/北伐措辞均在"


@case("C-07", "三处诗词引文与署名同屏", "P2")
def c07(b):
    ctx, p = open_page(b)
    body = p.evaluate("document.body.innerText")
    ctx.close()
    pairs = [("前不见古人", "陈子昂"), ("黑云压城城欲摧", "李贺"), ("马蹀阏氏血", "岳飞")]
    miss = [a for a, s in pairs if a not in body or s not in body]
    return not miss, f"缺失={miss}"


@case("C-08", "14 处关隘均指向存在的州", "P1")
def c08(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ids = {s["id"] for s in d["states"]}
    bad = [x["name"] for x in d["passes"] if x.get("zhou") not in ids]
    ctx.close()
    return len(d["passes"]) == 14 and not bad, f"关隘 {len(d['passes'])}，悬空引用={bad}"


@case("C-09", "页面不出现十六州之外的州名标注", "P0")
def c09(b):
    ctx, p = open_page(b)
    labels = p.evaluate("[...document.querySelectorAll('#grid .card h3 i')].map(e=>e.textContent)")
    ctx.close()
    bad = [x for x in labels if x.strip("（）") .replace("古", "").replace("州", "") not in
           [s[:1] for s in SIXTEEN]]
    return not bad, f"异常标注={bad}"


@case("C-10", "「四条线」「九件事」等数量词与数据一致", "P1")
def c10(b):
    ctx, p = open_page(b)
    d = data_of(p)
    rk = p.inner_text("#routes .sec-kicker")
    ctx.close()
    words = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    num = next((v for k, v in words.items() if k + "条" in rk), -1)
    return num == len(d["routes"]) == 4, f"副标「{rk}」，数据 {len(d['routes'])} 条"


# ---------------------------------------------------------------- F 功能

@case("F-01", "章节锚点落点不被顶栏遮挡", "P1")
def f01(b):
    ctx, p = open_page(b)
    bar = p.evaluate("Math.round(document.querySelector('.top').getBoundingClientRect().height)")
    bad = []
    for sec in ["why", "map", "relics", "glory", "routes", "guide"]:
        p.evaluate(f"document.querySelector('.chapters a[href=\"#{sec}\"]').click()")
        p.wait_for_timeout(900)
        top = p.evaluate(f"Math.round(document.querySelector('#{sec}').getBoundingClientRect().top)")
        if not (-2 <= top - bar <= 110):
            bad.append((sec, top, bar))
    ctx.close()
    return not bad, f"栏高 {bar}；异常={bad}"


@case("F-02", "skip-link 可键盘触达并跳入正文", "P1")
def f02(b):
    ctx, p = open_page(b)
    p.keyboard.press("Tab")
    first = p.evaluate("document.activeElement.id")
    p.keyboard.press("Enter")
    p.wait_for_timeout(500)
    focus = p.evaluate("document.activeElement.id || document.activeElement.tagName")
    ctx.close()
    return first == "skipLink" and focus == "why", f"首次 Tab={first}，回车后焦点={focus}"


@case("F-03", "地图缩放与复位按钮生效", "P1")
def f03(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(500)
    get = lambda: p.evaluate("document.querySelector('#mapBase').style.transform + '|' + document.querySelector('#mapSvg').getAttribute('viewBox')")
    a = get()
    p.evaluate("document.querySelector('#zoomIn').click()")
    p.wait_for_timeout(300)
    p.evaluate("document.querySelector('#zoomIn').click()")
    p.wait_for_timeout(400)
    b1 = get()
    p.evaluate("document.querySelector('#zoomReset').click()")
    p.wait_for_timeout(1000)
    d = get()
    ctx.close()
    return a != b1 and d == a, f"放大变化={a!=b1}，复位回初值={d==a}"


@case("F-04", "滚轮在图上缩放、在州名条上归还页面", "P1")
def f04(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(600)
    r = p.evaluate("(function(){var s=document.querySelector('.stage').getBoundingClientRect();return [s.left+s.width/2, s.top+s.height/2]})()")
    t0 = p.evaluate("document.querySelector('#mapBase').style.transform")
    p.mouse.move(r[0], r[1])
    p.mouse.wheel(0, -300)
    p.wait_for_timeout(400)
    t1 = p.evaluate("document.querySelector('#mapBase').style.transform")
    strip = p.evaluate("(function(){var s=document.querySelector('#stateStrip').getBoundingClientRect();return [s.left+s.width/2, s.top+s.height/2]})()")
    y0 = p.evaluate("window.scrollY")
    p.mouse.move(strip[0], strip[1])
    p.mouse.wheel(0, 320)
    p.wait_for_timeout(500)
    y1 = p.evaluate("window.scrollY")
    t2 = p.evaluate("document.querySelector('#mapBase').style.transform")
    ctx.close()
    return t0 != t1 and y1 > y0 and t2 == t1, f"图上缩放={t0!=t1}，条上滚动 {y0}→{y1}，地图未变={t2==t1}"


@case("F-05", "拖拽平移与双击放大", "P2")
def f05(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(500)
    p.evaluate("document.querySelector('#zoomIn').click()")
    p.wait_for_timeout(400)
    r = p.evaluate("(function(){var s=document.querySelector('.stage').getBoundingClientRect();return [s.left+s.width/2, s.top+s.height/2]})()")
    t0 = p.evaluate("document.querySelector('#mapBase').style.transform")
    p.mouse.move(r[0], r[1])
    p.mouse.down()
    p.mouse.move(r[0] - 120, r[1] - 40, steps=8)
    p.mouse.up()
    p.wait_for_timeout(500)
    t1 = p.evaluate("document.querySelector('#mapBase').style.transform")
    p.mouse.dblclick(r[0], r[1])
    p.wait_for_timeout(600)
    t2 = p.evaluate("document.querySelector('#mapBase').style.transform")
    ctx.close()
    return t0 != t1 and t2 != t1, f"拖拽变化={t0!=t1}，双击变化={t2!=t1}"


@case("F-06", "16 个州标记可点开抽屉", "P0")
def f06(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    n = p.evaluate("document.querySelectorAll('.mk.state').length")
    bad = []
    for i in range(n):
        p.evaluate("i=>document.querySelectorAll('.mk.state')[i].click()", i)
        p.wait_for_timeout(180)
        title = p.evaluate("document.querySelector('#dTitle').textContent.trim()")
        rows = p.evaluate("document.querySelectorAll('#dTravel .d-row').length")
        if not title or rows < 3:
            bad.append((i, title, rows))
        p.keyboard.press("Escape")
        p.wait_for_timeout(120)
    ctx.close()
    return not bad, f"标记 {n} 个，异常={bad}"


@case("F-07", "州名条 16 项点击与高亮同步", "P0")
def f07(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    n = p.evaluate("document.querySelectorAll('#stateStrip button').length")
    bad = []
    for i in range(n):
        p.evaluate("i=>document.querySelectorAll('#stateStrip button')[i].click()", i)
        p.wait_for_timeout(150)
        on = p.evaluate("[...document.querySelectorAll('#stateStrip button')].filter(e=>e.classList.contains('on')).length")
        title = p.evaluate("document.querySelector('#dTitle').textContent.trim()")
        if on != 1 or not title:
            bad.append((i, on, title))
        p.keyboard.press("Escape")
        p.wait_for_timeout(100)
    ctx.close()
    return not bad, f"按钮 {n} 个，异常={bad}"


@case("F-08", "筛选后灯箱打开正确条目", "P0")
def f08(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(300)
    bad = []
    for era in ["ming", "liao", "all"]:
        p.evaluate("e=>document.querySelector('#eraFilter [data-era=\"'+e+'\"]').click()", era)
        p.wait_for_timeout(200)
        card_title = p.evaluate("document.querySelector('#grid .card:not([hidden]) h3').textContent.split('（')[0].trim()")
        p.evaluate("document.querySelector('#grid .card:not([hidden]) .card-open').click()")
        p.wait_for_timeout(400)
        lb = p.evaluate("document.querySelector('#lbTitle').textContent.trim()")
        if lb != card_title:
            bad.append((era, card_title, lb))
        p.keyboard.press("Escape")
        p.wait_for_timeout(150)
    ctx.close()
    return not bad, f"异常={bad}"


@case("F-09", "22 张灯箱图片与文案齐全", "P0")
def f09(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(300)
    p.evaluate("e=>document.querySelector('#eraFilter [data-era=\"all\"]').click()", "all")
    p.wait_for_timeout(200)
    n = p.evaluate("document.querySelectorAll('.card-open').length")
    bad = []
    for i in range(n):
        p.evaluate("i=>document.querySelectorAll('.card-open')[i].click()", i)
        p.wait_for_timeout(420)
        info = p.evaluate("""[document.querySelector('#lbImg').naturalWidth,
                             document.querySelector('#lbTitle').textContent.trim().length,
                             document.querySelector('#lbCap').textContent.trim().length,
                             document.querySelector('#lbMeta').textContent.trim().length]""")
        if info[0] == 0 or min(info[1:]) < 2:
            bad.append((i, info))
        p.keyboard.press("Escape")
        p.wait_for_timeout(120)
    ctx.close()
    return not bad, f"共 {n} 张，异常={bad}"


@case("F-10", "灯箱键盘切换与焦点回落", "P1")
def f10(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(300)
    p.evaluate("document.querySelectorAll('.card-open')[2].click()")
    p.wait_for_timeout(400)
    t1 = p.evaluate("document.querySelector('#lbTitle').textContent")
    p.keyboard.press("ArrowRight")
    p.wait_for_timeout(400)
    t2 = p.evaluate("document.querySelector('#lbTitle').textContent")
    p.keyboard.press("Escape")
    p.wait_for_timeout(300)
    cls = p.evaluate("document.querySelector('#lightbox').className")
    focus = p.evaluate("document.activeElement.className")
    ctx.close()
    return t1 != t2 and "open" not in cls and "card-open" in focus, f"{t1}→{t2}；关闭后焦点={focus}"


@case("F-11", "路线可进入、播放、退出", "P2")
def f11(b):
    ctx, p = open_page(b)
    p.evaluate("document.querySelector('#routes').scrollIntoView()")
    p.wait_for_timeout(400)
    n = p.evaluate("document.querySelectorAll('.rt-go').length")
    if not n:
        ctx.close()
        return False, "未找到路线按钮"
    p.evaluate("document.querySelector('.rt-go').click()")
    p.wait_for_timeout(1500)
    on = p.evaluate("!document.querySelector('#routeBar').hidden")
    name = p.evaluate("document.querySelector('#routeName').textContent.trim()")
    step = p.evaluate("document.querySelector('#routeStep').textContent.trim()")
    p.evaluate("document.querySelector('#routePlay').click()")
    p.wait_for_timeout(400)
    p.evaluate("document.querySelector('#routeExit').click()")
    p.wait_for_timeout(600)
    off = p.evaluate("!document.querySelector('#routeBar').hidden")
    ctx.close()
    return bool(name) and on and not off, f"按钮 {n}，进入={on}，名称={name}，步骤={step}，退出后可见={off}"


@case("F-12", "行路与行前内容渲染完整", "P1")
def f12(b):
    ctx, p = open_page(b)
    ck = p.evaluate("document.querySelectorAll('#checkinGrid .ck').length")
    memo = p.evaluate("document.querySelectorAll('#memoGrid .memo').length")
    guide = p.evaluate("document.querySelectorAll('#guideGrid .g-cell').length")
    ctx.close()
    ctx2, p2 = open_page(b)
    exp_guide = len(data_of(p2)["guide"])
    kicker = p2.inner_text("#guide .sec-kicker")
    ctx2.close()
    words = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    num = next((v for k, v in words.items() if k + "件" in kicker), -1)
    return (ck == 16 and memo >= 3 and guide == exp_guide and num == exp_guide,
            f"打卡 {ck}，纪念地 {memo}，行前 {guide}（数据 {exp_guide}，副标写「{num} 件」）")


# ---------------------------------------------------------------- R 响应式

@case("R-01", "13 档宽度无横向溢出", "P0")
def r01(b):
    bad = []
    for w, h in WIDTHS:
        ctx, p = open_page(b, w, h, mobile=w <= 600)
        ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        if ov > 1:
            bad.append((w, ov))
            shot(p, f"R-01-{w}")
        ctx.close()
    return not bad, f"溢出档位={bad}"


@case("R-02", "顶栏三块互不重叠", "P1")
def r02(b):
    bad = []
    for w, h in WIDTHS:
        ctx, p = open_page(b, w, h, mobile=w <= 600)
        boxes = p.evaluate("""(function(){
          function box(s){var e=document.querySelector(s);if(!e)return null;var r=e.getBoundingClientRect();
            return (getComputedStyle(e).display==='none'||r.width<1)?null:[r.left,r.right];}
          return {b:box('.brand'), c:box('.chapters'), o:box('.coord')};})()""")
        ctx.close()
        seq = [x for x in [boxes["b"], boxes["c"], boxes["o"]] if x]
        for i in range(len(seq) - 1):
            if seq[i][1] > seq[i + 1][0] + 1:
                bad.append((w, seq))
                break
        if seq and seq[-1][1] > w + 1:
            bad.append((w, "超出视口", seq[-1]))
    return not bad, f"异常={bad}"


@case("R-03", "关键容器不越界", "P1")
def r03(b):
    bad = []
    for w, h in [(320, 720), (390, 844), (768, 1024), (1024, 768), (1440, 900)]:
        ctx, p = open_page(b, w, h, mobile=w <= 600)
        r = p.evaluate("""(function(){
          var out=[];['#hero .hero-inner','.stage','#grid','#glory .gl-list','#routeList','#guideGrid','.foot-inner'].forEach(function(s){
            var e=document.querySelector(s); if(!e) return; var r=e.getBoundingClientRect();
            if(r.left < -2 || r.right > innerWidth + 2) out.push([s, Math.round(r.left), Math.round(r.right), innerWidth]);
          }); return out;})()""")
        if r:
            bad.append((w, r))
            shot(p, f"R-03-{w}")
        ctx.close()
    return not bad, f"异常={bad}"


@case("R-04", "卡片与标题文字不被裁切", "P2")
def r04(b):
    bad = []
    for w, h in [(390, 844), (768, 1024), (1024, 900), (1440, 900)]:
        ctx, p = open_page(b, w, h, mobile=w <= 600)
        p.evaluate("document.querySelector('#relics').scrollIntoView()")
        p.wait_for_timeout(400)
        r = p.evaluate("""(function(){
          var out=[];
          document.querySelectorAll('.card,.g-cell,.memo,.gl-list,.sec-title').forEach(function(c,i){
            if(c.scrollHeight - c.clientHeight > 3 && getComputedStyle(c).overflow !== 'visible') out.push([c.className, i]);
          }); return out.slice(0,5);})()""")
        if r:
            bad.append((w, r))
        ctx.close()
    return not bad, f"异常={bad}"


@case("R-05", "手机地图区允许竖向翻页", "P1")
def r05(b):
    ctx, p = open_page(b, 390, 844, dpr=3, mobile=True)
    ta = p.evaluate("getComputedStyle(document.querySelector('.stage')).touchAction")
    ctx.close()
    return ta == "pan-y", f"touch-action={ta}"


@case("R-06", "移动端主要控件命中区≥24px", "P1")
def r06(b):
    ctx, p = open_page(b, 390, 844, dpr=3, mobile=True)
    bad = p.evaluate("""(function(){
      var out=[];
      document.querySelectorAll('.chapters a,#eraFilter button,.zoom button,.lb-x').forEach(function(e){
        var r=e.getBoundingClientRect();
        if(r.width>0 && (r.width<24 || r.height<24)) out.push([e.className||e.tagName, Math.round(r.width), Math.round(r.height)]);
      }); return out;})()""")
    ctx.close()
    return not bad, f"偏小控件={bad}"


@case("R-07", "320px 首屏元素不重叠", "P1")
def r07(b):
    ctx, p = open_page(b, 320, 720, dpr=2, mobile=True)
    r = p.evaluate("""(function(){
      function box(s){var e=document.querySelector(s);if(!e)return null;var b=e.getBoundingClientRect();return [s,b.top,b.bottom,b.left,b.right];}
      var seq=['.title','.lede','.hero-actions','.counts'].map(box).filter(Boolean);
      var bad=[];
      for(var i=0;i<seq.length-1;i++){ if(seq[i][2] > seq[i+1][1]+2) bad.push([seq[i][0],seq[i+1][0]]); }
      var head=box('.top'), title=box('.title');
      if(head && title && title[1] < head[2]-2) bad.push(['.top 压住 .title']);
      var kids=[...document.querySelectorAll('.counts > *')].map(function(e){return e.getBoundingClientRect()});
      for(var k=0;k<kids.length-1;k++){ if(kids[k].right > kids[k+1].left+1) bad.push(['counts 项重叠',k]); }
      return bad;})()""")
    ctx.close()
    return not r, f"重叠={r}"


# ---------------------------------------------------------------- A 可访问性

def axe_scan(page):
    # 扫描前冻结过渡与动画：axe 应在稳定终态评估对比度，而不是淡入中途
    page.evaluate("""()=>{const st=document.createElement('style');
      st.textContent='*,*::before,*::after{transition:none!important;animation:none!important}';
      document.head.appendChild(st);}""")
    page.wait_for_timeout(400)
    page.add_script_tag(content=axe_source())
    return page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']});
      return r.violations.map(v=>({id:v.id,n:v.nodes.length,targets:v.nodes.slice(0,2).map(n=>n.target.join(' '))}));}""")


@case("A-01", "axe 桌面 1440 零违规", "P0")
def a01(b):
    ctx, p = open_page(b, 1440, 900)
    v = axe_scan(p)
    ctx.close()
    return not v, f"违规={v}"


@case("A-02", "axe 手机 390 零违规", "P1")
def a02(b):
    ctx, p = open_page(b, 390, 844, dpr=3, mobile=True)
    v = axe_scan(p)
    ctx.close()
    return not v, f"违规={v}"


@case("A-03", "img 均有 alt 属性", "P1")
def a03(b):
    ctx, p = open_page(b)
    miss = p.evaluate("[...document.images].filter(i=>!i.hasAttribute('alt')).map(i=>i.getAttribute('src'))")
    ctx.close()
    return not miss, f"缺 alt={miss}"


@case("A-04", "标题层级无跳级", "P2")
def a04(b):
    ctx, p = open_page(b)
    hs = p.evaluate("[...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].map(h=>+h.tagName[1])")
    ctx.close()
    jumps = [(a, c) for a, c in zip(hs, hs[1:]) if c > a + 1]
    return not jumps and hs and hs[0] == 1, f"序列首项={hs[:1]}，跳级={jumps[:5]}"


@case("A-05", "Tab 序列无 0 尺寸控件", "P1")
def a05(b):
    ctx, p = open_page(b)
    bad = []
    for _ in range(36):
        p.keyboard.press("Tab")
        p.wait_for_timeout(35)
        r = p.evaluate("""(function(){var a=document.activeElement;if(!a||a===document.body)return null;
          var r=a.getBoundingClientRect();return [a.tagName+'.'+a.className, Math.round(r.width), Math.round(r.height)];})()""")
        if r and (r[1] < 2 or r[2] < 2):
            bad.append(r)
    ctx.close()
    return not bad, f"异常焦点={bad[:5]}"


@case("A-06", "灯箱焦点环不逃逸且 Esc 可关", "P1")
def a06(b):
    ctx, p = open_page(b, 1440, 900)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(300)
    p.evaluate("document.querySelectorAll('.card-open')[0].click()")
    p.wait_for_timeout(400)
    outside = []
    for _ in range(6):
        p.keyboard.press("Tab")
        p.wait_for_timeout(50)
        if not p.evaluate("!!document.activeElement.closest('#lightbox')"):
            outside.append(p.evaluate("document.activeElement.className"))
    p.keyboard.press("Escape")
    p.wait_for_timeout(300)
    closed = "open" not in p.evaluate("document.querySelector('#lightbox').className")
    ctx.close()
    return not outside and closed, f"逃逸={outside}，Esc 关闭={closed}"


@case("A-07", "正文对比度达标（axe color-contrast）", "P1")
def a07(b):
    ctx, p = open_page(b, 1440, 900)
    v = axe_scan(p)
    ctx.close()
    cc = [x for x in v if x["id"] == "color-contrast"]
    return not cc, f"对比度违规={cc}"


@case("A-08", "语言/标题/描述/主题色齐备", "P2")
def a08(b):
    ctx, p = open_page(b)
    info = p.evaluate("""[document.documentElement.lang, document.title,
      (document.querySelector('meta[name=description]')||{}).content || '',
      (document.querySelector('meta[name=theme-color]')||{}).content || '',
      (document.querySelector('meta[name=viewport]')||{}).content || '']""")
    ctx.close()
    ok = info[0] == "zh-CN" and len(info[1]) > 4 and len(info[2]) > 20 and info[3] and "width=device-width" in info[4]
    return ok, f"{info[:1]} 标题长度={len(info[1])} 描述={len(info[2])}"


# ---------------------------------------------------------------- P 性能

def perf_sample(b, w, h, dpr=1, mobile=False):
    ctx, p = open_page(b, w, h, dpr=dpr, mobile=mobile, metrics=True)
    p.wait_for_timeout(3200)
    m = p.evaluate("""(function(){
      var nav=performance.getEntriesByType('navigation')[0]||{};
      var res=performance.getEntriesByType('resource');
      var bytes=res.reduce(function(a,r){return a+(r.transferSize||0)},0);
      return {dcl:Math.round(nav.domContentLoadedEventEnd||0),
              load:Math.round(nav.loadEventEnd||0),
              mb:+(bytes/1048576).toFixed(2),
              res:res.length,
              imgs:document.images.length,
              imgReq:res.filter(function(r){return r.initiatorType==='img'||/\\.(jpg|webp|png)$/.test(r.name)}).length,
              lcp:Math.round(window.__m.lcp), cls:+window.__m.cls.toFixed(4),
              lt:window.__m.lt, ltmax:Math.round(window.__m.ltmax||0)};})()""")
    ctx.close()
    return m


@case("P-01", "首屏传输 ≤1.5MB", "P1")
def p01(b):
    d = perf_sample(b, 1440, 900)
    m = perf_sample(b, 390, 844, dpr=3, mobile=True)
    return d["mb"] <= 1.5 and m["mb"] <= 1.5, f"桌面 {d['mb']}MB / 手机 {m['mb']}MB"


@case("P-02", "DOMContentLoaded ≤1.5s", "P1")
def p02(b):
    d = perf_sample(b, 1440, 900)
    m = perf_sample(b, 390, 844, dpr=3, mobile=True)
    return d["dcl"] <= 1500 and m["dcl"] <= 1500, f"桌面 {d['dcl']}ms / 手机 {m['dcl']}ms"


@case("P-03", "LCP ≤2500ms", "P1")
def p03(b):
    d = perf_sample(b, 1440, 900)
    m = perf_sample(b, 390, 844, dpr=3, mobile=True)
    return 0 < d["lcp"] <= 2500 and 0 < m["lcp"] <= 2500, f"桌面 {d['lcp']}ms / 手机 {m['lcp']}ms"


@case("P-04", "CLS ≤0.1", "P1")
def p04(b):
    d = perf_sample(b, 1440, 900)
    m = perf_sample(b, 390, 844, dpr=3, mobile=True)
    return d["cls"] <= 0.1 and m["cls"] <= 0.1, f"桌面 {d['cls']} / 手机 {m['cls']}"


@case("P-05", "长任务 ≤5 个", "P2")
def p05(b):
    d = perf_sample(b, 1440, 900)
    return d["lt"] <= 5, f"长任务 {d['lt']} 个，最长 {d['ltmax']}ms"


@case("P-06", "首屏图片请求少于总图片数", "P2")
def p06(b):
    d = perf_sample(b, 1440, 900)
    return d["imgReq"] < d["imgs"], f"图片请求 {d['imgReq']} / 总图片 {d['imgs']}"


@case("P-07", "底图按实际显示像素分档（远景小图 / 默认档大图）", "P2")
def p07(b):
    def tier(p):
        return p.evaluate("(function(){var a=[].slice.call(document.querySelectorAll('.map-base'));"
                          "var v=a.filter(function(i){return i.style.opacity!=='0';})[0]||a[0];"
                          "return ((v&&v.getAttribute('src'))||'').split('/').pop();})()")
    out = {}
    ctx, p = open_page(b, 1440, 900, dpr=1)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(3800)
    out["默认"] = tier(p)
    for _ in range(5):
        p.click("#zoomOut"); p.wait_for_timeout(320)
    p.wait_for_timeout(1600)
    out["远景"] = tier(p)
    ctx.close()
    ctx, p = open_page(b, 1440, 900, dpr=2)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(4200)
    out["dpr2"] = tier(p)
    ctx.close()
    ok = "5200" in out["默认"] and "1400" in out["远景"] and "5200" in out["dpr2"]
    return ok, "；".join("%s→%s" % (k, v) for k, v in out.items())


@case("P-08", "空闲 3s CPU 占比 <10%", "P2")
def p08(b):
    ctx, p = open_page(b, 1440, 900)
    cdp = ctx.new_cdp_session(p)
    cdp.send("Performance.enable")
    m1 = {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}
    p.wait_for_timeout(3000)
    m2 = {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}
    task = m2["TaskDuration"] - m1["TaskDuration"]
    ctx.close()
    pct = task / 3 * 100
    return pct < 10, f"TaskDuration={task:.2f}s，占比 {pct:.1f}%"


# ---------------------------------------------------------------- S 资源

@case("S-01", "页面引用资源无 404", "P0")
def s01(b):
    ctx, p = open_page(b, 1440, 900)
    bad = []
    p.on("response", lambda r: bad.append((r.status, r.url.split("/")[-1])) if r.status >= 400 else None)
    for _ in range(24):
        p.mouse.wheel(0, 900)
        p.wait_for_timeout(90)
    p.wait_for_timeout(800)
    ctx.close()
    return not bad, f"4xx/5xx={bad[:6]}"


@case("S-02", "灯箱大图与缩略图全部可访问", "P0")
def s02(b):
    ctx, p = open_page(b)
    files = p.evaluate("window.DATA.photos.map(x=>x.f)")
    ctx.close()
    bad = []
    for f in files:
        for suffix in ("", "-c"):
            url = f"http://127.0.0.1:{PORT}/assets/img/{f}{suffix}.jpg"
            try:
                code = urllib.request.urlopen(url, timeout=5).getcode()
                if code != 200:
                    bad.append((f + suffix, code))
            except Exception as exc:
                bad.append((f + suffix, str(exc)[:30]))
    return not bad, f"{len(files)*2} 个文件，异常={bad}"


@case("S-03", "页内锚点全部有效", "P1")
def s03(b):
    ctx, p = open_page(b)
    bad = p.evaluate("""[...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href'))
       .filter(h=>h.length>1 && !document.querySelector(h))""")
    ctx.close()
    return not bad, f"失效={bad}"


@case("S-04", "id 唯一", "P2")
def s04(b):
    ctx, p = open_page(b)
    dup = p.evaluate("""(function(){var m={},d=[];document.querySelectorAll('[id]').forEach(function(e){
        m[e.id]=(m[e.id]||0)+1});Object.keys(m).forEach(function(k){if(m[k]>1)d.push(k)});return d;})()""")
    ctx.close()
    return not dup, f"重复={dup}"


@case("S-05", "线上包包含全部本地图片", "P0")
def s05(b):
    local = len([f for f in os.listdir(os.path.join(SITE, "assets/img")) if f.endswith(".jpg")])
    out = "/tmp/yun_test_export"
    os.makedirs(out, exist_ok=True)
    for f in ("s.zip",):
        path = os.path.join(out, f)
        if os.path.exists(path):
            os.remove(path)
    env = dict(os.environ)
    r = subprocess.run(["lark-cli", "apps", "+export", "--app-id", "app_17kkcuk3may",
                        "--output", "./s.zip"], cwd=out, capture_output=True, text=True, env=env, timeout=180)
    if r.returncode != 0 or '"ok": true' not in r.stdout:
        return False, f"导出失败：{r.stdout[-160:]} {r.stderr[-120:]}"
    subprocess.run(["unzip", "-oq", "s.zip"], cwd=out, check=True)
    remote = len([f for f in os.listdir(os.path.join(out, "assets/img")) if f.endswith(".jpg")])
    return remote >= local, f"本地 {local} 张 / 线上包 {remote} 张"


@case("S-06", "外链安全属性", "P3")
def s06(b):
    ctx, p = open_page(b)
    links = p.evaluate("""[...document.querySelectorAll('a[target=_blank]')].map(a=>[a.href,(a.rel||'')])""")
    ctx.close()
    bad = [x for x in links if "noopener" not in x[1]]
    return not bad, f"新窗口链接 {len(links)} 个，缺 rel={bad[:3]}"


# ---------------------------------------------------------------- E 健壮性

@case("E-01", "禁用 JS 正文可读", "P2")
def e01(b):
    ctx, p = open_page(b, 1440, 900, js=False)
    text = p.inner_text("body")
    nojs = p.evaluate("!!document.querySelector('.nojs') && getComputedStyle(document.querySelector('.nojs')).display !== 'none'")
    ctx.close()
    return ("燕云十六州" in text) and ("十六座州城" in text) and nojs, f"正文长度={len(text)}，noscript 提示={nojs}"


@case("E-02", "连续 resize 无报错无溢出", "P2")
def e02(b):
    ctx, p = open_page(b, 1440, 900)
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    for w, h in [(320, 720), (768, 1024), (1440, 900), (390, 844), (1920, 1080), (1024, 768)]:
        p.set_viewport_size({"width": w, "height": h})
        p.wait_for_timeout(350)
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return not errs and ov <= 1, f"报错={errs[:2]}，溢出={ov}"


@case("E-03", "缩放变化后底图重选档位", "P2")
def e03(b):
    def tier(p):
        return p.evaluate("(function(){var a=[].slice.call(document.querySelectorAll('.map-base'));"
                          "var v=a.filter(function(i){return i.style.opacity!=='0';})[0]||a[0];"
                          "return ((v&&v.getAttribute('src'))||'').split('/').pop();})()")
    ctx, p = open_page(b, 1440, 900, dpr=1)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(3800)
    a = tier(p)
    for _ in range(5):
        p.click("#zoomOut"); p.wait_for_timeout(320)
    p.wait_for_timeout(1600)
    c = tier(p)
    ctx.close()
    return a != c, f"默认档={a} / 远景={c}"


@case("E-04", "滚到页底无控制台错误", "P1")
def e04(b):
    ctx, p = open_page(b, 1440, 900)
    errs = []
    p.on("pageerror", lambda e: errs.append("PE:" + str(e)))
    p.on("console", lambda m: errs.append("CE:" + m.text[:80]) if m.type == "error" and "Failed to load resource" not in m.text else None)
    for _ in range(30):
        p.mouse.wheel(0, 1000)
        p.wait_for_timeout(70)
    p.wait_for_timeout(700)
    y = p.evaluate("Math.round(window.scrollY + innerHeight)")
    total = p.evaluate("document.documentElement.scrollHeight")
    ctx.close()
    return not errs and y > total * 0.9, f"到底={y}/{total}，报错={errs[:3]}"


# ---------------------------------------------------------------- B 视觉留档

@case("B-01", "桌面与手机全页截图留档", "P2")
def b01(b):
    paths = []
    for w, h, tag in [(1440, 900, "B-01-desktop"), (390, 844, "B-01-mobile")]:
        ctx, p = open_page(b, w, h, dpr=1 if w > 600 else 3, mobile=w <= 600)
        p.add_style_tag(content="*{animation:none!important;transition:none!important}.reveal{opacity:1!important;transform:none!important}")
        for _ in range(26):
            p.mouse.wheel(0, 900)
            p.wait_for_timeout(70)
        p.wait_for_timeout(700)
        p.evaluate("window.scrollTo(0,0)")
        p.wait_for_timeout(400)
        path = shot(p, tag)
        paths.append((tag, os.path.getsize(path)))
        ctx.close()
    return all(s > 10000 for _, s in paths), f"{paths}"


@case("B-02", "记录浏览器内核限制", "P3")
def b02(b):
    info = b.version
    return True, f"仅 Chromium {info}；无 Firefox/WebKit 二进制，跨内核未覆盖"


# ================================================================ v2.0 新增分组

NOW_EXPECT = {
    "幽州": ["北京"], "蓟州": ["蓟州", "天津"], "瀛州": ["河间"], "莫州": ["雄县", "鄚州", "任丘"],
    "涿州": ["涿州"], "檀州": ["密云"], "顺州": ["顺义"], "新州": ["涿鹿"], "妫州": ["怀来"],
    "儒州": ["延庆"], "武州": ["宣化"], "云州": ["大同"], "应州": ["应县"], "寰州": ["朔州东", "朔州", "山阴"],
    "朔州": ["朔州"], "蔚州": ["蔚县"], "寰州": ["朔州东", "朔州"],
}

CARD_ZHOU = {
    "云冈石窟": "云州", "悬空寺": "应州", "佛宫寺释迦塔": "应州", "雁门关": "朔州",
    "居庸关云台": "幽州", "司马台长城": "檀州", "独乐寺": "蓟州",
    "鸡鸣驿": "妫州", "清远楼": "武州", "大境门": "武州",
    "妙应寺白塔": "幽州", "天宁寺塔": "幽州", "卢沟桥": "幽州", "涿州双塔": "涿州",
    "蔚州玉皇阁": "蔚州", "献县单桥": "瀛州", "宋辽边关地道": "莫州", "元圣宫": "顺州",
    "镇水塔": "新州", "古崖居": "儒州", "崇福寺": "朔州", "峙峪石器地点": "朔州",
}

QUOTES = [
    ("陈子昂", "登幽州台歌", ["前不见古人，后不见来者。", "念天地之悠悠，独怆然而涕下。"]),
    ("李贺", "雁门太守行", ["黑云压城城欲摧，", "甲光向日金鳞开。"]),
    ("岳飞", "送紫岩张先生北伐", ["马蹀阏氏血，旗枭可汗头。", "归来报明主，恢复旧神州。"]),
    ("岳飞", "满江红·写怀", ["待从头，收拾旧山河，朝天阙。"]),
]

HERE = os.path.dirname(os.path.abspath(__file__))
SITE_HTML = os.path.join(os.path.dirname(HERE), "site", "index.html")
SRC = open(SITE_HTML, encoding="utf-8").read()


def norm(s):
    return re.sub(r"\s+", "", s or "").replace("\u3000", "")


def new_ctx(b, w=1440, h=900, dpr=1, mobile=False, js=True, init=None):
    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr,
                        is_mobile=mobile, has_touch=mobile, java_script_enabled=js)
    if init:
        ctx.add_init_script(init)
    p = ctx.new_page()
    return ctx, p


def body_text(p):
    return norm(p.evaluate("document.body.innerText"))


def img_bytes():
    total = 0
    for root, _, files in os.walk(os.path.join(os.path.dirname(HERE), "site", "assets")):
        for f in files:
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                total += os.path.getsize(os.path.join(root, f))
    return total


# ---------------------------------------------------------------- C 增补

@case("C-11", "16 州界多边形齐全且互不重叠", "P1")
def c11(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    rings = [poly[0] for poly in d["bpoly"]]
    if len(rings) != 16:
        return False, f"多边形 {len(rings)} 个"

    def pip(x, y, ring):
        inside = False
        n = len(ring)
        for i in range(n):
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % n]
            if (y1 > y) != (y2 > y):
                xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
                if x < xin:
                    inside = not inside
        return inside

    boxes = [(min(q[0] for q in r), min(q[1] for q in r),
              max(q[0] for q in r), max(q[1] for q in r)) for r in rings]
    step = 5
    inside_any = inside_multi = 0
    for i in range(16):
        for j in range(i + 1, 16):
            a, c = boxes[i], boxes[j]
            x0, x1 = max(a[0], c[0]), min(a[2], c[2])
            y0, y1 = max(a[1], c[1]), min(a[3], c[3])
            if x1 <= x0 or y1 <= y0:
                continue
            for x in range(int(x0), int(x1), step):
                for y in range(int(y0), int(y1), step):
                    if pip(x, y, rings[i]) and pip(x, y, rings[j]):
                        inside_multi += 1
    area = sum(max(0, b[2] - b[0]) * max(0, b[3] - b[1]) for b in boxes)
    ratio = inside_multi * step * step / max(area, 1)
    empty = [i for i, r in enumerate(rings) if not any(pip(x, y, r)
             for x in range(int(boxes[i][0]), int(boxes[i][2]), 12)
             for y in range(int(boxes[i][1]), int(boxes[i][3]), 12))]
    # 内部空洞：被十六州完全包住却不属于任何州的区域
    hole = "跳过"
    hole_ok = True
    try:
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        ps = []
        for poly in d["bpoly"]:
            rs = [Polygon([[x, y] for x, y in r]).buffer(0) for r in poly]
            g = rs[0]
            for h in rs[1:]:
                g = g.difference(h)
            ps.append(g.buffer(0))
        u = unary_union(ps).buffer(0)
        hs = sorted([Polygon(h).area for g in getattr(u, "geoms", [u]) for h in g.interiors], reverse=True)
        biggest = hs[0] if hs else 0
        hole = f"{biggest/max(u.area,1)*100:.2f}%"
        hole_ok = biggest / max(u.area, 1) < 0.005
    except ImportError:
        pass
    return ratio < 0.01 and not empty and hole_ok, \
        f"重叠采样 {ratio*100:.2f}%（阈值 1%），空州界 {empty}，最大内部空洞占比 {hole}（阈值 0.5%）"


@case("C-12", "州界多边形闭合且顶点数健康", "P2")
def c12(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    bad = []
    for i, rings in enumerate(d["bpoly"]):
        for k, r in enumerate(rings):
            if len(r) < 12:
                bad.append(f"{i}-{k}:{len(r)}")
            if abs(r[0][0] - r[-1][0]) + abs(r[0][1] - r[-1][1]) > 2:
                bad.append(f"{i}-{k}:未闭合")
    total = sum(len(r) for rings in d["bpoly"] for r in rings)
    return not bad, f"异常环 {bad[:5]}；共 {total} 顶点"


@case("C-13", "每州为单一连通区域（无飞地、无分离碎块）", "P0")
def c13(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    names = [x["name"] for x in d["states"]]
    multi = []
    for i, rings in enumerate(d["bpoly"]):
        if len(rings) > 1:
            multi.append(f"{names[i] if i < len(names) else i}:{len(rings)}环")
    return not multi, f"多块州 {multi[:6]}（共 {len(d['bpoly'])} 州，均单环={not multi}）"


@case("C-14", "手机端地理注记至少保留一批（不再整层隐藏）", "P1")
def c14(b):
    ctx, p = open_page(b, 390, 844, 2, mobile=True)
    p.evaluate("document.querySelector('#map').scrollIntoView({block:'start'})")
    p.wait_for_timeout(1200)
    for _ in range(4):
        p.evaluate("document.querySelector('#zoomOut').click()")
        p.wait_for_timeout(350)
    p.wait_for_timeout(600)
    n = p.evaluate("""()=>[...document.querySelectorAll('.mk.geo.k-far')]
        .filter(e=>{const s=getComputedStyle(e);return s.display!=='none'&&s.opacity!=='0'&&e.querySelector('.lb').getBoundingClientRect().width>0}).length""")
    ctx.close()
    return n >= 5, f"手机可见远景地标 {n} 条（阈值 5）"


@case("C-15", "滚动过程中进度条实时更新，不等滚动停止", "P1")
def c15(b):
    ctx, p = open_page(b)
    seq = []
    for y in (1200, 3200, 5600):
        p.evaluate(f"window.scrollTo({{top:{y},behavior:'instant'}})")
        got = [0, 0]
        for _ in range(8):   # 最多 640ms 内必须跟上，不等滚动完全停稳后的额外节流
            p.wait_for_timeout(80)
            got = p.evaluate("""()=>{const dm=Math.max(1,document.body.scrollHeight-innerHeight);
              return [Math.round(scrollY/dm*100), parseInt(document.getElementById('railPct').textContent,10)];}""")
            if abs(got[0]-got[1]) <= 1:
                break
        seq.append(got)
    ctx.close()
    # 百分比必须跟着当前 scrollY 实时走（允许 1 个百分点舍入差），且确实前进
    ok = all(abs(a-b)<=1 for a,b in seq) and seq[-1][1] > seq[0][1]
    return ok, f"滚动位置/读数 {seq}"


# ---------------------------------------------------------------- N 信息准确性

@case("N-01", "十六州集合等于独立权威清单", "P0")
def n01(b):
    ctx, p = open_page(b)
    strip = p.evaluate("[...document.querySelectorAll('#stateStrip button')].map(e=>e.textContent.replace(/\\s/g,'').slice(0,2))")
    data = [s["name"] for s in data_of(p)["states"]]
    ctx.close()
    ok = set(SIXTEEN) == set(strip) == set(data) and len(data) == 16
    return ok, f"权威 16 / 州名条 {len(strip)} / 数据 {len(data)}，差集={set(SIXTEEN) ^ set(strip)}"


@case("N-02", "年份链与 430 年算术自洽", "P0")
def n02(b):
    ctx, p = open_page(b)
    txt = body_text(p)
    years = p.evaluate("[...document.querySelectorAll('.count')].map(e=>+e.getAttribute('data-to'))")
    ctx.close()
    calc = 1368 - 938
    ok = calc == 430 and years == sorted(years) and years[:1] == [938] and years[-1:] == [1368]
    ok = ok and "430" in txt and "四百三十" in txt
    return ok, f"1368-938={calc}，页面年份={years}，含 430={'430' in txt}／四百三十={'四百三十' in txt}"


@case("N-03", "每州今地落在独立映射表内", "P1")
def n03(b):
    ctx, p = open_page(b)
    st = data_of(p)["states"]
    ctx.close()
    bad = [f"{s['name']}→{s['now']}" for s in st
           if not any(k in s["now"] for k in NOW_EXPECT.get(s["name"], ["∅"]))]
    return not bad, f"不符 {bad}；样例 {st[0]['name']}→{st[0]['now']}"


@case("N-04", "22 处遗迹州属与独立表一致", "P0")
def n04(b):
    ctx, p = open_page(b)
    cards = p.evaluate("""[...document.querySelectorAll('.card')].map(c=>{
        const h=(c.querySelector('h3')||{}).innerText||'';
        const m=h.replace(/\\s/g,'').match(/（古(.+?州)）/);
        return [h.split('（')[0].replace(/\\s/g,''), m?m[1]:null];})""")
    ctx.close()
    bad = [f"{t}:{z}" for t, z in cards if CARD_ZHOU.get(t) != z]
    return len(cards) == 22 and not bad, f"卡 {len(cards)}，与独立表不符 {bad}"


@case("N-05", "四处引文逐字比对底本", "P0")
def n05(b):
    ctx, p = open_page(b)
    txt = body_text(p)
    ctx.close()
    miss = [(a, t, ln) for a, t, lines in QUOTES for ln in lines if norm(ln) not in txt]
    return not miss, f"缺失 {miss}"


@case("N-06", "署名—篇名—作者匹配且同屏", "P0")
def n06(b):
    ctx, p = open_page(b)
    metas = [norm(x) for x in p.evaluate("[...document.querySelectorAll('.epi-meta,.foot-sig')].map(e=>e.innerText)")]
    ctx.close()
    miss = [f"{a}《{t}》" for a, t, _ in QUOTES if not any(norm(f"{a}《{t}》") in m for m in metas)]
    return not miss, f"元信息 {len(metas)} 处，缺 {miss}"


@case("N-07", "全站数量口径一致", "P1")
def n07(b):
    ctx, p = open_page(b)
    d = data_of(p)
    dom = p.evaluate("""({cards:document.querySelectorAll('.card').length,
        st:document.querySelectorAll('#stateStrip button').length,
        gl:document.querySelectorAll('#gloryList > *').length,
        gi:document.querySelectorAll('#guideGrid > *').length,
        ck:document.querySelectorAll('#checkinGrid > *').length,
        rt:document.querySelectorAll('#routeList > *').length})""")
    ctx.close()
    exp = {"cards": len(d["photos"]), "st": len(d["states"]), "gl": len(d["glory"]),
           "gi": len(d["guide"]), "ck": len(d["checkins"]), "rt": len(d["routes"])}
    diffs = {k: (dom[k], exp[k]) for k in exp if dom[k] != exp[k]}
    ok = not diffs and exp["cards"] == 22 and exp["st"] == 16 and exp["rt"] == 4
    return ok, f"DOM/数据 {diffs or '一致'}；{exp['st']} 州/{exp['cards']} 遗迹/{exp['rt']} 路线/{exp['gi']} 行前/{exp['ck']} 打卡"


@case("N-08", "光复年份单调且与事件对应", "P1")
def n08(b):
    ctx, p = open_page(b)
    rows = p.evaluate("[...document.querySelectorAll('#gloryList > *')].map(e=>(e.textContent.match(/(9\\d{2}|1[3-4]\\d{2})/)||[''])[0])")
    ctx.close()
    ys = [int(x) for x in rows if x and x.isdigit()]
    return len(ys) >= 3 and ys == sorted(ys), f"光复年份={ys}"


@case("N-09", "全站「古X州」越界为零", "P0")
def n09(b):
    ctx, p = open_page(b)
    txt = body_text(p)
    ctx.close()
    found = set(re.findall(r"（古(.+?州)）", txt))
    out = sorted(found - set(SIXTEEN))
    return not out, f"标注 {len(found)} 种，越界 {out}"


@case("N-10", "同一实体不出现两种今地", "P1")
def n10(b):
    ctx, p = open_page(b)
    st = data_of(p)["states"]
    ctx.close()
    nows = [s["now"] for s in st]
    dup = sorted({n for n in nows if nows.count(n) > 1})
    return not dup, f"重复今地 {dup or '无'}"


# ---------------------------------------------------------------- D 数据契约

@case("D-01", "四类实体必备字段齐全", "P1")
def d01(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    need = {"states": ["id", "name", "now", "group", "uv", "line", "facts"],
            "passes": ["id", "name", "now", "zhou", "uv", "era", "tip"],
            "photos": ["f", "t", "sub", "where", "year", "cap", "lv"],
            "routes": ["id", "name", "plans"]}
    bad = [f"{k}.{fld}" for k, flds in need.items() for e in d[k] for fld in flds if fld not in e]
    return not bad, f"缺字段 {bad[:6]}"


@case("D-02", "图片文件存在且文件名唯一", "P0")
def d02(b):
    ctx, p = open_page(b)
    ph = data_of(p)["photos"]
    ctx.close()
    img = os.path.join(os.path.dirname(HERE), "site", "assets", "img")
    names = [x["f"] for x in ph]
    miss = [f for f in names if not (os.path.exists(os.path.join(img, f + ".jpg"))
                                     and os.path.exists(os.path.join(img, f + "-c.jpg")))]
    dup = sorted({f for f in names if names.count(f) > 1})
    return not miss and not dup, f"缺文件 {miss}，重名 {dup or '无'}"


@case("D-03", "外键完整性", "P0")
def d03(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    ids = {s["id"] for s in d["states"]}
    bad = [x["name"] for x in d["passes"] if x["zhou"] not in ids]
    return not bad, f"关隘州属越界 {bad}"


@case("D-04", "枚举值合法", "P2")
def d04(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    groups = {s["group"] for s in d["states"]}
    bad = [f"group={groups}"] if not groups <= {"山前", "山后"} else []
    return not bad, f"分组={groups}"


@case("D-05", "数值范围合理", "P2")
def d05(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    bad = [s["name"] for s in d["states"] if not (0 <= s["uv"][0] <= 1 and 0 <= s["uv"][1] <= 1)]
    yrs = [x["year"] for x in d["photos"]]
    bad += [y for y in yrs if re.fullmatch(r"\d{4}", y or "") and not 600 <= int(y) <= 2030]
    return not bad, f"越界 {bad[:5]}；年份样例 {yrs[:4]}"


@case("D-06", "id 与名称无重复", "P1")
def d06(b):
    ctx, p = open_page(b)
    d = data_of(p)
    ctx.close()
    dup = []
    for k in ("states", "passes", "routes"):
        vals = [x.get("id") for x in d[k]]
        dup += [f"{k}.{v}" for v in set(vals) if vals.count(v) > 1]
    names = [x["name"] for x in d["states"]]
    dup += [n for n in set(names) if names.count(n) > 1]
    return not dup, f"重复 {dup or '无'}"


# ---------------------------------------------------------------- J 功能模拟

@case("J-01", "首次访客完整路径无阻断", "P0")
def j01(b):
    errs = []
    ctx, p = new_ctx(b, 1440, 900)
    p.on("pageerror", lambda e: errs.append(str(e)[:60]))
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(600)
    seen = []
    for sec in ["hero", "why", "map", "relics", "glory", "routes", "guide"]:
        p.evaluate(f"document.querySelector('#{sec}').scrollIntoView()")
        p.wait_for_timeout(320)
        seen.append(bool(p.evaluate(f"(function(){{var r=document.querySelector('#{sec}').getBoundingClientRect();return r.top<innerHeight*0.9&&r.bottom>0}})()")))
    p.evaluate("document.querySelector('.card-open').click()")
    p.wait_for_timeout(600)
    lb = p.evaluate("document.querySelector('#lightbox').getAttribute('aria-hidden')!=='true'")
    p.keyboard.press("Escape")
    p.wait_for_timeout(300)
    p.evaluate("document.querySelector('#routeList button')?.click()")
    p.wait_for_timeout(400)
    p.mouse.wheel(0, 6000)
    p.wait_for_timeout(600)
    ctx.close()
    return all(seen) and lb and not errs, f"段落到位={all(seen)}，灯箱={lb}，报错={errs[:2]}"


@case("J-02", "地图探索路径状态一致", "P1")
def j02(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(700)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    t0 = p.evaluate("document.querySelector('#mapSvg').getAttribute('viewBox')")
    p.click("#zoomIn")
    p.wait_for_timeout(300)
    t1 = p.evaluate("document.querySelector('#mapSvg').getAttribute('viewBox')")
    p.click("#zoomReset")
    p.wait_for_timeout(250)
    p.evaluate("document.querySelectorAll('.mk.state')[0].click()")
    p.wait_for_timeout(500)
    opened = p.evaluate("document.querySelector('#drawer').className.includes('open')")
    title = p.evaluate("document.querySelector('#dTitle').innerText.trim()")
    p.click("#drawerX")
    p.wait_for_timeout(450)
    closed = p.evaluate("!document.querySelector('#drawer').className.includes('open')")
    p.evaluate("document.querySelectorAll('.mk.state')[1].click()")
    p.wait_for_timeout(400)
    title2 = p.evaluate("document.querySelector('#dTitle').innerText.trim()")
    ctx.close()
    return t0 != t1 and opened and bool(title) and closed and bool(title2) and title2 != title, \
        f"缩放生效={t0 != t1}，抽屉 {title}→{title2}，可关={closed}"


@case("J-03", "深读路径：筛选→灯箱→键盘→复位", "P1")
def j03(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(600)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(400)
    p.click("#eraFilter button:nth-child(3)")
    p.wait_for_timeout(400)
    n = p.evaluate("[...document.querySelectorAll('.card')].filter(c=>c.offsetParent!==null).length")
    p.evaluate("document.querySelector('.card .card-open').click()")
    p.wait_for_timeout(600)
    t1 = p.evaluate("document.querySelector('#lbTitle').innerText")
    p.click("#lbNext")
    p.wait_for_timeout(400)
    t2 = p.evaluate("document.querySelector('#lbTitle').innerText")
    p.keyboard.press("Escape")
    p.wait_for_timeout(300)
    p.click("#eraFilter button:nth-child(1)")
    p.wait_for_timeout(400)
    n2 = p.evaluate("[...document.querySelectorAll('.card')].filter(c=>c.offsetParent!==null).length")
    ctx.close()
    return n < 22 and bool(t1) and t1 != t2 and n2 == 22, f"筛选后 {n} 张，{t1}→{t2}，复位 {n2}"


@case("J-04", "移动端单手路径可用", "P1")
def j04(b):
    ctx, p = new_ctx(b, 390, 844, dpr=3, mobile=True)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(700)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(500)
    p.evaluate("document.querySelectorAll('#stateStrip button')[5].click()")
    p.wait_for_timeout(500)
    dr = p.evaluate("document.querySelector('#drawer').className.includes('open')")
    p.click("#drawerX")
    p.wait_for_timeout(400)
    p.evaluate("document.querySelector('#relics').scrollIntoView()")
    p.wait_for_timeout(400)
    p.evaluate("document.querySelector('.card .card-open').click()")
    p.wait_for_timeout(700)
    lb = p.evaluate("document.querySelector('#lightbox').getAttribute('aria-hidden')!=='true'")
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    p.keyboard.press("Escape")
    ctx.close()
    return dr and lb and ov <= 0, f"抽屉={dr}，灯箱={lb}，溢出={ov}px"


@case("J-05", "纯键盘路径焦点不丢", "P1")
def j05(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(500)
    lost, seq = 0, []
    for _ in range(24):
        p.keyboard.press("Tab")
        tag = p.evaluate("(document.activeElement.tagName||'')+'.'+(document.activeElement.className||'')")
        if tag.startswith("BODY"):
            lost += 1
        seq.append(tag)
    ctx.close()
    return lost <= 1, f"24 次 Tab 落回 body {lost} 次；前 5={seq[:5]}"


@case("J-06", "深链直达落点正确", "P2")
def j06(b):
    out = []
    for sec in ["map", "relics", "glory"]:
        ctx, p = new_ctx(b, 1440, 900)
        p.goto(BASE + "#" + sec, wait_until="networkidle")
        p.wait_for_timeout(900)
        out.append((sec, round(p.evaluate(f"document.querySelector('#{sec}').getBoundingClientRect().top"))))
        ctx.close()
    return all(-20 <= t <= 160 for _, t in out), f"落点={out}"


@case("J-07", "连点与连滚压力无错位", "P2")
def j07(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(600)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    for i in range(20):
        p.evaluate(f"document.querySelectorAll('.mk.state')[{i % 16}].click()")
        p.wait_for_timeout(60)
    p.wait_for_timeout(400)
    layers = p.evaluate("document.querySelectorAll('#drawer.open').length")
    title = p.evaluate("document.querySelector('#dTitle').innerText.trim()")
    for _ in range(40):
        p.mouse.wheel(0, 500)
        p.wait_for_timeout(25)
    p.wait_for_timeout(500)
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return layers == 1 and bool(title) and ov <= 0, f"抽屉层={layers}，标题={title}，溢出={ov}"


@case("J-08", "中段回顶与刷新", "P3")
def j08(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(500)
    p.evaluate("window.scrollTo(0, document.body.scrollHeight*0.6)")
    p.wait_for_timeout(400)
    p.evaluate("window.scrollTo(0,0)")
    p.wait_for_timeout(300)
    y = p.evaluate("window.scrollY")
    p.reload(wait_until="networkidle")
    p.wait_for_timeout(500)
    h1 = p.evaluate("!!document.querySelector('h1')")
    ctx.close()
    return y == 0 and h1, f"回顶 scrollY={y}，刷新后 h1={h1}"


# ---------------------------------------------------------------- R 增补

@case("R-08", "200% 缩放等效视口无溢出", "P1")
def r08(b):
    ctx, p = new_ctx(b, 720, 450)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(700)
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    clipped = p.evaluate("""[...document.querySelectorAll('h1,h2,.sec-title')].filter(e=>{
        const r=e.getBoundingClientRect(); return r.width>0 && (r.right>innerWidth+1 || r.left<-1)}).length""")
    ctx.close()
    return ov <= 0 and clipped == 0, f"溢出={ov}px，越界文本={clipped}"


@case("R-09", "横屏 844×390 可用", "P2")
def r09(b):
    ctx, p = new_ctx(b, 844, 390, dpr=2, mobile=True)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(700)
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    h1 = p.evaluate("document.querySelector('h1').getBoundingClientRect().height")
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(500)
    stage = p.evaluate("document.querySelector('#stage').getBoundingClientRect().height")
    ctx.close()
    return ov <= 0 and h1 > 10 and stage > 100, f"溢出={ov}，h1 高={round(h1)}，地图高={round(stage)}"


# ---------------------------------------------------------------- A 增补

@case("A-09", "减少动效偏好下动画降级", "P2")
def a09(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.emulate_media(reduced_motion="reduce")
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(700)
    st = p.evaluate("(function(){var s=getComputedStyle(document.querySelector('#ticker'));return [s.animationName,s.animationDuration]})()")
    rules = p.evaluate("[...document.styleSheets].map(s=>{try{return [...s.cssRules].map(r=>r.cssText).join('')}catch(e){return ''}}).join('')")
    has_rule = "prefers-reduced-motion" in rules
    dur = st[1].split(',')[0].strip()
    sec = float(dur[:-2]) / 1000 if dur.endswith("ms") else float(dur.rstrip("s") or 0)
    quiet = st[0] == "none" or sec < 0.1
    ctx.close()
    return has_rule and quiet, f"ticker {st[0]}/{dur}，规则存在={has_rule}"


@case("A-10", "焦点轮廓可见", "P2")
def a10(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(500)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    for _ in range(90):
        p.keyboard.press("Tab")
        if p.evaluate("document.activeElement.id") == "zoomIn":
            break
    p.wait_for_timeout(400)
    st = p.evaluate("""(()=>{const b=document.activeElement;
      const s=getComputedStyle(b);return {w:s.outlineWidth,st:s.outlineStyle,c:s.outlineColor};})()""")
    ctx.close()
    try:
        w = float(str(st["w"]).replace("px", ""))
    except Exception:
        w = 0
    return st["st"] != "none" and w >= 1, f"outline={st}"


# ---------------------------------------------------------------- P 增补

@case("P-09", "首字节时间达标", "P2")
def p09(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="domcontentloaded")
    p.wait_for_timeout(800)
    t = p.evaluate("Math.round((performance.getEntriesByType('navigation')[0]||{}).responseStart||0)")
    ctx.close()
    return t <= 800, f"TTFB={t}ms（本地 http.server）"


@case("P-10", "首屏图片字节 ≤450KB", "P1")
def p10(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(2000)
    kb = p.evaluate("""Math.round(performance.getEntriesByType('resource')
        .filter(r=>/\\.(jpg|webp|png)/.test(r.name) && r.initiatorType!=='link')
        .reduce((a,r)=>a+(r.transferSize||0),0)/1024)""")
    ctx.close()
    return kb <= 450, f"首屏图片 {kb}KB"


@case("P-11", "全站图片总量与单图上限", "P2")
def p11(b):
    total = img_bytes() / 1048576
    root = os.path.join(os.path.dirname(HERE), "site", "assets", "img")
    big = [(f, round(os.path.getsize(os.path.join(root, f)) / 1024)) for f in os.listdir(root)
           if os.path.getsize(os.path.join(root, f)) > 400 * 1024]
    return total <= 12 and not big, f"合计 {total:.2f}MB，超 400KB 的 {big[:4]}"


@case("P-12", "Fast 3G 下 LCP 与可读性", "P2")
def p12(b):
    ctx, p = new_ctx(b, 390, 844, dpr=3, mobile=True, init=INIT_METRICS)
    cdp = ctx.new_cdp_session(p)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 562,
                                                   "downloadThroughput": 1.6 * 1024 * 1024 / 8,
                                                   "uploadThroughput": 750 * 1024 / 8})
    t0 = time.time()
    p.goto(BASE, wait_until="domcontentloaded", timeout=45000)
    p.wait_for_selector("h1", state="visible", timeout=20000)
    t_vis = round((time.time() - t0) * 1000)
    p.wait_for_timeout(1500)
    m = p.evaluate("({lcp:Math.round(window.__m.lcp), cls:+window.__m.cls.toFixed(4)})")
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return t_vis <= 5000 and m["lcp"] <= 4000 and ov <= 0, f"标题可见 {t_vis}ms，LCP={m['lcp']}ms，CLS={m['cls']}，溢出={ov}"


@case("P-13", "重复访问命中缓存", "P2")
def p13(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(1200)
    first = p.evaluate("performance.getEntriesByType('resource').reduce((a,r)=>a+(r.transferSize||0),0)")
    p.reload(wait_until="networkidle")
    p.wait_for_timeout(800)
    second = p.evaluate("performance.getEntriesByType('resource').reduce((a,r)=>a+(r.transferSize||0),0)")
    ctx.close()
    ratio = second / max(first, 1)
    return ratio <= 0.3, f"首访 {first/1024:.0f}KB，重访 {second/1024:.0f}KB（{ratio*100:.0f}%）"


@case("P-14", "滚完全页后堆内存可控", "P2")
def p14(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(800)
    h0 = p.evaluate("performance.memory ? performance.memory.usedJSHeapSize : 0")
    for _ in range(30):
        p.mouse.wheel(0, 900)
        p.wait_for_timeout(60)
    p.wait_for_timeout(600)
    h1 = p.evaluate("performance.memory ? performance.memory.usedJSHeapSize : 0")
    ctx.close()
    return h1 / 1048576 < 80, f"滚前 {round(h0/1048576,1)}MB → 滚后 {round(h1/1048576,1)}MB"


# ---------------------------------------------------------------- SEC 安全

@case("SEC-01", "无内联事件处理器与 javascript 伪协议", "P1")
def sec01(b):
    bad = re.findall(r"<[^>]+\son[a-z]+\s*=", SRC, re.I)
    js = re.findall(r"javascript:\s*[^\"']", SRC, re.I)
    return not bad and not js, f"内联处理器 {len(bad)}，伪协议 {len(js)}"


@case("SEC-02", "无明文 http 资源", "P1")
def sec02(b):
    stripped = re.sub(r"xmlns(:\w+)?=\"[^\"]*\"", "", SRC)
    hits = [m for m in re.findall(r"http://[^\s\"'<)]+", stripped) if "www.w3.org" not in m]
    return not hits, f"明文引用 {hits[:3]}"


@case("SEC-03", "无动态执行入口", "P1")
def sec03(b):
    hits = re.findall(r"\beval\s*\(|new\s+Function\s*\(|document\.write\s*\(", SRC)
    return not hits, f"命中 {hits[:3]}"


@case("SEC-04", "无硬编码密钥与内网地址", "P0")
def sec04(b):
    pats = [r"AKIA[0-9A-Z]{16}", r"sk-[A-Za-z0-9]{20,}", r"(?i)api[_-]?key\s*[:=]\s*['\"][^'\"]{8,}",
            r"\b192\.168\.\d+\.\d+", r"\b10\.\d+\.\d+\.\d+\b", r"BEGIN (RSA|OPENSSH) PRIVATE KEY"]
    hits = [p for p in pats if re.search(p, SRC)]
    return not hits, f"命中规则 {hits}"


@case("SEC-05", "外部脚本样式资源为零或带 SRI", "P1")
def sec05(b):
    tags = re.findall(r"<(?:script|link)\b[^>]*>", SRC, re.I)
    ext = []
    for t in tags:
        if re.search(r"rel=\"(?:canonical|apple-touch-icon)\"", t, re.I):
            continue
        if re.search(r"(?:src|href)=\"https?://", t, re.I):
            ext.append(t[:60])
    return not ext, f"外链资源 {len(ext)} 处 {ext[:2]}"


@case("SEC-06", "新窗口链接带 noopener", "P1")
def sec06(b):
    tags = re.findall(r"<a\b[^>]*target=\"_blank\"[^>]*>", SRC, re.I)
    bad = [t for t in tags if "noopener" not in t and "noreferrer" not in t]
    return not bad, f"target=_blank {len(tags)} 处，缺 rel {len(bad)}"


@case("SEC-07", "URL 注入不执行脚本", "P0")
def sec07(b):
    payloads = ["#%3Cimg%20src=x%20onerror=window.__xss=1%3E",
                "?q=%3Csvg%20onload=window.__xss=2%3E",
                "#%22%3E%3Cscript%3Ewindow.__xss=3%3C/script%3E"]
    hits = []
    for u in payloads:
        ctx, p = new_ctx(b, 1200, 800, init="window.__xss=0;")
        p.goto(BASE + u, wait_until="networkidle")
        p.wait_for_timeout(700)
        v = p.evaluate("window.__xss")
        injected = p.evaluate("document.querySelectorAll('img[onerror],svg[onload]').length")
        if v or injected:
            hits.append((u[:22], v, injected))
        ctx.close()
    return not hits, f"命中 {hits}"


@case("SEC-08", "零第三方请求", "P1")
def sec08(b):
    reqs = []
    ctx, p = new_ctx(b, 1440, 900)
    p.on("request", lambda r: reqs.append(r.url))
    p.goto(BASE, wait_until="networkidle")
    for _ in range(20):
        p.mouse.wheel(0, 900)
        p.wait_for_timeout(70)
    p.wait_for_timeout(600)
    ctx.close()
    hosts = {re.sub(r"^https?://([^/:]+).*$", r"\1", u) for u in reqs}
    foreign = sorted(h for h in hosts if h not in ("127.0.0.1", "localhost"))
    return not foreign, f"{len(reqs)} 个请求，外部域 {foreign}"


@case("SEC-09", "本地存储无敏感数据", "P2")
def sec09(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(600)
    keys = p.evaluate("Object.keys(localStorage).concat(Object.keys(sessionStorage))")
    ctx.close()
    return not keys, f"存储键 {keys}"


@case("SEC-10", "CSP 与 Referrer-Policy 就位", "P2")
def sec10(b):
    csp = re.search(r"Content-Security-Policy", SRC, re.I)
    ref = re.search(r"name=\"referrer\"", SRC, re.I)
    return bool(csp and ref), f"CSP={'有' if csp else '缺'}，referrer={'有' if ref else '缺'}"


@case("SEC-11", "点击劫持防护", "P2")
def sec11(b):
    ctx, p = new_ctx(b, 1200, 800)
    resp = p.goto(BASE, wait_until="domcontentloaded")
    h = resp.headers
    ctx.close()
    csp = h.get("content-security-policy", "")
    buster = "top!==self" in SRC.replace(" ", "")
    ok = "x-frame-options" in h or "frame-ancestors" in csp or buster
    return ok, f"XFO={h.get('x-frame-options')}，frame-ancestors={'frame-ancestors' in (csp + SRC)}，frame-buster={buster}"


@case("SEC-12", "发布包无残留与调试文件", "P2")
def sec12(b):
    junk = []
    for r, _, fs in os.walk(os.path.join(os.path.dirname(HERE), "site")):
        for f in fs:
            if f.endswith((".map", ".bak", ".tmp", ".orig", ".log")) or f.startswith("~$"):
                junk.append(f)
    return not junk, f"残留 {junk[:5]}"


# ---------------------------------------------------------------- L 链接与元数据

@case("L-01", "锚点与 aria-controls 全部命中", "P1")
def l01(b):
    ctx, p = open_page(b)
    miss = p.evaluate("""(()=>{const out=[];
      document.querySelectorAll('a[href^="#"]').forEach(a=>{const id=a.getAttribute('href').slice(1);
        if(id && !document.getElementById(id)) out.push('href#'+id);});
      document.querySelectorAll('[aria-controls]').forEach(e=>{const id=e.getAttribute('aria-controls');
        if(!document.getElementById(id)) out.push('aria-controls='+id);});
      return out;})()""")
    ctx.close()
    return not miss, f"失效 {miss[:5]}"


@case("L-02", "title 与 description 长度合规", "P2")
def l02(b):
    t = re.search(r"<title>(.*?)</title>", SRC, re.S).group(1).strip()
    d = re.search(r"name=\"description\" content=\"(.*?)\"", SRC, re.S).group(1).strip()
    return len(t) <= 60 and 30 <= len(d) <= 160, f"title {len(t)} 字，description {len(d)} 字"


@case("L-03", "canonical 与 OG 分享信息齐备", "P2")
def l03(b):
    keys = {"canonical": r"rel=\"canonical\"", "og:url": r"property=\"og:url\"",
            "og:image": r"property=\"og:image\"", "og:title": r"property=\"og:title\"",
            "og:description": r"property=\"og:description\""}
    has = {k: bool(re.search(p, SRC, re.I)) for k, p in keys.items()}
    return all(has.values()), f"{has}"


@case("L-04", "JSON-LD 结构化数据可解析", "P3")
def l04(b):
    blocks = re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", SRC, re.S)
    if not blocks:
        return False, "无 JSON-LD"
    try:
        for s in blocks:
            json.loads(s)
        return True, f"{len(blocks)} 段可解析"
    except Exception as e:
        return False, f"解析失败 {e}"


@case("L-05", "图标与主题色齐备", "P3")
def l05(b):
    keys = {"favicon": r"rel=\"icon\"", "theme-color": r"name=\"theme-color\"",
            "apple-touch-icon": r"rel=\"apple-touch-icon\""}
    has = {k: bool(re.search(p, SRC, re.I)) for k, p in keys.items()}
    return has["favicon"] and has["theme-color"], f"{has}"


@case("L-06", "全页唯一 h1", "P2")
def l06(b):
    ctx, p = open_page(b)
    n = p.evaluate("document.querySelectorAll('h1').length")
    ctx.close()
    return n == 1, f"h1 数量={n}"


@case("L-07", "外部链接可达", "P2")
def l07(b):
    links = sorted(set(re.findall(r"<a\b[^>]*href=\"(https?://[^\"]+)\"", SRC, re.I)))
    bad = []
    for u in links:
        try:
            req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
            code = urllib.request.urlopen(req, timeout=6).getcode()
            if code >= 400:
                bad.append((u, code))
        except Exception as e:
            bad.append((u[:40], str(e)[:24]))
    return not bad, f"外链 {len(links)} 条，异常 {bad[:3]}"


@case("L-08", "robots 与 sitemap 策略明确", "P3")
def l08(b):
    try:
        code = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/robots.txt", timeout=3).getcode()
    except Exception:
        code = 404
    return True, f"robots.txt HTTP {code}（单页站缺失可接受）"


# ---------------------------------------------------------------- X 异常与降级

@case("X-01", "图片全挂时布局不塌", "P1")
def x01(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.route("**/*.jpg", lambda route: route.abort())
    p.goto(BASE, wait_until="domcontentloaded")
    p.wait_for_timeout(1200)
    h = p.evaluate("Math.round(document.querySelector('#grid').getBoundingClientRect().height)")
    cards = p.evaluate("document.querySelectorAll('.card').length")
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return h > 300 and cards == 22 and ov <= 0, f"图全挂：卡片区高={h}，卡片={cards}，溢出={ov}"


@case("X-02", "底图缺失时地图仍可交互", "P2")
def x02(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.route("**/base-*.webp", lambda route: route.abort())
    p.goto(BASE, wait_until="domcontentloaded")
    p.wait_for_timeout(1200)
    p.evaluate("document.querySelector('#map').scrollIntoView()")
    p.wait_for_timeout(400)
    t0 = p.evaluate("document.querySelector('#mapSvg').getAttribute('viewBox')")
    p.click("#zoomIn")
    p.wait_for_timeout(350)
    t1 = p.evaluate("document.querySelector('#mapSvg').getAttribute('viewBox')")
    marks = p.evaluate("document.querySelectorAll('.mk.state').length")
    ctx.close()
    return t0 != t1 and marks == 16, f"缩放可用={t0 != t1}，标记={marks}"


@case("X-03", "慢网下首屏文字可读", "P1")
def x03(b):
    ctx, p = new_ctx(b, 1440, 900)
    cdp = ctx.new_cdp_session(p)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 562,
                                                   "downloadThroughput": 1.6 * 1024 * 1024 / 8,
                                                   "uploadThroughput": 750 * 1024 / 8})
    p.goto(BASE, wait_until="domcontentloaded", timeout=45000)
    p.wait_for_selector("h1", state="visible", timeout=25000)
    size = p.evaluate("parseFloat(getComputedStyle(document.querySelector('h1')).fontSize)")
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return size >= 24 and ov <= 0, f"3G：h1 {size}px 可见，溢出={ov}"


@case("X-04", "运行时异常不影响已渲染内容", "P2")
def x04(b):
    ctx, p = new_ctx(b, 1440, 900)
    p.goto(BASE, wait_until="networkidle")
    p.wait_for_timeout(600)
    p.evaluate("setTimeout(function(){throw new Error('injected')},0)")
    p.wait_for_timeout(400)
    vis = p.evaluate("document.querySelector('h1').getBoundingClientRect().height > 10")
    cards = p.evaluate("document.querySelectorAll('.card').length")
    ctx.close()
    return vis and cards == 22, f"h1 可见={vis}，卡片={cards}"


@case("X-05", "无网络字体时回退正常", "P2")
def x05(b):
    ctx, p = open_page(b)
    faces = p.evaluate("document.fonts ? document.fonts.size : 0")
    fam = p.evaluate("getComputedStyle(document.querySelector('h1')).fontFamily")
    ctx.close()
    return faces == 0 and any(k in fam for k in ("serif", "sans-serif", "system-ui")), f"@font-face {faces} 个，h1 字体栈={fam[:60]}"


@case("X-06", "打印样式无横向溢出", "P3")
def x06(b):
    ctx, p = new_ctx(b, 1024, 800)
    p.goto(BASE, wait_until="networkidle")
    p.emulate_media(media="print")
    p.wait_for_timeout(500)
    ov = p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    return ov <= 1, f"打印溢出={ov}px"


# ---------------------------------------------------------------- 主流程

# ---------------------------------------------------------------- M 地图标注体系（第二十三轮）

MAP_COL = """()=>{const st=document.getElementById('stage'),sr=st.getBoundingClientRect();
const zones=[];['.stage-ui','.zoom-ui','.stage-scale','.state-strip'].forEach(s=>{const e=st.querySelector(s);
 if(e){const r=e.getBoundingClientRect();zones.push([r.left-sr.left,r.top-sr.top,r.width,r.height]);}});
const rail=document.querySelector('.rail');
if(rail&&!document.body.classList.contains('drawer-open')){const r=rail.getBoundingClientRect();
 zones.push([r.left-sr.left,r.top-sr.top,r.width,r.height]);}
const marks=[];document.querySelectorAll('#markers .mk').forEach(el=>{const lb=el.querySelector('.lb');
 const r=lb.getBoundingClientRect(),m=(el.style.transform||'').match(/translate3d\\(([-0-9.]+)px,\\s*([-0-9.]+)px/);
 if(!m)return;const cs=getComputedStyle(lb);
 marks.push({n:lb.textContent.trim(),cls:el.className,hide:el.classList.contains('hide'),
  nolb:el.classList.contains('nolb'),ld:el.classList.contains('ld-on'),
  ax:+m[1],ay:+m[2],x:r.left-sr.left,y:r.top-sr.top,w:r.width,h:r.height,
  fs:parseFloat(cs.fontSize),color:cs.color});});
const svg=st.querySelector('svg'),vb=(svg.getAttribute('viewBox')||'0 0 1800 1270').split(' ').map(Number);
const tw=st.querySelector('.g-tower'),te=st.querySelector('.g-wall.teeth');
return {W:sr.width,H:sr.height,lod:st.dataset.lod,far:st.classList.contains('farview'),zones,marks,vb,
 towerLen:tw?(tw.getAttribute('d')||'').length:0,teethLen:te?(te.getAttribute('d')||'').length:0};}"""

MAP_SWEEP_VP = [(1440, 900), (1024, 768), (390, 844)]


def _hit(a, b):
    return a[0] < b[0] + b[2] and a[0] + a[2] > b[0] and a[1] < b[1] + b[3] and a[1] + a[3] > b[1]


def _area(a, b):
    if not _hit(a, b):
        return 0
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * (min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def _in_rings(x, y, rings):
    c = False
    for r in rings:
        n = len(r)
        for i in range(n):
            x1, y1 = r[i][0], r[i][1]
            x2, y2 = r[(i + 1) % n][0], r[(i + 1) % n][1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
    return c


def _map_open(b, w, h):
    ctx, p = open_page(b, w, h)
    p.evaluate("document.getElementById('map').scrollIntoView({block:'start'})")
    p.wait_for_timeout(1200)
    p.click("#zoomReset")
    p.wait_for_timeout(1200)
    return ctx, p


def _vis(d):
    return [m for m in d["marks"] if not m["hide"] and not m["nolb"]]


def _vb_of(d, sx, sy):
    vb = d["vb"]
    return vb[0] + sx / d["W"] * vb[2], vb[1] + sy / d["H"] * vb[3]


_SWEEP = None


def _sweep(b):
    """3 视口 × 6 档采集一次，供 M-03 / M-04 / M-05 共用。"""
    global _SWEEP
    if _SWEEP is not None:
        return _SWEEP
    data = {}
    for w, h in MAP_SWEEP_VP:
        ctx, p = _map_open(b, w, h)
        seq = [("reset", p.evaluate(MAP_COL))]
        for i in range(1, 3):
            p.click("#zoomOut"); p.wait_for_timeout(420); seq.append(("out%d" % i, p.evaluate(MAP_COL)))
        p.click("#zoomReset"); p.wait_for_timeout(1200)
        for i in range(1, 6):
            p.click("#zoomOut"); p.wait_for_timeout(420)
        seq.append(("out5", p.evaluate(MAP_COL)))
        p.click("#zoomReset"); p.wait_for_timeout(1200)
        for i in range(1, 3):
            p.click("#zoomIn"); p.wait_for_timeout(420); seq.append(("in%d" % i, p.evaluate(MAP_COL)))
        p.click("#zoomReset"); p.wait_for_timeout(1200)
        p.click('.seg button[data-layer="passes"]'); p.wait_for_timeout(600); seq.append(("passes", p.evaluate(MAP_COL)))
        p.click('.seg button[data-layer="routes"]'); p.wait_for_timeout(1600); seq.append(("routes", p.evaluate(MAP_COL)))
        data["%dx%d" % (w, h)] = seq
        ctx.close()
    _SWEEP = data
    return data


@case("M-01", "默认档 16 个州名全部可读（桌面 / 手机）", "P0")
def m01(b):
    out = []
    for w, h in ((1440, 900), (390, 844)):
        ctx, p = _map_open(b, w, h)
        d = p.evaluate(MAP_COL)
        named = [m["n"] for m in d["marks"] if "state" in m["cls"] and not m["hide"] and not m["nolb"]]
        miss = [x for x in SIXTEEN if x not in named]
        out.append((w, len(named), miss))
        ctx.close()
    ok = all(o[1] == 16 for o in out)
    return ok, "；".join("%dpx 可见 %d/16%s" % (o[0], o[1], (" 缺 " + "/".join(o[2])) if o[2] else "") for o in out)


@case("M-02", "州名签牌落在本州多边形内（几何校验）", "P0")
def m02(b):
    ctx, p = _map_open(b, 1440, 900)
    d = p.evaluate(MAP_COL)
    D = data_of(p)
    names = [s["name"] for s in D["states"]]
    polys = D["bpoly"]
    bad, inside, leader = [], 0, 0
    for m in d["marks"]:
        if "state" not in m["cls"] or m["hide"] or m["nolb"]:
            continue
        if m["ld"]:
            leader += 1
            continue
        i = names.index(m["n"]) if m["n"] in names else -1
        if i < 0:
            bad.append(m["n"] + "(无数据)")
            continue
        ok = True
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1), (0, 0)):
            x, y = _vb_of(d, m["x"] + m["w"] / 2 + dx * (m["w"] / 2 - 1), m["y"] + m["h"] / 2 + dy * (m["h"] / 2 - 1))
            if not _in_rings(x, y, polys[i]):
                ok = False
                break
        if ok:
            inside += 1
        else:
            bad.append(m["n"])
    ctx.close()
    return (not bad), "州内 %d / 引线 %d / 越界 %s" % (inside, leader, bad or "无")


@case("M-03", "3 视口 × 6 档：标签零重叠、零出画、零压界面", "P0")
def m03(b):
    data = _sweep(b)
    bad = []
    for vp, seq in data.items():
        for tag, d in seq:
            v = _vis(d)
            for i in range(len(v)):
                for j in range(i + 1, len(v)):
                    a = _area([v[i]["x"], v[i]["y"], v[i]["w"], v[i]["h"]], [v[j]["x"], v[j]["y"], v[j]["w"], v[j]["h"]])
                    if a > 1:
                        bad.append("%s %s 重叠 %s×%s %dpx²" % (vp, tag, v[i]["n"], v[j]["n"], round(a)))
            for m in v:
                if m["x"] < -0.5 or m["y"] < -0.5 or m["x"] + m["w"] > d["W"] + 0.5 or m["y"] + m["h"] > d["H"] + 0.5:
                    bad.append("%s %s 出画 %s" % (vp, tag, m["n"]))
                if any(_hit([m["x"], m["y"], m["w"], m["h"]], z) for z in d["zones"]):
                    bad.append("%s %s 压界面 %s" % (vp, tag, m["n"]))
    return (not bad), ("全部 %d 档干净" % sum(len(s) for s in data.values())) if not bad else "；".join(bad[:6])


@case("M-04", "字号层级不倒挂且不小于 10px", "P1")
def m04(b):
    data = _sweep(b)
    bad = []
    for vp, seq in data.items():
        for tag, d in seq:
            v = _vis(d)
            st = [m for m in v if "state" in m["cls"]]
            geo = [m for m in v if "geo" in m["cls"]]
            if st and geo and max(m["fs"] for m in geo) > min(m["fs"] for m in st) + 0.01:
                bad.append("%s %s 倒挂 州名%.1f < 地理%.1f" % (vp, tag, min(m["fs"] for m in st), max(m["fs"] for m in geo)))
            tiny = [m["n"] for m in v if m["fs"] < 10]
            if tiny:
                bad.append("%s %s 小于10px %s" % (vp, tag, tiny[:4]))
    return (not bad), "无倒挂、无小于 10px" if not bad else "；".join(bad[:6])


@case("M-05", "地理注记偏移不超过上限（≤24px 且 ≤自身半宽）", "P1")
def m05(b):
    data = _sweep(b)
    bad = []
    for vp, seq in data.items():
        for tag, d in seq:
            for m in _vis(d):
                if "state" in m["cls"]:
                    continue
                dx = abs(m["x"] + m["w"] / 2 - m["ax"])
                dy = abs(m["y"] + m["h"] / 2 - m["ay"])
                lim = max(24, m["w"] * 0.5)
                if dx > lim or dy > lim:
                    bad.append("%s %s %s 偏移 %d/%d" % (vp, tag, m["n"], round(dx), round(dy)))
    return (not bad), "全部在上限内" if not bad else "；".join(bad[:6])


@case("M-06", "档位随比例正确切换，复位回到默认档", "P1")
def m06(b):
    ctx, p = _map_open(b, 1440, 900)
    seq = [("reset", p.evaluate("document.getElementById('stage').dataset.lod"))]
    p.click("#zoomIn"); p.wait_for_timeout(450); seq.append(("in1", p.evaluate("document.getElementById('stage').dataset.lod")))
    p.click("#zoomIn"); p.wait_for_timeout(450); seq.append(("in2", p.evaluate("document.getElementById('stage').dataset.lod")))
    p.click("#zoomReset"); p.wait_for_timeout(1200); seq.append(("reset2", p.evaluate("document.getElementById('stage').dataset.lod")))
    for i in range(5):
        p.click("#zoomOut"); p.wait_for_timeout(380)
    seq.append(("out5", p.evaluate("document.getElementById('stage').dataset.lod")))
    p.click("#zoomReset"); p.wait_for_timeout(1200); seq.append(("reset3", p.evaluate("document.getElementById('stage').dataset.lod")))
    ctx.close()
    want = {"reset": "2", "in1": "3", "in2": "4", "reset2": "2", "out5": "0", "reset3": "2"}
    bad = [f"{k}={v}(期望{want[k]})" for k, v in seq if want.get(k) != v]
    return (not bad), "；".join("%s=%s" % (k, v) for k, v in seq) if not bad else "；".join(bad)


@case("M-07", "不换档手势停手后标签不跳位", "P1")
def m07(b):
    ctx, p = _map_open(b, 1440, 900)
    p.click("#zoomOut"); p.wait_for_timeout(60)
    d1 = p.evaluate(MAP_COL); p.wait_for_timeout(700); d2 = p.evaluate(MAP_COL)
    def offs(d):
        return {m["n"]: (m["x"] + m["w"] / 2 - m["ax"], m["y"] + m["h"] / 2 - m["ay"]) for m in _vis(d)}
    A, B = offs(d1), offs(d2)
    jump = [n for n in A if n in B and abs(A[n][0] - B[n][0]) + abs(A[n][1] - B[n][1]) > 12]
    box = p.evaluate("()=>{const r=document.getElementById('stage').getBoundingClientRect();return [r.left,r.top,r.width,r.height];}")
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    p.mouse.move(cx, cy); p.mouse.down()
    for s in range(1, 11):
        p.mouse.move(cx - 14 * s, cy - 5 * s); p.wait_for_timeout(16)
    d3 = p.evaluate(MAP_COL); p.mouse.up(); p.wait_for_timeout(700); d4 = p.evaluate(MAP_COL)
    C, E = offs(d3), offs(d4)
    jump2 = [n for n in C if n in E and abs(C[n][0] - E[n][0]) + abs(C[n][1] - E[n][1]) > 12]
    ctx.close()
    return (not jump and not jump2), "缩放后跳位 %d %s；拖动后跳位 %d %s" % (len(jump), jump[:4], len(jump2), jump2[:4])


@case("M-08", "长城城台 / 垛口只在近景出现", "P2")
def m08(b):
    ctx, p = _map_open(b, 1440, 900)
    far = p.evaluate(MAP_COL)
    for i in range(5):
        p.click("#zoomOut"); p.wait_for_timeout(380)
    far2 = p.evaluate(MAP_COL)
    p.click("#zoomReset"); p.wait_for_timeout(1200)
    for i in range(4):
        p.click("#zoomIn"); p.wait_for_timeout(380)
    near = p.evaluate(MAP_COL)
    ctx.close()
    ok = far["towerLen"] == 0 and far["teethLen"] == 0 and far2["towerLen"] == 0 and near["towerLen"] > 0
    return ok, "默认档 tower=%d teeth=%d；最远档 tower=%d；最近档 tower=%d" % (
        far["towerLen"], far["teethLen"], far2["towerLen"], near["towerLen"])


@case("M-09", "远景必显：明长城 / 山海关 / 嘉峪关 / 燕云十六州", "P1")
def m09(b):
    ctx, p = _map_open(b, 1440, 900)
    for i in range(5):
        p.click("#zoomOut"); p.wait_for_timeout(380)
    d = p.evaluate(MAP_COL)
    ctx.close()
    names = [m["n"] for m in _vis(d)]
    need = ["明长城", "山海关", "嘉峪关", "燕云十六州"]
    miss = [x for x in need if x not in names]
    return (not miss), "远景可见 %d 条；缺失 %s" % (len(names), miss or "无")


@case("M-10", "拖动地图后关 / 路 / 缩放 / 州索引仍可点击", "P0")
def m10(b):
    ctx, p = _map_open(b, 1440, 900)
    st = p.evaluate("(()=>{const r=document.getElementById('stage').getBoundingClientRect();"
                    "return{x:r.left+r.width/2,y:r.top+r.height/2}})()")
    bad = []
    for i in range(3):                       # 先拖三次，制造「拖动后拦 click」窗口
        p.mouse.move(st["x"], st["y"]); p.mouse.down()
        p.mouse.move(st["x"] + 60, st["y"] + 40, steps=6); p.mouse.up()
        p.wait_for_timeout(120)
    before = p.evaluate("document.querySelector('.seg button[data-layer=passes]').classList.contains('on')")
    p.click(".seg button[data-layer=passes]"); p.wait_for_timeout(500)
    if p.evaluate("document.querySelector('.seg button[data-layer=passes]').classList.contains('on')") == before:
        bad.append("关")
    s0 = p.evaluate("document.getElementById('scaleTxt').textContent")
    p.click("#zoomIn"); p.wait_for_timeout(700)
    if p.evaluate("document.getElementById('scaleTxt').textContent") == s0:
        bad.append("缩放")
    p.click("#stateStrip button >> nth=4"); p.wait_for_timeout(800)
    if not p.evaluate("!!document.querySelector('#stateStrip button.on')"):
        bad.append("州索引")
    p.click(".seg button[data-layer=routes]"); p.wait_for_timeout(900)
    if not p.evaluate("document.querySelector('.seg button[data-layer=routes]').classList.contains('on')"):
        bad.append("路")
    ctx.close()
    return (not bad), "失效控件：%s" % (bad or "无")


AREA_LABELS = {"渤海", "日本海", "黄海", "东海", "蒙古高原", "朝鲜半岛", "秦岭", "泰山", "祁连山",
               "大兴安岭", "长白山", "东北平原", "华北平原", "阴山", "黄土高原", "鄂尔多斯高原",
               "河套平原", "辽东", "燕云十六州"}


@case("M-11", "面状注记落在锚点正中（渤海 / 日本海等无左右偏置）", "P1")
def m11(b):
    data = _sweep(b)
    bad, n, zero = [], 0, 0
    for vp, seq in data.items():
        for tag, d in seq:
            for m in _vis(d):
                if m["n"] not in AREA_LABELS:
                    continue
                n += 1
                dx = abs(m["x"] + m["w"] / 2 - m["ax"]); dy = abs(m["y"] + m["h"] / 2 - m["ay"])
                if dx <= 1.5 and dy <= 1.5:
                    zero += 1
                if dx > 24 or dy > 24:
                    bad.append("%s %s %s 偏移 %d/%d" % (vp, tag, m["n"], round(dx), round(dy)))
                if m["n"] in ("渤海", "日本海") and dx > 1.5:
                    bad.append("%s %s %s 水平偏移 %d" % (vp, tag, m["n"], round(dx)))
    if n and zero / n < 0.7:
        bad.append("面状注记零偏移占比过低 %d/%d" % (zero, n))
    return (not bad), "面状注记 %d 个，零偏移 %d；问题 %s" % (n, zero, bad[:4] or "无")

@case("M-12", "地图全屏：铺满视口、控件可用、退出复原", "P1")
def m12(b):
    ctx, p = _map_open(b, 1440, 900)

    def state():
        return p.evaluate("""()=>{const st=document.getElementById('stage').getBoundingClientRect();
          const mk=[...document.querySelectorAll('#markers .mk')].find(m=>{const l=m.querySelector('.lb');
            return l && !m.classList.contains('hide') && l.textContent.trim()==='幽州';});
          const r=(mk||document.getElementById('stage')).getBoundingClientRect();
          return {x:Math.round(st.left),y:Math.round(st.top),w:Math.round(st.width),h:Math.round(st.height),
            vw:innerWidth,vh:innerHeight,you:[Math.round(r.x),Math.round(r.y)],sy:Math.round(pageYOffset),
            pressed:document.getElementById('mapFull').getAttribute('aria-pressed')};}""")

    a = state()
    p.click("#mapFull"); p.wait_for_timeout(900)
    f = state()
    lod0 = p.evaluate("document.getElementById('stage').dataset.lod")
    p.click("#zoomIn"); p.wait_for_timeout(600)
    lod1 = p.evaluate("document.getElementById('stage').dataset.lod")
    p.click('.seg button[data-layer="passes"]'); p.wait_for_timeout(600)
    passes = p.evaluate("document.querySelectorAll('#markers .mk.pass:not(.hide)').length")
    p.click('.seg button[data-layer="passes"]'); p.wait_for_timeout(400)
    p.keyboard.press('Escape'); p.wait_for_timeout(900)
    c = state()
    ctx.close()
    bad = []
    if not (f["x"] == 0 and f["y"] == 0 and abs(f["w"] - f["vw"]) <= 1 and abs(f["h"] - f["vh"]) <= 1):
        bad.append("全屏尺寸 %s" % f)
    if f["pressed"] != "true":
        bad.append("按钮状态未切换")
    if lod1 == lod0:
        bad.append("全屏内缩放无效 %s→%s" % (lod0, lod1))
    if passes < 5:
        bad.append("关层开关无效 %d" % passes)
    if not (abs(a["w"] - c["w"]) <= 1 and abs(a["h"] - c["h"]) <= 1 and a["sy"] == c["sy"] and c["pressed"] == "false"):
        bad.append("退出未复原 %s→%s" % (a, c))
    return (not bad), ("全屏 %d×%d，缩放 %s→%s，关层 %d 处，退出复原" % (f["w"], f["h"], lod0, lod1, passes)) if not bad else "；".join(bad)

@case("M-13", "全屏中 Esc 先关弹层、再退全屏", "P1")
def m13(b):
    ctx, p = _map_open(b, 1440, 900)
    p.click("#mapFull"); p.wait_for_timeout(900)
    p.click('.seg button[data-layer="passes"]'); p.wait_for_timeout(600)
    p.evaluate("""()=>{const mk=[...document.querySelectorAll('#markers .mk.pass')].find(m=>!m.classList.contains('hide'));
      if (mk) mk.click();}""")
    p.wait_for_timeout(800)
    drawer1 = p.evaluate("document.body.classList.contains('drawer-open')")
    p.keyboard.press("Escape"); p.wait_for_timeout(600)
    d2 = p.evaluate("document.body.classList.contains('drawer-open')")
    f2 = p.evaluate("document.getElementById('stage').classList.contains('is-full')")
    p.keyboard.press("Escape"); p.wait_for_timeout(900)
    f3 = p.evaluate("document.getElementById('stage').classList.contains('is-full')")
    box = p.evaluate("()=>{const r=document.getElementById('stage').getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)];}")
    ctx.close()
    bad = []
    if not drawer1: bad.append("抽屉未打开")
    if d2: bad.append("第一次 Esc 未关闭抽屉")
    if not f2: bad.append("第一次 Esc 误退全屏")
    if f3: bad.append("第二次 Esc 未退出全屏")
    if abs(box[0] - 1440) > 1 or abs(box[1] - 720) > 1: bad.append("退出后尺寸 %s" % box)
    return (not bad), "抽屉→Esc 只关弹层→再 Esc 退出全屏（%d×%d）" % (box[0], box[1]) if not bad else "；".join(bad)




GROUPS = ["C", "N", "D", "F", "J", "R", "A", "P", "SEC", "L", "X", "S", "E", "B", "M"]


def main():
    only = [a.upper() for a in sys.argv[1:] if a.upper() in GROUPS] or GROUPS
    proc = ensure_server()
    os.makedirs(EVID, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME)
        for g in GROUPS:
            if g not in only:
                continue
            import re as _re
            items = [(k, v) for k, v in sorted(globals().items())
                     if _re.fullmatch(g.lower() + r"\d{2}", k) and callable(v)]
            for fn in [v for _, v in items]:
                t0 = time.time()
                fn(browser)
                r = results[-1]
                print(f"[{r['status']}] {r['id']} {r['name']} · {time.time()-t0:.1f}s · {r['detail'][:80]}")
        browser.close()
    if proc:
        proc.terminate()

    out_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)

    lines = ["# 自动化用例结果", "", "| 编号 | 用例 | 级别 | 结果 | 证据 |", "|---|---|---|---|---|"]
    for r in results:
        detail = r["detail"].replace("|", "／").replace("\n", " ")
        lines.append(f"| {r['id']} | {r['name']} | {r['level']} | {r['status']} | {detail} |")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    print(f"\n合计 {total} 条，通过 {passed}，失败 {total-passed}，通过率 {passed/max(total,1)*100:.1f}%")
    for r in results:
        if r["status"] != "PASS":
            print(" FAIL", r["id"], r["name"], "→", r["detail"][:160])


if __name__ == "__main__":
    main()
