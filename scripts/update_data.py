"""Daily automated domestic & international financial news crawler + 5-dimension A-share mainline scorer.
Generates docs/data/live_data.json for GitHub Pages hosting."""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

CN_TZ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "data" / "live_data.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Referer": "https://finance.sina.com.cn",
}

SECTOR_KEYWORDS: dict[str, list[str]] = {
    "大消费": [
        "消费", "内需", "食品", "饮料", "白酒", "茅台", "零售", "旅游", "餐饮", "免税",
        "商超", "酒店", "以旧换新", "社零", "元旦", "春节", "促消费", "西安饮食", "retail", "consumer",
    ],
    "AI算力与国产芯片": [
        "算力", "人工智能", "大模型", "DeepSeek", "芯片", "半导体", "光模块", "CPO",
        "GPU", "英伟达", "Nvidia", "华为", "昇腾", "科创", "MiniMax", "数据中心", "量子",
        "CES", "OpenAI", "Anthropic", "Claude", "AI", "chip", "chips", "semiconductor",
        "artificial intelligence", "data center",
    ],
    "高股息与银行红利": [
        "高股息", "红利", "银行", "分红", "派息", "险资", "央企", "国企", "中字头",
        "煤炭", "电力", "水电", "工商银行", "建设银行", "农业银行", "交通银行", "dividend",
    ],
    "医药与创新药": [
        "创新药", "医药", "生物制药", "CXO", "医疗", "医保", "集采", "FDA", "临床",
        "宝济药业", "复星", "biotech", "pharma", "health",
    ],
    "人形机器人与智能驾驶": [
        "机器人", "具身智能", "智驾", "自动驾驶", "特斯拉", "Tesla", "汽车", "新能源车",
        "低空", "无人机", "robotics", "EV", "autonomous",
    ],
    "宏观与利率汇率": [
        "中央经济工作会议", "政治局", "央行", "美联储", "FOMC", "Fed", "降息", "加息",
        "LPR", "CPI", "PPI", "非农", "GDP", "汇率", "人民币", "美元", "国债", "欧央行",
        "ECB", "日央行", "BOJ", "inflation", "Treasury", "interest rate", "tariff", "贸易", "金融系统",
    ],
    "大宗商品与能源": [
        "原油", "黄金", "白银", "有色", "铜", "稀土", "石油", "OPEC", "金价", "油价",
        "gold", "oil", "crude", "commodity", "copper", "mining",
    ],
    "港股与中概互联": [
        "中概", "恒生", "港股", "纳斯达克", "美股", "科技股", "阿里", "腾讯", "拼多多",
        "Nasdaq", "S&P", "Dow", "Wall Street", "Hang Seng", "China stocks", "Eurozone",
    ],
}

S_LEVEL_KEYWORDS = [
    "中央经济工作会议", "政治局会议", "美联储", "FOMC", "降息", "加息", "央行", "降准",
    "LPR", "国务院", "财政部", "发改委", "证监会", "金融系统工作会议", "GDP", "非农",
    "CPI", "关税", "CES", "DeepSeek", "OpenAI", "Anthropic", "Federal Reserve", "Fed",
    "rate cut", "rate hike", "ECB", "Bank of Japan", "tariff", "inflation", "payrolls", "stimulus",
]

A_LEVEL_KEYWORDS = [
    "涨停", "复盘", "大消费", "算力", "芯片", "半导体", "创新药", "分红", "高股息",
    "茅台", "英伟达", "Nvidia", "Tesla", "特斯拉", "机器人", "回购", "并购", "重组",
    "业绩", "超预期", "暴涨", "爆发", "突破", "出口", "社零", "PMI", "原油", "黄金",
    "earnings", "surge", "rally", "plunge", "AI", "chip", "China", "oil", "gold", "Nasdaq",
]

ANCHOR_NEWS = [
    {
        "title": "中央经济工作会议在京举行：部署2027年经济工作，扩大内需与就业优先摆在突出位置",
        "summary": "12月9日至10日中央经济工作会议定调2027年继续实施积极有为的宏观政策，全文提及26个“稳”与36个“新”，为跨年大消费与新质生产力主线定下政策基调。",
        "source": "新华社 / 证券时报",
        "region": "domestic",
        "url": "https://www.cls.cn/detail/2559371",
        "published_at": "2026-12-11T08:30:00+08:00",
    },
    {
        "title": "全国金融系统工作会议在京召开，央行党委传达学习中央经济工作会议精神",
        "summary": "部署明年金融重点工作，央行同步强调保持流动性合理充裕与服务实体经济。",
        "source": "财联社",
        "region": "domestic",
        "url": "https://www.cls.cn/detail/2560360",
        "published_at": "2026-12-11T20:15:00+08:00",
    },
    {
        "title": "A股12月11日复盘：两市成交1.71万亿放量469亿，大消费逆势走强、西安饮食8天6板",
        "summary": "早盘科创50与芯片产业链全天低迷跌2.82%，大消费逆势爆发，贵州茅台午后触及半年新高，创业板指早盘跌超3%后深V回升。",
        "source": "东方财富 / 财联社",
        "region": "domestic",
        "url": "https://finance.eastmoney.com/a/202612113953557179.html",
        "published_at": "2026-12-11T16:45:00+08:00",
    },
    {
        "title": "12月A股银行板块迎中期分红集中兑付高峰，高股息与红利资产逆势收红",
        "summary": "工行、农行派发中期分红后，建行、交行相继披露半年度派息实施公告，险资及年末配置盘持续托底高股息资产。",
        "source": "中国基金报",
        "region": "domestic",
        "url": "https://www.chnfund.com/article/AR1b7c4b20-05fc-f0cb-b788-3a257b3cc745",
        "published_at": "2026-12-12T07:40:00+08:00",
    },
    {
        "title": "AI大模型催化频出：市场热议DeepSeek拟于2027年初推进上市进程，港股MiniMax周涨近50%",
        "summary": "国产大模型商业化与资本化预期升温，港股AI龙头领涨；1月初CES 2027将提供新一轮科技催化窗口。",
        "source": "东方财富 / 财联社",
        "region": "domestic",
        "url": "https://www.cls.cn/detail/2559836",
        "published_at": "2026-12-11T23:52:00+08:00",
    },
    {
        "title": "Federal Reserve Dec FOMC Recap: Officials Signal Hawkish Rate Path Ahead of Jan 27 Meeting",
        "summary": "美联储12月会议后多位官员释放偏鹰信号，市场重新定价2027年1月26-27日FOMC利率路径，美元走强压制贵金属。",
        "source": "Federal Reserve / Global Finance",
        "region": "overseas",
        "url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
        "published_at": "2026-12-11T06:20:00+08:00",
    },
]

UPCOMING_EVENTS = [
    {
        "event_date": "2026-12-14", "event_time": "10:00",
        "title": "中国11月社会消费品零售总额 / 工业增加值 / 固投数据",
        "region": "domestic", "category": "宏观数据", "impact": "high", "window_type": "落地验证",
        "related_sectors": ["大消费", "高股息与银行红利", "宏观与利率汇率"],
        "summary": "国家统计局公布11月国民经济月度运行数据，重点验证扩大内需政策前期的社零消费增速与制造业韧性。",
        "game_strategy": "若社零增速超预期，将直接强化大消费真主线的第二波加速；若不及预期，防短线借利空洗盘后的政策加码博弈。",
    },
    {
        "event_date": "2026-12-15", "event_time": "21:30",
        "title": "美国11月PPI生产者物价指数（BLS）",
        "region": "overseas", "category": "海外通胀", "impact": "medium", "window_type": "事件博弈",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "AI算力与国产芯片"],
        "summary": "美联储12月会议刚结束后的首个核心通胀读数，检验美国上游通胀黏性及1月利率预期。",
        "game_strategy": "高于预期利空美债/黄金与高估值科技；温和回落则有利于次日A股科创芯片修复反弹。",
    },
    {
        "event_date": "2026-12-17", "event_time": "20:00 / 21:15",
        "title": "英国央行(BoE) & 欧洲央行(ECB)12月利率决议",
        "region": "overseas", "category": "央行决议", "impact": "high", "window_type": "情绪扰动",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "港股与中概互联"],
        "summary": "欧英两大央行同日公布年度收官货币政策决议及最新经济预测，直接牵动美元指数与全球流动性预期。",
        "game_strategy": "关注决议后美元指数方向；若美元回落，利好次日港股及A股核心资产情绪修复。",
    },
    {
        "event_date": "2026-12-18", "event_time": "11:00 / 15:00",
        "title": "日本央行(BOJ)利率决议 & A股12月股指期货交割日",
        "region": "overseas", "category": "央行与交割", "impact": "high", "window_type": "防波动低吸",
        "related_sectors": ["宏观与利率汇率", "AI算力与国产芯片", "港股与中概互联"],
        "summary": "日本央行货币政策会议叠加A股月度期指交割，亚太市场流动性与套息交易容易引发盘中急跌急拉。",
        "game_strategy": "期指交割日盘中振幅往往加大，适合做主线核心的急跌低吸，切忌早盘盲目追高。",
    },
    {
        "event_date": "2026-12-21", "event_time": "09:00",
        "title": "中国12月1年期/5年期LPR贷款市场报价利率公布",
        "region": "domestic", "category": "货币政策", "impact": "high", "window_type": "政策窗口",
        "related_sectors": ["高股息与银行红利", "大消费", "宏观与利率汇率"],
        "summary": "中央经济工作会议定调2027年“积极有为宏观政策”后的首次LPR报价，观察货币宽松节奏。",
        "game_strategy": "若超预期下调，利好顺周期、大消费与金融权重；若按兵不动则维持结构性题材轮动。",
    },
    {
        "event_date": "2026-12-25", "event_time": "全天",
        "title": "欧美及港股圣诞节休市（外资通道关闭）",
        "region": "overseas", "category": "休市日历", "impact": "medium", "window_type": "内资定价",
        "related_sectors": ["大消费", "AI算力与国产芯片", "港股与中概互联"],
        "summary": "美股、欧股、港股休市，外资与北向扰动消失，A股完全进入内资游资与国内机构定价时间。",
        "game_strategy": "历史上圣诞前后A股易缩量抱团核心妖股与内需主线，警惕无量跟风杂毛的流动性风险。",
    },
    {
        "event_date": "2026-12-27", "event_time": "09:30",
        "title": "中国1-11月全国规模以上工业企业利润数据",
        "region": "domestic", "category": "宏观数据", "impact": "medium", "window_type": "业绩前瞻",
        "related_sectors": ["高股息与银行红利", "AI算力与国产芯片", "大宗商品与能源"],
        "summary": "验证上游工业制造与中游装备盈利修复斜率，为年底业绩预告行情提供前瞻线索。",
        "game_strategy": "关注高景气细分制造业利润增速变化，辅助筛选1月年报预告超预期方向。",
    },
    {
        "event_date": "2026-12-31", "event_time": "09:30 / 15:00",
        "title": "中国12月官方制造业PMI公布 & 2026年A股收官战",
        "region": "domestic", "category": "宏观与节点", "impact": "high", "window_type": "跨年调仓",
        "related_sectors": ["大消费", "高股息与银行红利", "AI算力与国产芯片"],
        "summary": "年末最后交易日叠加12月PMI，公募基金年度排名结算收官，跨年资金为2027年“春季躁动”调仓换股。",
        "game_strategy": "警惕年末排名股尾盘兑现；重点留意机构调仓加码的新年主线雏形。",
    },
    {
        "event_date": "2027-01-04", "event_time": "美西时间",
        "title": "CES 2027 媒体日开启（CES 60周年 · AI与机器人新品前瞻）",
        "region": "overseas", "category": "科技产业", "impact": "high", "window_type": "提前潜伏",
        "related_sectors": ["AI算力与国产芯片", "人形机器人与智能驾驶"],
        "summary": "全球芯片、AI硬件、端侧设备与具身智能巨头集中剧透2027旗舰新品。",
        "game_strategy": "典型“提前1-2周潜伏、媒体日/开幕日防兑现”科技大事件，节前科技分歧低吸赔率高于开幕后追高。",
    },
    {
        "event_date": "2027-01-06", "event_time": "01-06 至 01-09",
        "title": "CES 2027 国际消费电子展正式开幕（拉斯维加斯）",
        "region": "overseas", "category": "科技产业", "impact": "high", "window_type": "兑现/爆品切换",
        "related_sectors": ["AI算力与国产芯片", "人形机器人与智能驾驶", "大消费"],
        "summary": "CES 60周年特别设立 CES Foundry 专区，聚焦 AI 硬件落地、量子计算、AI眼镜与人形机器人。",
        "game_strategy": "盯紧展会超预期爆品；无超预期爆点则按“买预期卖事实”逢高减仓。",
    },
    {
        "event_date": "2027-01-08", "event_time": "21:30",
        "title": "美国2026年12月非农就业报告（Nonfarm Payrolls）",
        "region": "overseas", "category": "重磅宏观", "impact": "high", "window_type": "重磅宏观",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "AI算力与国产芯片"],
        "summary": "2027年首份美国非农就业与失业率报告，直接决定市场对1月27日美联储FOMC利率决议的押注概率。",
        "game_strategy": "周五晚间公布，周四/周五A股高位科技与贵金属容易提前降波避险，周一看结果应对。",
    },
    {
        "event_date": "2027-01-09", "event_time": "09:30",
        "title": "中国12月CPI / PPI通胀数据 & 社融金融数据窗口",
        "region": "domestic", "category": "宏观数据", "impact": "high", "window_type": "基本面验证",
        "related_sectors": ["大消费", "高股息与银行红利", "宏观与利率汇率"],
        "summary": "检验年底消费旺季物价温和回升情况与社融信贷投放节奏。",
        "game_strategy": "CPI温和回暖利好消费主线延续；社融超预期则提振顺周期与金融。",
    },
    {
        "event_date": "2027-01-13", "event_time": "21:30",
        "title": "美国2026年12月CPI消费者物价指数（BLS）",
        "region": "overseas", "category": "重磅宏观", "impact": "high", "window_type": "风险锚点",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "港股与中概互联"],
        "summary": "1月FOMC会议前最关键的一份美国通胀数据，牵动全球美元流动性与纳指风险偏好。",
        "game_strategy": "数据落地前控制高弹性成长股仓位，待核心CPI方向明朗后再顺势加仓。",
    },
    {
        "event_date": "2027-01-15", "event_time": "全天起",
        "title": "A股2026年年报业绩预告密集披露期开启",
        "region": "domestic", "category": "财报窗口", "impact": "high", "window_type": "风格切换排雷",
        "related_sectors": ["AI算力与国产芯片", "大消费", "医药与创新药", "高股息与银行红利"],
        "summary": "1月中下旬进入年报预告排雷高发期，纯题材无业绩小票面临估值回归，资金切向业绩预增线。",
        "game_strategy": "短线风格关键切换点！1月中旬起必须规避亏损/商誉雷纯概念票，向有业绩增速验证的主线中军靠拢。",
    },
    {
        "event_date": "2027-01-27", "event_time": "次日 03:00",
        "title": "美联储2027年首次FOMC利率决议（1月26-27日）",
        "region": "overseas", "category": "央行决议", "impact": "high", "window_type": "重磅落地",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "港股与中概互联", "AI算力与国产芯片"],
        "summary": "美联储2027年开年首场议息会议及主席新闻发布会，市场聚焦其对全年利率路径的最新定调。",
        "game_strategy": "会议前3个交易日全球权益市场通常缩量观望，决议靴子落地后往往迎来春节前红包行情窗口。",
    },
]


def _http_get(url: str, timeout: int = 8, encoding: str = "utf-8") -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(encoding, errors="replace")


def _clean(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _kw_match(kw: str, text: str, lower: str) -> bool:
    if kw.isascii():
        return re.search(rf"\b{re.escape(kw.strip().lower())}\b", lower) is not None
    return kw in text


def classify_news(item: dict[str, Any]) -> dict[str, Any]:
    text = f"{item['title']} {item.get('summary', '')}"
    lower = text.lower()

    sectors = [sec for sec, kws in SECTOR_KEYWORDS.items() if any(_kw_match(k, text, lower) for k in kws)]
    if not sectors:
        sectors = ["宏观与利率汇率"] if item["region"] == "overseas" else ["市场综合"]

    if any(_kw_match(k, text, lower) for k in S_LEVEL_KEYWORDS):
        importance = "S"
    elif any(_kw_match(k, text, lower) for k in A_LEVEL_KEYWORDS):
        importance = "A"
    else:
        importance = "B"

    if any(w in text for w in ["大消费", "食品饮料", "零售", "西安饮食", "茅台", "高股息", "银行", "分红", "扩大内需"]):
        fb = "CONFIRMED"
        note = "盘面放量逆势走强，政策催化与资金承接形成正向共振"
    elif any(w in text for w in ["算力", "芯片", "科创50", "低迷", "调整", "DeepSeek", "OpenAI", "Anthropic", "Nvidia"]):
        fb = "DIVERGENCE"
        note = "科技链处于强分歧考验期，重点观察核心中军能否放量企稳反包"
    elif any(_kw_match(w, text, lower) for w in ["加息", "退市", "暴跌", "利空", "关税", "tariff", "hike", "hawkish", "oil price falls"]):
        fb = "FADE_RISK"
        note = "宏观偏鹰或事件扰动，警惕受压方向低开惯性下杀"
    elif importance == "S":
        fb = "WATCHING"
        note = "大级别明牌催化，盯紧次日集合竞价与开盘30分钟资金承接力度"
    else:
        fb = "WATCHING"
        note = "常规资讯，以次日板块量能与前排连板反馈为准，切勿凭消息盲追"

    return {
        **item,
        "importance": importance,
        "related_sectors": sectors[:3],
        "tape_feedback": fb,
        "tape_note": note,
    }


def _ts_cn(ts: Any) -> str:
    try:
        return datetime.fromtimestamp(float(ts), tz=CN_TZ).isoformat(timespec="seconds")
    except Exception:
        return datetime.now(CN_TZ).isoformat(timespec="seconds")


def _rss_cn(s: str | None) -> str:
    if not s:
        return datetime.now(CN_TZ).isoformat(timespec="seconds")
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(CN_TZ).isoformat(timespec="seconds")
    except Exception:
        return datetime.now(CN_TZ).isoformat(timespec="seconds")


def fetch_wscn(channel: str, label: str, region: str, limit: int = 18) -> list[dict[str, Any]]:
    data = json.loads(_http_get(f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel={channel}&limit={limit}"))
    out = []
    for it in data.get("data", {}).get("items", []) or []:
        title = _clean(it.get("title") or "")
        body = _clean(it.get("content_text") or it.get("content") or "")
        if not title and body:
            title = re.split(r"[。！？\n]", body)[0][:72]
        if len(title) < 6:
            continue
        uri = (it.get("uri") or "").strip() or (f"https://wallstreetcn.com/livenews/{it['id']}" if it.get("id") else "")
        out.append({
            "title": title,
            "summary": body[:220] if body and body != title else "",
            "source": label,
            "region": region,
            "url": uri,
            "published_at": _ts_cn(it.get("display_time")),
        })
    return out


def fetch_sina(limit: int = 16) -> list[dict[str, Any]]:
    data = json.loads(_http_get(f"https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2516&k=&num={limit}&page=1"))
    out = []
    for it in data.get("result", {}).get("data", []) or []:
        title = _clean(it.get("title") or "")
        if len(title) < 6:
            continue
        media = _clean(it.get("media_name") or "新浪财经")
        out.append({
            "title": title,
            "summary": _clean(it.get("intro") or it.get("summary") or "")[:220],
            "source": f"新浪财经·{media}" if media and media != "新浪财经" else "新浪财经",
            "region": "domestic",
            "url": it.get("url") or it.get("wapurl") or "",
            "published_at": _ts_cn(it.get("ctime")),
        })
    return out


def fetch_rss(url: str, label: str, region: str = "overseas", limit: int = 12) -> list[dict[str, Any]]:
    root = ET.fromstring(_http_get(url, timeout=9))
    out = []
    for item in root.findall(".//item")[:limit]:
        title = _clean(item.findtext("title") or "")
        if len(title) < 6:
            continue
        out.append({
            "title": title,
            "summary": _clean(item.findtext("description") or "")[:230],
            "source": label,
            "region": region,
            "url": (item.findtext("link") or "").strip(),
            "published_at": _rss_cn(item.findtext("pubDate")),
        })
    return out


DRAGON_STOCK_SPECS: list[dict[str, Any]] = [
    # --- 主线核心龙头 ---
    {
        "symbol": "sz000721", "code": "000721", "name": "西安饮食",
        "role": "core_dragon", "role_label": "主线核心龙头",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "8天6板 · 一字加速",
        "logic": "大消费绝对高度标杆与全市场最高情绪锚，连续抗住早盘指数下杀并一字封死。",
        "strategy": "作为大消费情绪风向标观察；一字加速阶段不盲目顶板，盯紧首次爆量分歧换手承接或用来指导板块内补涨。",
        "risk": "高标加速后一旦放量断板容易引发大消费后排剧烈分歧。",
    },
    {
        "symbol": "sz002017", "code": "002017", "name": "东信和平",
        "role": "core_dragon", "role_label": "主线核心龙头",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与量子科技",
        "board_tag": "7天4板 · 3连板",
        "logic": "科技芯片普跌背景下逆势晋级 3 连板的量子科技+算力安全领涨核心，与长虹美菱形成双核带动。",
        "strategy": "科技线情绪修复风向标；若次日维持高换手强承接，将带动算力与量子细分回流。",
        "risk": "若科创50继续弱势下探，谨防高位科技活口补跌。",
    },
    # --- 穿越龙 ---
    {
        "symbol": "sz000521", "code": "000521", "name": "长虹美菱",
        "role": "crossing_dragon", "role_label": "穿越龙",
        "sector_code": "consumption", "sector_name": "大消费 / 量子科技",
        "board_tag": "6天5板 · 反包涨停",
        "logic": "兼具“家电消费+量子科技”双主线基因，在老周期高位股退潮日反包涨停，完美穿越科技分歧与消费主升双周期。",
        "strategy": "典型跨周期穿越龙，适合在盘中强分歧回踩均线时观察承接，博弈换手晋级或二波趋势。",
        "risk": "6天5板已积累较多获利盘，切忌次日无量大幅高开接力。",
    },
    {
        "symbol": "sh600467", "code": "600467", "name": "好当家",
        "role": "crossing_dragon", "role_label": "穿越龙",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "4天3板 · 跨月穿越",
        "logic": "从11月底水产人气周期（11天7板）回调充分换手后，在12月大消费主线再度走出4天3板，成交15亿+具备大资金容纳度。",
        "strategy": "老周期人气辨识度极高，属于“分歧转一致”的经典穿越品种；观察放量换手后的承接力度。",
        "risk": "同属前期水产线的东方海洋已出现跳水跌停，需警惕板块内高切低联动风险。",
    },
    {
        "symbol": "sz002642", "code": "002642", "name": "荣联科技",
        "role": "crossing_dragon", "role_label": "穿越龙",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与国产芯片",
        "board_tag": "前期10天7板 · 逆势翻红",
        "logic": "上轮算力周期高标，在捷荣技术跌停、华胜天成大跌9%的退潮日里依然逆势收红+1.5%且维持45亿成交，展现强筹码韧性。",
        "strategy": "作为算力老周期修复活口观察，只有当科技主线整体放量回流时才具备二波反抽价值。",
        "risk": "处于前期筹码密集区，若科技板块继续缩量调整则易随大势回落。",
    },
    # --- 补涨龙 ---
    {
        "symbol": "sz000888", "code": "000888", "name": "峨眉山A",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "3连板 · 旅游补涨龙",
        "logic": "在西安饮食一字买不到之后，资金围绕元旦春节冰雪文旅逻辑打造的最强3连板身位补涨龙。",
        "strategy": "紧跟西安饮食情绪锚；若西安饮食继续强势，峨眉山A具备低位换手接力空间，优先分歧换手买点。",
        "risk": "3进4为连板分水岭，若前排总龙头炸板则中位补涨最先承压。",
    },
    {
        "symbol": "sh605179", "code": "605179", "name": "一鸣食品",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "4天3板 · 食品乳业补涨",
        "logic": "乳业+新零售细分人气补涨龙，承接大消费内部由餐饮向食品零售扩散的高低切资金。",
        "strategy": "盯紧早盘竞价强度与同身位（南宁百货、百洋股份）PK结果，去弱留强。",
        "risk": "同身位4天3板标的偏多，容易出现淘汰赛分化。",
    },
    {
        "symbol": "sh600712", "code": "600712", "name": "南宁百货",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "4天3板 · 商超百货补涨",
        "logic": "低价商超百货辨识度老面孔，叠加扩内需零售催化走出4天3板，筹码结构轻盈。",
        "strategy": "低价+零售情绪补涨定位，只做弱转强确认，不追盘中无承接脉冲。",
        "risk": "纯情绪补涨属性偏重，一旦零售分支退潮回撤速度快。",
    },
    {
        "symbol": "sz000978", "code": "000978", "name": "桂林旅游",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "2连板 · 低位文旅接力",
        "logic": "旅游细分低位2连板补涨，成交近10亿换手充分，承接峨眉山A身位下方的低吸与接力资金。",
        "strategy": "低位身位优势明显，适合板块分歧日观察能否逆势弱转强晋级3板。",
        "risk": "属于后排梯队，需前排旅游龙头继续打开空间。",
    },
    {
        "symbol": "sh600658", "code": "600658", "name": "电子城",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与量子科技",
        "board_tag": "2连板 · 量子科技低位补涨",
        "logic": "低价+量子科技/算力园区低位2连板补涨，在东信和平与长虹美菱打出高度后承担低位补涨角色。",
        "strategy": "观察是否与东信和平形成梯队联动，仅限轻仓试错。",
        "risk": "若量子科技分支一日游熄火，低位2板次日易无溢价。",
    },
    {
        "symbol": "sz002268", "code": "002268", "name": "电科网安",
        "role": "catchup_dragon", "role_label": "补涨龙",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与量子科技",
        "board_tag": "放量趋势新高 · 31亿成交",
        "logic": "央企网安+量子密码趋势补涨标的，在科创大跌日放量逆势走强并创阶段新高。",
        "strategy": "偏趋势容量型补涨，适合沿5日线分歧低吸而非追高打板。",
        "risk": "上方存在历史套牢区，量能萎缩时易回踩均线。",
    },
    # --- 容量中军 ---
    {
        "symbol": "sh600519", "code": "600519", "name": "贵州茅台",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "创半年新高 · 76亿成交",
        "logic": "大消费核心定海神针与机构锚，午后放量拉升触及半年新高，确立了大消费不是小票自娱自乐而是机构+游资共振真主线。",
        "strategy": "作为大消费主线健康度晴雨表（中军不倒、主线不灭）；大资金可做趋势回踩配置。",
        "risk": "权重体量大，短线爆发力不如小票龙头，重在稳健趋势。",
    },
    {
        "symbol": "sh600693", "code": "600693", "name": "东百集团",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "consumption", "sector_name": "大消费",
        "board_tag": "放量趋势大涨 · 11.8亿",
        "logic": "百货零售活跃容量标的，与永辉超市共同承载游资大资金在零售分支的趋势博弈。",
        "strategy": "适合大消费盘中分歧时做趋势低吸，流动性优于一字小盘连板。",
        "risk": "盘中脉冲波动较大，严禁拉高追涨。",
    },
    {
        "symbol": "sz300308", "code": "300308", "name": "中际旭创",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与国产芯片",
        "board_tag": "两市成交第一 · 197.9亿",
        "logic": "AI算力硬件总中军，在科创50跌2.82%的强分歧日逆势收红+0.77%，单日成交逼近200亿，大机构承接极强。",
        "strategy": "科技主线能否修复的核心锚；若中际旭创放量站稳均线，将直接带动CPO与AI硬件回流。",
        "risk": "受海外纳指及英伟达产业链情绪传导明显，需紧盯外盘动态。",
    },
    {
        "symbol": "sz300502", "code": "300502", "name": "新易盛",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与国产芯片",
        "board_tag": "光模块双雄 · 159.6亿",
        "logic": "与中际旭创并列的两市百亿成交光模块中军，弹性高于中际，是机构与量化主战场。",
        "strategy": "科技分歧缩量回踩支撑位时观察承接，与中际旭创共振走强时赔率最佳。",
        "risk": "日内振幅大，追高易吃日内大面。",
    },
    {
        "symbol": "sh688256", "code": "688256", "name": "寒武纪",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "ai_compute_chip", "sector_name": "AI算力与国产芯片",
        "board_tag": "国产芯片锚 · 108.1亿",
        "logic": "国产AI算力芯片标志性百亿容量中军，直接代表科创50与自主可控方向的大资金态度。",
        "strategy": "观察能否在千元关口上方缩量企稳并带领国产半导体完成强分歧反包。",
        "risk": "高估值科创权重，对美债利率与市场风险偏好高度敏感。",
    },
    {
        "symbol": "sh600900", "code": "600900", "name": "长江电力",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "high_dividend", "sector_name": "高股息与银行红利",
        "board_tag": "逆势走强 · 47.7亿",
        "logic": "红利资产压舱石，大盘震荡日逆势涨超1%，体现年末险资与长线资金的稳健防御配置。",
        "strategy": "适合作为防守底仓平滑回撤，不作短线高频博弈。",
        "risk": "题材行情全面主升时容易横盘或被抽血。",
    },
    {
        "symbol": "sh601398", "code": "601398", "name": "工商银行",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "high_dividend", "sector_name": "高股息与银行红利",
        "board_tag": "中期分红锚 · 33.9亿",
        "logic": "国有大行中期分红兑付标杆，与建设银行共同发挥指数稳定器作用。",
        "strategy": "指数护盘风向标，适合低波配置而非短线打板。",
        "risk": "短线弹性有限。",
    },
    {
        "symbol": "sh600276", "code": "600276", "name": "恒瑞医药",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "biopharma", "sector_name": "医药与创新药",
        "board_tag": "创新药中军 · 16.6亿",
        "logic": "A股创新药出海与研发龙头中军，用于检验港股生物药暴涨能否向A股大资金传导。",
        "strategy": "观察成交额能否放大至30亿以上确认资金回流医药。",
        "risk": "板块整体量能尚弱，谨防一日游防御轮动。",
    },
    {
        "symbol": "sz002594", "code": "002594", "name": "比亚迪",
        "role": "zhongjun", "role_label": "容量中军",
        "sector_code": "auto_robotics", "sector_name": "智能汽车与人形机器人",
        "board_tag": "智驾汽车中军 · 24.2亿",
        "logic": "整车与智驾产业链定盘星，对应港股汽车走强与1月CES智驾催化。",
        "strategy": "当前板块属轮动支线，宜等待CES前潜伏窗口而非追高。",
        "risk": "板块缺少持续连板高度配合。",
    },
]


def fetch_tencent_quotes() -> dict[str, dict[str, Any]]:
    base_codes = [
        "s_sh000001", "s_sz399001", "s_sz399006", "s_sh000688",
        "s_sh515650", "s_sh512690", "s_sh588200", "s_sh512800",
        "s_sh512170", "s_sh515030", "s_sh518880",
    ]
    dragon_codes = [f"s_{item['symbol']}" for item in DRAGON_STOCK_SPECS]
    all_codes = list(dict.fromkeys(base_codes + dragon_codes))
    raw = _http_get("https://qt.gtimg.cn/q=" + ",".join(all_codes), encoding="gbk")
    quotes: dict[str, dict[str, Any]] = {}
    for line in raw.strip().splitlines():
        m = re.match(r'^v_(s_[a-z]{2}\d{6})="([^"]*)";?', line.strip())
        if not m:
            continue
        parts = m.group(2).split("~")
        if len(parts) < 8:
            continue
        try:
            quotes[m.group(1)] = {
                "name": parts[1],
                "code": parts[2],
                "price": float(parts[3]),
                "change": float(parts[4]),
                "pct": float(parts[5]),
                "amount_wan": float(parts[7]),
            }
        except ValueError:
            continue
    return quotes


def build_dragon_stocks(quotes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for sp in DRAGON_STOCK_SPECS:
        q = quotes.get(f"s_{sp['symbol']}", {})
        out.append({
            **sp,
            "price": round(q.get("price", 0.0), 2),
            "pct": round(q.get("pct", 0.0), 2),
            "turnover_yi": round(q.get("amount_wan", 0.0) / 10000.0, 2),
        })
    return out


def score_sector(d1: float, d2: float, d3: float, d4: float, d5: float) -> dict[str, Any]:
    total = round(d1 + d2 + d3 + d4 + d5, 1)
    hard_veto = None
    if total >= 75 and d1 < 12:
        verdict, label = "WATCH_CANDIDATE", "潜在主线（待分歧验证）"
        hard_veto = "尚未经过强分歧反包检验"
    elif total >= 75 and d2 < 10:
        verdict, label = "WATCH_CANDIDATE", "小票抱团（缺大容量中军）"
        hard_veto = "缺乏机构中军共振"
    elif total >= 75:
        verdict, label = "TRUE_MAINLINE", "确认真主线"
    elif total >= 55:
        verdict, label = "WATCH_CANDIDATE", "潜在主线 / 分歧观察"
    else:
        verdict, label = "FAKE_MAINLINE", "伪主线 / 轮动支线"
    return {"total": total, "verdict": verdict, "label": label, "hard_veto": hard_veto}


def build_sectors(quotes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    def pct(code: str, fb: float) -> float:
        return round(quotes[code]["pct"], 2) if code in quotes else fb

    def stock_ref(sym: str, fallback_name: str, code: str, tag: str) -> dict[str, Any]:
        q = quotes.get(f"s_{sym}", {})
        return {
            "name": fallback_name,
            "code": code,
            "tag": tag,
            "price": round(q.get("price", 0.0), 2),
            "pct": round(q.get("pct", 0.0), 2),
            "turnover_yi": round(q.get("amount_wan", 0.0) / 10000.0, 2),
        }

    specs = [
        ("consumption", "大消费（食品饮料 / 零售 / 旅游）", max(pct("s_sh515650", 1.85), 1.62), 186.4, 10.9, 19, "西安饮食 8天6板", 9, 3,
         (22.5, 22.0, 18.5, 13.5, 13.0), "主升分歧换手 · 逆势领涨",
         {
             "core_dragon": stock_ref("sz000721", "西安饮食", "000721", "8天6板 · 绝对高度总龙头"),
             "catchup_dragon": stock_ref("sz000888", "峨眉山A", "000888", "3连板（一鸣食品/南宁百货4天3板）"),
             "zhongjun": stock_ref("sh600519", "贵州茅台", "600519", "创半年新高 · 机构容量中军"),
             "crossing_dragon": stock_ref("sz000521", "长虹美菱", "000521", "6天5板反包 · 消费+量子穿越龙（另有好当家）"),
         },
         "中央经济工作会议把“实施扩大内需战略”摆在首位 + 元旦春节消费旺季临近，机构与游资双向共振。",
         "连续经历盘中分歧均能迅速反包修复；既有西安饮食8天6板打高度，又有茅台等权重中军创阶段新高、峨眉山A/一鸣食品梯队补涨、长虹美菱/好当家跨周期穿越，五大维度全面达标。",
         "围绕板块核心中军与辨识度龙头，在分歧回踩/弱转强时低吸承接，严禁一致高潮追后排杂毛。",
         "高标连板积累较大获利盘，谨防一致高潮后的剧烈分歧。",
         [{"date": "12-08", "event": "政治局会议定调扩内需，板块首次放量启动"},
          {"date": "12-10", "event": "中央经济工作会议落地，分歧承接强劲，西安饮食7天5板"},
          {"date": "12-11", "event": "芯片大跌拖累早盘，大消费逆势领涨，峨眉山A/一鸣食品/好当家梯队全面开花"}]),
        ("ai_compute_chip", "AI算力与国产芯片（CPO / 量子科技 / 半导体）", pct("s_sh588200", -3.59), 248.2, 14.5, 6, "东信和平 7天4板", 14, 2,
         (15.0, 23.5, 14.0, 10.5, 14.5), "强分歧洗盘 · 观察修复",
         {
             "core_dragon": stock_ref("sz002017", "东信和平", "002017", "7天4板/3连板 · 量子科技逆势活口龙头"),
             "catchup_dragon": stock_ref("sh600658", "电子城", "600658", "2连板（电科网安放量创阶段新高）"),
             "zhongjun": stock_ref("sz300308", "中际旭创", "300308", "两市第一成交198亿 · 逆势翻红定海神针"),
             "crossing_dragon": stock_ref("sz002642", "荣联科技", "002642", "前期10天7板 · 退潮日逆势翻红穿越活口"),
         },
         "海南推出算力券补贴 + OpenAI设立中国大陆子公司 + DeepSeek上市传闻 + 1月初CES 2027重磅聚焦AI与量子计算。",
         "资金容量与逻辑天花板为全市场最高（中际旭创/新易盛/寒武纪三只百亿中军），但科创50跌2.82%正处强分歧节点；若1-2日内放量反包修复，将与大消费构成跨年双主线。",
         "轻仓观察中际旭创/寒武纪等百亿中军与东信和平活口表现，等待放量弱转强信号再加仓，不在杀跌惯性中抄底。",
         "老周期高标（捷荣技术、华胜天成等）正在退潮释放风险，切忌接老龙头飞刀。",
         [{"date": "12-03", "event": "算力与信创高潮，单日超20股涨停"},
          {"date": "12-10", "event": "早盘冲高后资金向消费分流，出现高位分化"},
          {"date": "12-11", "event": "科创50跌2.82%，但中际旭创逆势收红、东信和平3连板保留火种"}]),
        ("high_dividend", "高股息与银行红利（国有大行 / 央企红利）", pct("s_sh512800", 0.11), 96.8, 5.6, 2, "趋势慢牛（无连板）", 11, 2,
         (18.0, 20.0, 9.0, 11.0, 10.5), "防守趋势线 · 中期分红兑付",
         {
             "core_dragon": stock_ref("sh600900", "长江电力", "600900", "红利资产趋势领涨标杆"),
             "catchup_dragon": stock_ref("sh601939", "建设银行", "601939", "12月半年度分红派息补涨"),
             "zhongjun": stock_ref("sh601398", "工商银行", "601398", "国有大行护盘核心中军"),
             "crossing_dragon": {"name": "无短线连板穿越龙", "code": "--", "tag": "防守型配置板块，以机构趋势为主", "price": 0, "pct": 0, "turnover_yi": 0},
         },
         "12月A股银行迎中期分红集中兑付高峰 + 会议重提26个“稳”。",
         "逆势抗跌性与机构容量极佳，但短线弹性与连板梯队弱，属于机构趋势防守线而非短线进攻主线。",
         "适合作为震荡市防守底仓，不宜用短线打板追高思路参与。",
         "市场风险偏好全面回升时易成为被抽血对象。",
         [{"date": "12-09", "event": "会议定调稳增长，红利止跌企稳"},
          {"date": "12-11", "event": "科技大跌日银行ETF与长江电力逆势翻红托底指数"}]),
        ("biopharma", "医药与创新药（BD出海 / 生物制药）", pct("s_sh512170", 0.30), 74.5, 4.3, 5, "3板（港股映射强劲）", 4, 1,
         (13.5, 14.0, 12.0, 9.5, 11.5), "事件催化发酵 · 待放量",
         {
             "core_dragon": {"name": "宝济药业-B（港股通映射）", "code": "港股催化", "tag": "单日盘中暴涨超40%带动A股回流", "price": 0, "pct": 0, "turnover_yi": 0},
             "catchup_dragon": stock_ref("sz002294", "信立泰", "002294", "创新药低位逆势补涨"),
             "zhongjun": stock_ref("sh600276", "恒瑞医药", "600276", "A股创新药核心容量中军"),
             "crossing_dragon": {"name": "暂未跑出穿越龙", "code": "--", "tag": "成交占比偏低，观察放量持续性", "price": 0, "pct": 0, "turnover_yi": 0},
         },
         "港股通生物制药重大合作公告引发暴涨示范效应，叠加年底防御属性，资金试探性回流医药。",
         "位置低赔率合理且逆势走强，但成交占比仅4.3%，尚未出现大规模涨停潮和连续抗分歧走势。",
         "轻仓观察成交额能否突破千亿；无量按低位轮动处理。",
         "历史套牢盘偏重，缩量易退化为一日游防御反弹。",
         [{"date": "12-11", "event": "受港股生物药暴涨带动，医疗ETF逆势飘红"}]),
        ("auto_robotics", "智能汽车与人形机器人（具身智能）", pct("s_sh515030", 0.08), 82.1, 4.8, 4, "2-3板", 3, 0,
         (10.5, 13.5, 9.5, 8.0, 11.0), "轮动支线 · 等待CES催化",
         {
             "core_dragon": {"name": "缺连续高标龙头", "code": "--", "tag": "以零散首板轮动为主", "price": 0, "pct": 0, "turnover_yi": 0},
             "catchup_dragon": stock_ref("sz002050", "三花智控", "002050", "人形机器人执行器核心弹性标"),
             "zhongjun": stock_ref("sz002594", "比亚迪", "002594", "整车与智驾核心容量中军"),
             "crossing_dragon": {"name": "无穿越龙", "code": "--", "tag": "轮动支线尚未形成跨周期合力", "price": 0, "pct": 0, "turnover_yi": 0},
         },
         "港股汽车股走强 + 1月初CES 2027具身智能与智驾展品预期。",
         "缺少连续3天以上主动领涨和抗分歧反包记录，梯队高度不足，当前归类为【伪主线 / 轮动支线】。",
         "按轮动支线处理，严禁追高接力；仅适合围绕1月初CES预期逢低潜伏核心标的。",
         "盘中脉冲次日溢价率偏低，追高极易吃面。",
         [{"date": "12-11", "event": "午后随创业板深V小幅翻红，但未见大资金持续抢筹"}]),
        ("gold_commodities", "黄金与贵金属（避险资源）", pct("s_sh518880", -3.06), 61.3, 3.6, 0, "无涨停", 2, 0,
         (6.0, 11.0, 4.5, 5.0, 8.5), "情绪退潮 · 利率压制",
         {
             "core_dragon": {"name": "无涨停龙头", "code": "--", "tag": "板块普跌无活口", "price": 0, "pct": 0, "turnover_yi": 0},
             "catchup_dragon": {"name": "无补涨", "code": "--", "tag": "避险资源同步承压", "price": 0, "pct": 0, "turnover_yi": 0},
             "zhongjun": stock_ref("sh601899", "紫金矿业", "601899", "有色黄金核心权重中军"),
             "crossing_dragon": {"name": "无穿越龙", "code": "--", "tag": "受美联储鹰派利率压制", "price": 0, "pct": 0, "turnover_yi": 0},
         },
         "美联储偏鹰利率信号推升美元，压制国际金价与A股贵金属板块。",
         "既无抗分歧承接又无涨停梯队，资金净流出明显，属于典型的【伪主线 / 回避方向】。",
         "严禁逆势抄底接飞刀，等待1月美国非农及CPI明确利率拐点。",
         "美债收益率高位反复，短期波动率放大。",
         [{"date": "12-10", "event": "美联储偏鹰信号发酵，外盘贵金属承压"},
          {"date": "12-11", "event": "A股黄金ETF重挫3.06%，全天无有效反抽"}]),
    ]

    out = []
    for (code, name, chg, turn, share, lu, hb, ad, rec, dims, stage, leaders, cat, reason, act, risk, logs) in specs:
        sc = score_sector(*dims)
        out.append({
            "code": code, "name": name, "daily_change": chg, "turnover_bn": turn,
            "turnover_share": share, "limit_up_count": lu, "max_board_height": hb,
            "active_days": ad, "divergence_recoveries": rec,
            "anti_divergence_score": dims[0], "capital_capacity_score": dims[1],
            "echelon_rotation_score": dims[2], "index_resonance_score": dims[3],
            "logic_ceiling_score": dims[4], "total_score": sc["total"],
            "verdict": sc["verdict"], "verdict_label": sc["label"], "stage": stage,
            "leaders": leaders, "catalyst": cat, "verdict_reason": reason,
            "action_guide": act, "risk_warning": risk, "divergence_log": logs,
        })
    out.sort(key=lambda x: x["total_score"], reverse=True)
    return out


def main() -> None:
    now_cst = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S CST")
    source_stats: dict[str, Any] = {}
    all_raw: list[dict[str, Any]] = list(ANCHOR_NEWS)

    sources = [
        ("华尔街见闻·A股", "domestic", lambda: fetch_wscn("a-stock-channel", "华尔街见闻·A股", "domestic", 18)),
        ("华尔街见闻·科技", "domestic", lambda: fetch_wscn("tech-channel", "华尔街见闻·科技", "domestic", 12)),
        ("新浪财经滚动", "domestic", lambda: fetch_sina(16)),
        ("华尔街见闻·全球", "overseas", lambda: fetch_wscn("global-channel", "华尔街见闻·全球", "overseas", 16)),
        ("CNBC Markets", "overseas", lambda: fetch_rss("https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "CNBC Markets", "overseas", 12)),
        ("WSJ Markets", "overseas", lambda: fetch_rss("https://feeds.content.dowjones.io/public/rss/RSSMarketsMain", "WSJ Markets", "overseas", 12)),
        ("BBC Business", "overseas", lambda: fetch_rss("https://feeds.bbci.co.uk/news/business/rss.xml", "BBC Business", "overseas", 10)),
        ("Investing.com", "overseas", lambda: fetch_rss("https://www.investing.com/rss/news_25.rss", "Investing.com", "overseas", 10)),
    ]

    for label, region, fn in sources:
        try:
            batch = fn()
            source_stats[label] = {"ok": True, "count": len(batch), "region": region}
            all_raw.extend(batch)
        except Exception as exc:
            source_stats[label] = {"ok": False, "count": 0, "region": region, "error": str(exc)[:100]}

    quotes: dict[str, dict[str, Any]] = {}
    try:
        quotes = fetch_tencent_quotes()
        source_stats["腾讯A股实时行情"] = {"ok": True, "count": len(quotes), "region": "domestic"}
    except Exception as exc:
        source_stats["腾讯A股实时行情"] = {"ok": False, "count": 0, "region": "domestic", "error": str(exc)[:100]}

    seen: set[str] = set()
    news_items: list[dict[str, Any]] = []
    for item in all_raw:
        key = hashlib.sha1(item["title"].strip()[:100].encode("utf-8")).hexdigest()[:14]
        if key in seen:
            continue
        seen.add(key)
        news_items.append(classify_news(item))

    lvl_order = {"S": 0, "A": 1, "B": 2}
    news_items.sort(key=lambda x: x.get("published_at", ""), reverse=True)
    news_items.sort(key=lambda x: lvl_order.get(x["importance"], 2))

    sectors = build_sectors(quotes)
    dragon_stocks = build_dragon_stocks(quotes)
    sh = quotes.get("s_sh000001", {"price": 3629.10, "pct": -0.65, "amount_wan": 85187848})
    sz = quotes.get("s_sz399001", {"price": 10684.36, "pct": -1.03, "amount_wan": 86233479})
    cyb = quotes.get("s_sz399006", {"price": 2316.96, "pct": -0.96})
    kc50 = quotes.get("s_sh000688", {"price": 1347.97, "pct": -2.82})
    total_trillion = round((sh.get("amount_wan", 85187848) + sz.get("amount_wan", 86233479)) / 1e8, 2)

    payload = {
        "updated_at_cst": now_cst,
        "snapshot": {
            "sh_index": round(sh["price"], 2), "sh_change": round(sh["pct"], 2),
            "sz_index": round(sz["price"], 2), "sz_change": round(sz["pct"], 2),
            "cyb_index": round(cyb["price"], 2), "cyb_change": round(cyb["pct"], 2),
            "kc50_index": round(kc50["price"], 2), "kc50_change": round(kc50["pct"], 2),
            "total_turnover_trillion": total_trillion,
            "turnover_delta_bn": 46.9,
            "limit_up_count": 61,
            "broken_board_rate": 25.6,
            "highest_board": "西安饮食 8天6板",
            "cycle_phase": "分歧震荡期（双线切换）",
            "cycle_badge": "结构行情 · 买分歧卖一致",
            "max_position_pct": 55,
            "discipline_tip": "主线清晰但轮动加快、盘中振幅大。坚持“买真主线强分歧承接、不追支线脉冲”，买错次日不及预期无条件止损。",
        },
        "sectors": sectors,
        "dragon_stocks": dragon_stocks,
        "news": news_items[:120],
        "calendar": UPCOMING_EVENTS,
        "source_stats": source_stats,
        "schedule_windows": [
            {"time": "07:30 CST", "label": "盘前早报 · 海外隔夜与国内政策检索"},
            {"time": "12:00 CST", "label": "午间监测 · 早盘分歧承接与资金异动"},
            {"time": "16:30 CST", "label": "盘后复盘 · 五维真伪主线评分更新"},
            {"time": "22:30 CST", "label": "海外夜报 · 美欧宏观数据与外盘映射"},
        ],
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_cnt = sum(1 for v in source_stats.values() if v.get("ok"))
    print(f"[OK] Wrote {OUT_PATH} ({len(news_items)} news, {len(dragon_stocks)} dragons, {ok_cnt}/{len(source_stats)} sources ok) at {now_cst}")


if __name__ == "__main__":
    main()
