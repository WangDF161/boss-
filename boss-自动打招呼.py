# -*- coding: utf-8 -*-
"""
BOSS 直聘自动打招呼（线性流程版）

改动说明：
    1. 已移除 AI 自动生成招呼语（不再依赖 openai / DeepSeek 接口），
       所有职位统一发送固定招呼语 GREETING；
    2. 已移除本地「已打招呼」记录文件（greeted_jobs.json），
       BOSS 站点本身会记录已投递/已沟通的职位，
       因此无需本地再去重、落盘；
    3. 已移除本地断点进度文件（run_progress.json），
       每次运行都由 START_PAGE 起始页直接决定抓取范围；
    4. 全脚本按「配置 → 启动浏览器 → 抓职位 → 发招呼」线性顺序执行，
       非必要不使用 def / class，从上往下读即可。

执行顺序：
    启动浏览器 → 手动登录
    → Phase 1：分页抓取职位（不再本地去重）
    → Phase 2：逐个建立沟通 → 打开聊天页 → 发送固定招呼语
"""

import os
import time
import random
from urllib.parse import urlencode
import json

from DrissionPage import Chromium, ChromiumOptions

# ============================================================
# 一、配置区
# ============================================================
# 固定招呼语：已取消 AI 生成，所有职位统一发送以下内容
# 注意：请改成你自己的自我介绍，这里仅为示例文本
GREETING = """您好，我对贵司的岗位很感兴趣：

1. 后端开发：熟悉 Java / Python 及其常用开发框架。
2. 前端开发：熟悉 HTML、CSS、JavaScript 与 Vue.js。
3. 数据库：熟悉 MySQL、Redis 等常用数据库。

期望获得贵司岗位面试的机会，谢谢！"""

# ---- 搜索条件 ----
# city: BOSS 城市编码，101020100 = 上海，101280600 = 深圳 100010000全国
# query: 搜索关键词
# salary: 薪资段编码，404=5-10K / 405=10-20K / 406=20-30K / 407=30-50K
SEARCH_PARAMS = {
    "city": "101020100",
    "query": "java",
    "salary": "404",  # 5-10K
}

API_PAGES = 3   # 抓取页数
START_PAGE = 1  # 起始页



# ============================================================
# 二、启动浏览器并等待手动登录
# ============================================================
co = ChromiumOptions()
co.headless(False)


try:
    browser = Chromium(co)
except Exception as e:
    print(f"\n❌ 浏览器启动失败: {e}")
    print("   排查方向：")
    print("   1) 端口 9333 是否被其它程序占用（netstat -ano | findstr 9333）")
    print("   2) 是否残留了上次运行未关闭的 Chrome（任务管理器结束掉再试）")
    print("   3) 是否安装了 Chrome / Edge（DrissionPage 会自动寻找）")
    raise SystemExit(1)

page = browser.latest_tab

print(f"\n{'=' * 60}\n📡 Phase 1: API 获取（第 {START_PAGE} ~ {START_PAGE + API_PAGES - 1} 页）\n{'=' * 60}")

# 先访问搜索页，拿到 cookie / securityId 上下文
page.get("https://www.zhipin.com/web/geek/jobs?" + urlencode(SEARCH_PARAMS))
page.wait.load_start()

# 阻塞等待用户手动登录
print("\n" + "=" * 50)
print("⚠️  请在浏览器中手动登录 BOSS 直聘")
print("   登录完成后按回车继续...")
print("=" * 50 + "\n")
input()

# ============================================================
# 三、Phase 1：分页抓取职位 → 字段校验
#
#   注意：已移除本地去重，BOSS 站点自身会记录
#   「已投递 / 已沟通」的职位，重复的会被站点侧拦住。
# ============================================================
target_jobs = []

for page_num in range(START_PAGE, START_PAGE + API_PAGES):
    # 构造请求参数：experience/degree/jobType 非空才加入，避免空串被风控判定
    api_params = {
        "page": str(page_num),
        "pageSize": "15",
        "city": SEARCH_PARAMS["city"],
        "query": SEARCH_PARAMS["query"],
        "salary": SEARCH_PARAMS["salary"],
        "scene": "1",
    }
    for key in ("experience", "degree", "jobType"):
        value = SEARCH_PARAMS.get(key, "")
        if value:
            api_params[key] = value

    print(f"\n📡 获取第 {page_num} 页 API 数据...  params={api_params}")

    # 浏览器内 fetch：直接复用当前页的 cookie 与 securityId 上下文
    js_fetch = f"""
    return fetch('/wapi/zpgeek/search/joblist.json', {{
        method: 'POST',
        headers: {{
            'Content-Type': 'application/x-www-form-urlencoded',
            'x-requested-with': 'XMLHttpRequest',
        }},
        body: new URLSearchParams({json.dumps(api_params)}).toString(),
    }}).then(function(resp) {{ return resp.text(); }})
      .then(function(text) {{ return JSON.parse(text); }})
      .catch(function(err) {{ return {{code: -1, message: err.message}}; }});
    """

    api_result = page.run_js(js_fetch)
    if not api_result or api_result.get("code") != 0:
        print(f"   ⚠️ 请求失败: {(api_result or {}).get('message', '空响应')}")
        continue

    zp_data = api_result.get("zpData") or {}
    job_list = zp_data.get("jobList", []) or []
    if not job_list:
        print("   📭 没有更多职位")
        break

    print(f"   ✅ 本页 {len(job_list)} 条，总计 {zp_data.get('totalCount', '?')} 条")

    for job in job_list:
        security_id = job.get("securityId", "")
        encrypt_job_id = job.get("encryptJobId", "")
        encrypt_boss_id = job.get("encryptBossId", "")

        # 三个 id 缺一不可，否则无法直达聊天页
        if not (security_id and encrypt_job_id and encrypt_boss_id):
            continue

        target_jobs.append({
            "securityId": security_id,
            "encryptJobId": encrypt_job_id,
            "encryptBossId": encrypt_boss_id,
            "jobName": job.get("jobName", ""),
            "salaryDesc": job.get("salaryDesc", ""),  # 明文薪资，如 "8-13K"
            "brandName": job.get("brandName", ""),
            "bossName": job.get("bossName", ""),
            "bossTitle": job.get("bossTitle", ""),
            "skills": job.get("skills", []) or [],
        })

print(f"\n📊 API 共获取 {len(target_jobs)} 个目标职位")

# 卫语句：没有目标职位就直接结束，避免后续整段流程多缩进一层
if not target_jobs:
    print("❌ 没有可打招呼的职位")
    raise SystemExit(0)

# ============================================================
# 四、打印本轮目标职位清单
# ============================================================
print(f"\n🎯 本轮目标: {len(target_jobs)} 个 (全量打印)")
print("-" * 60)
for idx, item in enumerate(target_jobs, 1):
    skills_text = ", ".join(item["skills"]) if item["skills"] else "无"
    print(f"  [{idx}] 职位: {item['jobName']}")
    print(f"      公司: {item['brandName']}")
    print(f"      薪资: {item['salaryDesc']}")
    print(f"      BOSS: {item['bossName']} ({item['bossTitle']})")
    print(f"      技能: {skills_text}")
print("-" * 60)

# ============================================================
# 五、Phase 2：逐个「建立沟通 → 直达聊天 → 发送固定招呼语」
# ============================================================
total_sent = 0

print(f"\n{'=' * 60}\n📨 Phase 2: 直达聊天 → 发送 (共 {len(target_jobs)} 个)\n{'=' * 60}")

for idx, job in enumerate(target_jobs):
    job_name = job["jobName"]
    company = job["brandName"]
    skills_list = job["skills"]
    boss_name = job["bossName"]
    security_id = job["securityId"]
    encrypt_job_id = job["encryptJobId"]
    encrypt_boss_id = job["encryptBossId"]

    print(f"\n{'─' * 40}")
    print(f"[{idx + 1}/{len(target_jobs)}] {job_name} | {company}")
    print(f"   BOSS : {boss_name} ({job['bossTitle']})")
    print(f"   技能 : {', '.join(skills_list) if skills_list else '无'}")
    print(f"   薪资 : {job['salaryDesc']}")
    print(f"   招呼 : {GREETING}")

    try:
        # ---------- Step 1：建立沟通关系 ----------
        # securityId 有效期较短（约 2 分钟），必须在抓取后尽快调用
        js_add_friend = f'''
        return (async function() {{
            try {{
                const url = '/wapi/zpgeek/friend/add.json?securityId={security_id}&jobId={encrypt_job_id}';
                const resp = await fetch(url, {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/x-www-form-urlencoded',
                        'x-requested-with': 'XMLHttpRequest'
                    }}
                }});
                const data = await resp.json();
                if (data.code !== 0) {{
                    return {{ok: false, message: data.message}};
                }}
                return {{ok: true}};
            }} catch(err) {{
                return {{ok: false, message: err.message}};
            }}
        }})();
        '''
        add_result = page.run_js(js_add_friend)
        if not add_result or not add_result.get("ok"):
            print(f"   ⚠️ friend/add 失败: {(add_result or {}).get('message', '空响应')}")
            print("   ❌ 发送失败")
            continue

        # ---------- Step 2：直达聊天页 ----------
        chat_url = (
            f"https://www.zhipin.com/web/geek/chat"
            f"?id={encrypt_boss_id}&jobId={encrypt_job_id}&securityId={security_id}"
        )
        page.get(chat_url)
        page.wait.load_start()

        # 校验对话区是否加载成功
        if not page.ele("css:.chat-conversation", timeout=5):
            print("   ⚠️ 聊天页未加载出对话区")
            print("   ❌ 发送失败")
            continue

        # ---------- Step 3：向输入框注入固定招呼语 ----------
        chat_input = page.ele("css:.chat-input", timeout=5)
        if not chat_input:
            print("   ⚠️ 找不到输入框")
            print("   ❌ 发送失败")
            continue

        chat_input.click()
        time.sleep(0.3)

        # contenteditable 用 textContent / innerText 注入，
        # 并依次触发 focus/input/change/keyup 四事件，
        # BOSS 前端依赖这四个事件监听来切换发送按钮的可用态。
        page.run_js(f'''
            const el = document.querySelector('.chat-input');
            if (!el) return;
            el.focus();
            el.textContent = {repr(GREETING)};
            el.innerText   = {repr(GREETING)};
            el.dispatchEvent(new Event('focus',  {{bubbles: true}}));
            el.dispatchEvent(new InputEvent('input',  {{bubbles: true, inputType: 'insertText'}}));
            el.dispatchEvent(new Event('change',      {{bubbles: true}}));
            el.dispatchEvent(new KeyboardEvent('keyup', {{bubbles: true, key: 'a'}}));
        ''')

        # ---------- Step 4：点击发送 ----------
        time.sleep(0.5)
        send_ok = page.run_js('''
            const btn = document.querySelector('.btn-send');
            if (btn && !btn.classList.contains('disabled')) {
                btn.click();
                return true;
            }
            return false;
        ''')
        if not send_ok:
            print("   ⚠️ 发送按钮不可用")
            print("   ❌ 发送失败")
            continue

        total_sent += 1
        print("   ✅ 发送成功!")
    except Exception as e:
        print(f"   ❌ 异常: {e}")
    finally:
        # 无论成功失败都随机停顿，降低请求频率
        time.sleep(random.uniform(1, 2))

# ============================================================
# 六、打印统计
# ============================================================
print(f"\n{'=' * 60}")
print(f"🎉 完成! 本次共发送 {total_sent} 个")
print(f"{'=' * 60}")
