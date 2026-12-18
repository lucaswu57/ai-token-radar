import csv
import io
import json
import os
import re
import tempfile
import time
from urllib.parse import urljoin
from datetime import datetime, timezone, timedelta
from flask import Flask, jsonify, render_template, request
import google.auth
from google import genai
from google.genai import types
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)

SHEET_ID = os.environ.get("SHEET_ID", "1q-wmqatml6SuGOvxeb6uFxS5W43yRE6j38ufQsU2xvw")
CRON_SECRET = os.environ.get("CRON_SECRET", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GOOGLE_CLOUD_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
GOOGLE_CLOUD_LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
USE_VERTEX_AI = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE", "true").lower() not in ("0", "false", "no")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
_DETECTED_GCP_PROJECT = None
CACHE_PATH = os.path.join(tempfile.gettempdir(), "ai_token_events_v2_cache.json")
PAGE_TEXT_CACHE = {}  # url -> (timestamp, clean_text)
TZ_CN = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

SEED_EVENTS = [
    {
        "id": "next-router-boost",
        "title": "Next-Router Boost AI 创业活动",
        "organizer": "Next-Router / OpenDev Group",
        "category": "active",
        "barrier": "low",
        "status": "重点追踪",
        "tokenReward": "参与合作 AI 创业活动直接发放免费 API Token 额度",
        "prizePool": "按单场合作活动发放免费 API Credits / Token",
        "entryInfo": "个人或团队均可参与；四步上手：登录 → 加入活动 → 创建 API Key → 开始调用，无需企业认证。",
        "eligibility": "个人开发者 / 创业团队",
        "deadline": "持续更新（每日自动检查）",
        "url": "https://credits.next-router.org/boost#events",
        "imageUrl": "",
        "summary": "低门槛免费 API Token 核心入口，支持直接创建 Key 调用主流模型。",
        "tags": ["免费Token", "个人可参", "免企业认证"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "moonbit-hackathon-dec-2026",
        "title": "2026 MoonBit 黑客松（12月赛季）",
        "organizer": "MoonBit 开源社区 / MoonBit365",
        "category": "active",
        "barrier": "low",
        "status": "报名进行中",
        "tokenReward": "初审通过次日发 300 元 MoonBit365 Token",
        "prizePool": "单项目支持总价值 800 元（300 元 Token + 500 元验收现金），另可叠加季度/半年度/年度奖金",
        "entryInfo": "飞书提交公开仓库与项目说明 → 用同一 GitHub 账号登录 MoonBit365 → 加入赛事群改昵称为 GitHub ID → 以 MoonBit 为主语言持续提交并附 README 与测试。",
        "eligibility": "所有开发者（个人或组队）",
        "deadline": "2026年12月赛季（滚动审核）",
        "url": "https://moonbitlang.github.io/Hackathon2026/",
        "imageUrl": "https://moonbitlang.github.io/Hackathon2026/og-hackathon.jpg",
        "summary": "全线上开源黑客松，支持原创、生态库移植或已有项目实质新增，滚动初审。",
        "tags": ["300元Token", "500元现金", "滚动审核"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "qianwen-go-to-build-2026",
        "title": "Go to build 千问 AI 创造大赛（千问 Go! 小应用赛道）",
        "organizer": "通义千问",
        "category": "active",
        "barrier": "low",
        "status": "即将截止",
        "tokenReward": "参赛即赠免费 Token 用于应用创作",
        "prizePool": "含“Token 拉满奖”¥3,000、“Idea 开挂奖”¥3,000 等 20 个奖项",
        "entryInfo": "仅限高校学生参与；基于千问打造可交互的 H5 / HTML 小应用并在线提交作品。",
        "eligibility": "高校学生（个人或团队）",
        "deadline": "2026-12-15",
        "url": "https://b.qianwen.com/apps/KinRJzhzq/routes/contest?tab=coding",
        "imageUrl": "",
        "summary": "面向高校开发者的轻量化 AI 小应用创作赛，官方提供充足免费 Token。",
        "tags": ["免费Token", "高校学生", "H5应用"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "shanghai-opc-2026",
        "title": "上海“OPC 超级个体创新创业大赛”",
        "organizer": "上海市经信委 / 徐汇区政府 / 临港集团 / 上海国投",
        "category": "active",
        "barrier": "medium",
        "status": "报名进行中",
        "tokenReward": "提供 Token 普惠补贴与算力支持",
        "prizePool": "Token 普惠、OPC 社区免费工位、投融资对接及市场拓展等 8 项配套权益",
        "entryInfo": "面向全国 OPC 超级个体（一人公司及早期小团队）在线报名，提交 AI 创业项目方案。",
        "eligibility": "全国 OPC 超级个体 / 早期团队",
        "deadline": "2027-01-10",
        "url": "https://finance.ifeng.com/c/8yaKOoJghim",
        "imageUrl": "",
        "summary": "上海官方联合主办的超级个体创业赛，直击独立开发者的 Token 成本与办公落地痛点。",
        "tags": ["OPC一人公司", "Token普惠", "上海"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "yunheshugu-opc-2026",
        "title": "运河数谷·智创未来｜人工智能 OPC 创新创业大赛",
        "organizer": "高邮 OPC 社区 / 运河数谷",
        "category": "active",
        "barrier": "medium",
        "status": "持续招募中",
        "tokenReward": "三等奖 2,000 元 Token；新锐奖 1,000 元 Token（更高等级额度更高）",
        "prizePool": "三等奖 2,000 元现金 + 2,000 元 Token；新锐奖 1,000 元现金 + 1,000 元 Token + 12–24 个月免费独立工位",
        "entryInfo": "面向人工智能领域 OPC 个人与小团队持续招募，提交项目简介与落地方向参与评选。",
        "eligibility": "人工智能 OPC 个人与小团队",
        "deadline": "持续招募中",
        "url": "https://www.sohu.com/a/1107068492_121139971",
        "imageUrl": "",
        "summary": "现金 + 等额 Token 双重激励，叠加免费社区工位与产业资源对接。",
        "tags": ["OPC一人公司", "Token+现金", "免费工位"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "modelscope-ai-open-2027",
        "title": "魔搭 AI 公开赛 2027（ModelScope 专题黑客松）",
        "organizer": "魔搭社区 ModelScope × 一线开源实验室",
        "category": "active",
        "barrier": "low",
        "status": "报名进行中",
        "tokenReward": "魔搭社区创空间算力与一线开源生态资源支持",
        "prizePool": "核心 Maintainer 联合指导、真实负载开源贡献与社区生态激励",
        "entryInfo": "1–3 人自由组队，先在魔搭官网报名再组队；围绕 LlamaFactory、SGLang、vLLM、OpenBMB 等真实课题交付可复现开源作品。",
        "eligibility": "个人或 1–3 人自由组队",
        "deadline": "2027-01-10",
        "url": "https://modelscope.cn/events",
        "imageUrl": "",
        "summary": "3 个月深度实战专题黑客松，零企业门槛，适合技术型个人与小团队。",
        "tags": ["1-3人组队", "开源黑客松", "魔搭社区"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "aliyun-milan-ai-resources",
        "title": "2026 米兰设计周｜阿里云专属 AI 资源领取",
        "organizer": "阿里云云工开物",
        "category": "active",
        "barrier": "low",
        "status": "开放领取中",
        "tokenReward": "免费算力、AI 创作平台及 AIGC 工具资源包",
        "prizePool": "赛事专属免费算力与 AIGC 设计学习资源直领",
        "entryInfo": "在阿里云云工开物活动中心在线申请领取，无需复杂资质。",
        "eligibility": "参赛团队 / AI 创作者",
        "deadline": "2026-12-31",
        "url": "https://university.aliyun.com/action/",
        "imageUrl": "https://img.alicdn.com/imgextra/i4/O1CN011ApzPN1y2DUjWraLD_!!6000000006520-2-tps-2809-1755.png",
        "summary": "阿里云作为赛事 AI 技术首席合作伙伴提供的年底福利算力资源通道。",
        "tags": ["年底截止", "免费算力", "阿里云"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "makedot-ai-radar",
        "title": "AI 赛事雷达（AI创客家 MakeDot）",
        "organizer": "AI创客家 MakeDot",
        "category": "recurring",
        "barrier": "low",
        "status": "高频聚合雷达",
        "tokenReward": "收录多场赠送 500 美元以上 API 额度的全球线上黑客松",
        "prizePool": "聚合多场青年 AI 创业赛与 AIGC 奖金池（含 12 月 31 日截止新赛）",
        "entryInfo": "聚合站免登录直接浏览，按赛道筛选线上可报赛事直达官网。",
        "eligibility": "个人开发者与青年创业团队",
        "deadline": "持续高频更新",
        "url": "https://makedot.aicreatehome.com/aicompradar/",
        "imageUrl": "",
        "summary": "近期持续更新的 AI 黑客松雷达，覆盖国内与全球线上送 API 额度赛事。",
        "tags": ["聚合雷达", "API额度", "黑客松"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "csdn-competition-hub",
        "title": "CSDN 竞赛平台（AI 黑客松 & Token 礼包聚合）",
        "organizer": "CSDN 竞赛平台",
        "category": "recurring",
        "barrier": "low",
        "status": "高频上新平台",
        "tokenReward": "多场赛事附带 Token 礼包、6000 次/月免费调用邀请码及云资源",
        "prizePool": "历期汇聚百万级现金奖池（移动云大赛）、3.4 万元绿联 AI NAS 黑客松等",
        "entryInfo": "注册 CSDN 账号即可在线报名多数黑客松，部分硬件赛道（如绿联 AI NAS）无需自备设备。",
        "eligibility": "个人开发者、高校学生、初创团队",
        "deadline": "全年持续滚动",
        "url": "https://jingsai.csdn.net/",
        "imageUrl": "https://jingsai.csdn.net/images/home/banner_09.jpg",
        "summary": "国内低门槛企业黑客松与 Token 礼包赛事最密集的聚合平台之一。",
        "tags": ["高频平台", "Token礼包", "黑客松"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "iflytek-ai-developer-2026",
        "title": "2026 iFLYTEK AI 开发者大赛",
        "organizer": "科大讯飞开放平台",
        "category": "recurring",
        "barrier": "low",
        "status": "多赛题常驻",
        "tokenReward": "“Token+Agent”星火开发者生态支持与开放平台 API 额度",
        "prizePool": "582+ 赛题多赛道现金奖励、生态扶持与产业落地对接",
        "entryInfo": "讯飞开放平台在线注册即可选择算法赛、Skill 技能开发或智能体应用赛提交作品。",
        "eligibility": "个人开发者、高校及初创团队",
        "deadline": "全年多赛题滚动",
        "url": "https://challenge.xfyun.cn/",
        "imageUrl": "https://challenge.xfyun.cn/h5/_next/static/images/banner.d0eed9b.png",
        "summary": "覆盖办公、学习、生活、制造等 30+ 垂直场景，个人可直接线上参赛。",
        "tags": ["Agent应用赛", "Skill开发", "讯飞星火"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "aliyun-tianchi-llm",
        "title": "阿里云天池大赛（AI 大模型赛 & 百炼额度）",
        "organizer": "阿里云天池",
        "category": "recurring",
        "barrier": "low",
        "status": "持续开放",
        "tokenReward": "配合阿里云免费试用资源 + 百炼新开通模型各送 100 万 Token（90天有效）",
        "prizePool": "多场算法/大模型赛含数万至数十万元现金奖池",
        "entryInfo": "全球开发者免费注册报名，不限年龄专业；按赛题要求下载数据并在线提交预测或代码。",
        "eligibility": "全球个人或团队免费开放",
        "deadline": "长期滚动（部分至 2027-09-30）",
        "url": "https://tianchi.aliyun.com/competition/entrance/532512/information?lang=zh-cn",
        "imageUrl": "",
        "summary": "无报名费与企业资质限制，部分大模型评测赛持续开放至 2027 年 9 月。",
        "tags": ["100万Token", "阿里云天池", "长期有效"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "baidu-aistudio-competitions",
        "title": "百度飞桨 AI Studio 星河社区竞赛",
        "organizer": "百度飞桨星河社区",
        "category": "recurring",
        "barrier": "low",
        "status": "常驻免费算力",
        "tokenReward": "注册即享云端免费 GPU 算力与大模型社区应用资源",
        "prizePool": "涵盖新手练习赛、大模型应用赛与高奖金精英算法大赛",
        "entryInfo": "个人百度账号登录星河社区即可在云端 Notebook 免费调算力参赛。",
        "eligibility": "个人学习者与开发者团队",
        "deadline": "全年常驻滚动",
        "url": "https://aistudio.baidu.com/cooperate/yuanqu",
        "imageUrl": "https://ai-studio-static-online.cdn.bcebos.com/subjects/a94263e3-465f-40a2-9209-cba963edbc71.jpg",
        "summary": "低门槛拿云端免费 GPU 算力的常驻社区，适合个人快速出 Demo。",
        "tags": ["免费GPU算力", "个人直报", "飞桨星河"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "tencent-smakers-hackathon",
        "title": "腾讯 S-Makers 创客计划 & 腾讯云黑客松",
        "organizer": "腾讯 SSV × 清华 X-lab × 腾讯云",
        "category": "recurring",
        "barrier": "low",
        "status": "周期性赛季",
        "tokenReward": "参赛即得 Credits，项目累计提供万亿免费 Token 资源池",
        "prizePool": "累计百万级现金奖金池 + 顶级孵化通道",
        "entryInfo": "主打 AI 游戏、智能体、AI 动画方向，无需注册公司，关注新赛季开放报名。",
        "eligibility": "创客个人、高校及早期团队",
        "deadline": "周期性开放（关注下季）",
        "url": "https://ssv.tencent.com/case/activity/s-makers/fellow",
        "imageUrl": "",
        "summary": "腾讯系高性价比创客黑客松生态，参赛即有 Credits 补贴。",
        "tags": ["Credits", "万亿Token池", "腾讯SSV"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "haizhu-ai-factory-opc",
        "title": "广州海珠区 AI 工厂（火山引擎“Token 创业礼包”）",
        "organizer": "广州海珠区人工智能发展局 × 火山引擎",
        "category": "opc_quota",
        "barrier": "medium",
        "status": "新上线可申请",
        "tokenReward": "入驻即领“Token 创业礼包” + 首期 1–3 个月免费培育",
        "prizePool": "提供豆包、Trae Code、视觉大模型等 AI 工具全家桶与算力孵化",
        "entryInfo": "面向 OPC 创作者与初创团队，通过“琶洲模方”微信公众号在线提交入驻申请。",
        "eligibility": "OPC 创作者、初创团队、泛 AI 企业",
        "deadline": "2026-11-30 上线持续申请",
        "url": "https://www.haizhu.gov.cn/hzdt/ztlm/zzyyzq/bm/content/post_11066789.html",
        "imageUrl": "",
        "summary": "政府与火山引擎共建的一站式 AI 工厂，主打 Agent 赋能 + Token 孵化。",
        "tags": ["OPC一人公司", "Token礼包", "火山引擎"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "china-llm-free-api-channels",
        "title": "国内主流大模型平台常驻免费 Token 通道",
        "organizer": "智谱 / 阿里云百炼 / 火山方舟 / 硅基流动",
        "category": "opc_quota",
        "barrier": "low",
        "status": "长期有效",
        "tokenReward": "智谱 GLM-4.7-Flash 长期免费；百炼每新模型 100 万 Token；火山方舟新用户免费推理额度",
        "prizePool": "免比赛直接领取多平台个人免费 API 调用额度",
        "entryInfo": "个人手机号注册对应大模型开放平台即可创建 API Key 直接调用（火山方舟可开启安心体验模式防扣费）。",
        "eligibility": "个人开发者（注册即领）",
        "deadline": "长期开放",
        "url": "https://my.oschina.net/u/9487999/blog/19790991",
        "imageUrl": "",
        "summary": "无需参赛、无需企业认证的常驻免费额度组合清单。",
        "tags": ["免赛直领", "100万Token", "极低门槛"],
        "updatedAt": "2026-12-14",
    },
    {
        "id": "caai-global-ai-startup",
        "title": "2026 全球/中国“人工智能+”创新创业大赛",
        "organizer": "中国人工智能学会（CAAI）",
        "category": "opc_quota",
        "barrier": "medium",
        "status": "年度标杆参考",
        "tokenReward": "最高 5 万元 1 年算力服务包（含 Token、智能体平台）+ OPC 词元券",
        "prizePool": "千万级产业基金对接、最高 200 万元算力研发补贴与 3 年免租办公空间",
        "entryInfo": "天使组支持尚未注册公司的初创团队，需提交项目计划书参加初赛/复赛评审。",
        "eligibility": "天使组支持未成立公司的初创团队",
        "deadline": "关注 2027 春季新一轮",
        "url": "https://www.caai.cn/site/content/8473.html",
        "imageUrl": "https://mmbiz.qpic.cn/mmbiz_jpg/GshX88czoMBELkicYruKJjfeEOHGUGDVeZgvAicofUIibd6usQuAd1mhkaXicvSchTSWlwH62wrANdfJX7noyCQv65ibuRuhvDuJPBJD8jvXwbLE/640?wx_fmt=jpeg&from=appmsg",
        "summary": "国家级学会标杆创业赛，适合已有成型 Demo 的团队冲击大额算力券。",
        "tags": ["OPC词元券", "5万元算力包", "CAAI"],
        "updatedAt": "2026-12-14",
    },
]

SEED_BY_ID = {e["id"]: e for e in SEED_EVENTS}


def now_str():
    return datetime.now(TZ_CN).strftime("%Y-%m-%d %H:%M")


def load_state():
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"events": SEED_EVENTS, "updatedAt": now_str()}


def save_state(data):
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def extract_og_image(url, timeout=6):
    """无头抓取目标页面 og:image / twitter:image 封面图，失败时返回空字符串。"""
    if not url or not url.startswith("http"):
        return ""
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code != 200:
            return ""
        soup = BeautifulSoup(r.text[:60000], "html.parser")
        for attr, val in [("property", "og:image"), ("name", "twitter:image"), ("property", "twitter:image")]:
            tag = soup.find("meta", attrs={attr: val})
            if tag and tag.get("content"):
                img = urljoin(r.url, tag["content"].strip())
                if img.startswith("http"):
                    return img
    except Exception:
        pass
    return ""


def fetch_page_text(url, max_chars=4500):
    """无头抓取活动页面正文文本并做 30 分钟内存缓存，供 AI 对话问答使用。"""
    now = time.time()
    cached = PAGE_TEXT_CACHE.get(url)
    if cached and now - cached[0] < 1800:
        return cached[1]
    if not url or not url.startswith("http"):
        return ""
    try:
        r = requests.get(url, headers=HEADERS, timeout=10, allow_redirects=True)
        r.encoding = r.apparent_encoding or "utf-8"
        if r.status_code != 200:
            return ""
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "footer", "nav"]):
            tag.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
        text = text[:max_chars]
        PAGE_TEXT_CACHE[url] = (now, text)
        return text
    except Exception:
        return ""


def sync_from_google_sheet():
    if not SHEET_ID:
        return None
    csv_url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet=Events"
    try:
        resp = requests.get(csv_url, headers=HEADERS, timeout=10)
        if resp.status_code != 200 or "<html" in resp.text[:200].lower():
            return None
        reader = csv.DictReader(io.StringIO(resp.text))
        rows = []
        for r in reader:
            title = (r.get("title") or "").strip()
            if not title:
                continue
            eid = (r.get("id") or f"row-{len(rows)}").strip()
            seed = SEED_BY_ID.get(eid, {})
            tags_raw = (r.get("tags") or "").strip()
            rows.append({
                "id": eid,
                "title": title,
                "organizer": (r.get("organizer") or seed.get("organizer", "")).strip(),
                "category": (r.get("category") or seed.get("category", "active")).strip(),
                "barrier": (r.get("barrier") or seed.get("barrier", "low")).strip(),
                "status": (r.get("status") or seed.get("status", "进行中")).strip(),
                "tokenReward": (r.get("tokenReward") or seed.get("tokenReward", "")).strip(),
                "prizePool": (r.get("prizePool") or seed.get("prizePool") or r.get("tokenReward") or "").strip(),
                "entryInfo": (r.get("entryInfo") or seed.get("entryInfo") or r.get("summary") or "").strip(),
                "eligibility": (r.get("eligibility") or seed.get("eligibility", "个人 / 团队")).strip(),
                "deadline": (r.get("deadline") or seed.get("deadline", "")).strip(),
                "url": (r.get("url") or seed.get("url", "")).strip(),
                "imageUrl": (r.get("imageUrl") or seed.get("imageUrl", "")).strip(),
                "summary": (r.get("summary") or seed.get("summary", "")).strip(),
                "tags": [t.strip() for t in re.split(r"[,，]", tags_raw) if t.strip()] or seed.get("tags", []),
                "updatedAt": (r.get("updatedAt") or now_str()[:10]).strip(),
            })
        return rows if rows else None
    except Exception:
        return None


def perform_refresh():
    prev = load_state()
    prev_ids = {e["id"] for e in prev.get("events", [])}
    prev_images = {e["id"]: e.get("imageUrl", "") for e in prev.get("events", [])}

    sheet_rows = sync_from_google_sheet()
    events = sheet_rows if sheet_rows else prev.get("events", SEED_EVENTS)

    # 限时为缺少封面的前 6 条活动补充抓取官网封面图（避免刷新耗时过长）
    fetched_imgs = 0
    for ev in events:
        if not ev.get("imageUrl") and prev_images.get(ev["id"]):
            ev["imageUrl"] = prev_images[ev["id"]]
        if not ev.get("imageUrl") and fetched_imgs < 6:
            img = extract_og_image(ev.get("url", ""), timeout=4)
            if img:
                ev["imageUrl"] = img
            fetched_imgs += 1

    new_ids = {e["id"] for e in events}
    added_count = len(new_ids - prev_ids)

    state = {
        "events": events,
        "updatedAt": now_str(),
        "totalCount": len(events),
        "addedCount": added_count,
    }
    save_state(state)
    return state


def resolve_gcp_project():
    """自动识别当前运行环境的 GCP Project ID（支持环境变量与 Cloud Run 元数据服务 / ADC）。"""
    global _DETECTED_GCP_PROJECT
    if GOOGLE_CLOUD_PROJECT:
        return GOOGLE_CLOUD_PROJECT
    if _DETECTED_GCP_PROJECT is not None:
        return _DETECTED_GCP_PROJECT
    try:
        _, project_id = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        _DETECTED_GCP_PROJECT = project_id or ""
    except Exception:
        _DETECTED_GCP_PROJECT = ""
    return _DETECTED_GCP_PROJECT


def build_genai_client():
    """优先使用 Google Cloud 原生 ADC（Vertex AI / Gemini platform，直接抵扣 GCP 赠金且免 API Key），其次回退至 GEMINI_API_KEY。"""
    project_id = resolve_gcp_project()
    if USE_VERTEX_AI and project_id:
        os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
        os.environ["GOOGLE_CLOUD_LOCATION"] = GOOGLE_CLOUD_LOCATION
        os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "true"
        # google-genai SDK 要求 enterprise ADC 模式与 API Key 互斥
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GOOGLE_API_KEY", None)
        return genai.Client()
    if GEMINI_API_KEY:
        return genai.Client(api_key=GEMINI_API_KEY)
    return None


def call_gemini_answer(ev, page_text, question, history):
    """使用 Google Gen AI SDK（Vertex AI / Gemini platform 原生 ADC）基于抓取的活动页面正文作答。"""
    client = build_genai_client()
    if client is None:
        return None, False

    system_prompt = (
        "你是专业的中国 AI 创业大赛与黑客松顾问。请严格基于下方提供的活动结构化信息与实时抓取的官网正文，"
        "用简洁、清晰、实用的中文回答用户关于该活动的提问（重点关注免费 Token 领取方式、奖金池激励、参赛门槛、提交物要求和截止时间）。"
        "如果官网原文未提及某项细节，请明确说明“官网当前页面未写明该细节，建议点击直达官网核对”，不要编造数字或日期。"
    )
    context_block = (
        f"【活动名称】{ev.get('title')}\n"
        f"【主办方】{ev.get('organizer')}\n"
        f"【当前状态】{ev.get('status')}｜截止时间：{ev.get('deadline')}\n"
        f"【参与对象】{ev.get('eligibility')}\n"
        f"【免费 Token 福利】{ev.get('tokenReward')}\n"
        f"【奖金池与激励】{ev.get('prizePool')}\n"
        f"【参赛方式与要求】{ev.get('entryInfo')}\n"
        f"【活动简介】{ev.get('summary')}\n"
        f"【官方链接】{ev.get('url')}\n\n"
        f"【实时无头抓取的官网正文摘录】\n{page_text or '（官网为动态页面或暂不可直接抓取，请结合上方已核验结构化信息回答）'}"
    )

    contents = [
        types.UserContent(parts=[types.Part.from_text(text=context_block)]),
        types.ModelContent(parts=[types.Part.from_text(text="好的，我已阅读该活动的完整资料和官网正文，请提问。")]),
    ]
    for turn in (history or [])[-6:]:
        txt = (turn.get("content") or "").strip()
        if not txt:
            continue
        if turn.get("role") == "assistant":
            contents.append(types.ModelContent(parts=[types.Part.from_text(text=txt)]))
        else:
            contents.append(types.UserContent(parts=[types.Part.from_text(text=txt)]))
    contents.append(types.UserContent(parts=[types.Part.from_text(text=question)]))

    candidate_models = [GEMINI_MODEL]
    if "gemini-3.5-flash-lite" not in candidate_models:
        candidate_models.append("gemini-3.5-flash-lite")

    for model_name in candidate_models:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.3,
                    max_output_tokens=700,
                ),
            )
            if resp and resp.text:
                return resp.text.strip(), True
        except Exception as exc:
            app.logger.warning("Gemini model %s call failed: %s", model_name, exc)
    return None, False


def fallback_local_answer(ev, page_text, question):
    """未配置 GEMINI_API_KEY 时的免密钥智能回答：结合结构化字段与无头抓取正文片段。"""
    q = question.lower()
    lines = []
    if any(k in q for k in ["token", "额度", "免费", "怎么领", "算力", "credits"]):
        lines.append(f"**免费 Token / 算力福利**：{ev.get('tokenReward')}")
    if any(k in q for k in ["奖", "钱", "现金", "激励", "工位", "补贴"]):
        lines.append(f"**奖金池与激励**：{ev.get('prizePool')}")
    if any(k in q for k in ["门槛", "条件", "个人", "公司", "认证", "步骤", "材料", "提交", "怎么参", "要求"]):
        lines.append(f"**参赛信息与要求**：{ev.get('entryInfo')}（参与对象：{ev.get('eligibility')}）")
    if any(k in q for k in ["时间", "截止", "什么时候", "日程"]):
        lines.append(f"**时间节点**：{ev.get('deadline')}（当前状态：{ev.get('status')}）")

    if not lines:
        lines = [
            f"**核心福利**：{ev.get('tokenReward')}",
            f"**奖金激励**：{ev.get('prizePool')}",
            f"**参赛说明**：{ev.get('entryInfo')}",
            f"**截止时间**：{ev.get('deadline')}",
        ]

    if page_text:
        # 从无头抓取的官网正文中提取最相关的片段
        keywords = [w for w in re.split(r"[\s，。？！,?!]+", question) if len(w) >= 2]
        matched_snippet = ""
        for kw in keywords:
            idx = page_text.lower().find(kw.lower())
            if idx != -1:
                start = max(0, idx - 60)
                end = min(len(page_text), idx + 220)
                matched_snippet = page_text[start:end].strip()
                break
        if matched_snippet:
            lines.append(f"\n**官网实时原文参考**：……{matched_snippet}……")

    lines.append("\n（提示：当前为内置快速解析模式；启用项目 `aiplatform.googleapis.com` 服务并授予运行服务账号 `roles/aiplatform.user` 即可启用完整 Gemini 深度对话。）")
    return "\n".join(lines)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/events", methods=["GET"])
def api_events():
    return jsonify(load_state())


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    state = perform_refresh()
    return jsonify(state)


@app.route("/api/cron-refresh", methods=["POST", "GET"])
def api_cron_refresh():
    if CRON_SECRET and request.headers.get("X-Cron-Secret") != CRON_SECRET:
        return jsonify({"error": "Unauthorized"}), 401
    state = perform_refresh()
    return jsonify({"status": "ok", "updatedAt": state["updatedAt"], "totalCount": state["totalCount"], "addedCount": state["addedCount"]})


@app.route("/api/chat", methods=["POST"])
def api_chat():
    body = request.get_json(silent=True) or {}
    event_id = (body.get("eventId") or "").strip()
    question = (body.get("question") or "").strip()
    history = body.get("history") or []
    if not question:
        return jsonify({"error": "请输入问题"}), 400

    state = load_state()
    ev = next((e for e in state.get("events", []) if e.get("id") == event_id), None)
    if not ev:
        return jsonify({"error": "未找到对应活动"}), 404

    page_text = fetch_page_text(ev.get("url", ""))
    answer = None
    used_gemini = False
    try:
        answer, used_gemini = call_gemini_answer(ev, page_text, question, history)
    except Exception as exc:
        app.logger.warning("api_chat Gemini invocation failed: %s", exc)
        answer = None

    if not answer:
        answer = fallback_local_answer(ev, page_text, question)

    return jsonify({
        "answer": answer,
        "fetchedLive": bool(page_text),
        "usedGemini": used_gemini,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
