"""Full-market automated A-share data crawler & analysis engine (v2.2).

Live sources (zero API keys, verified overseas-friendly):
1. Eastmoney push2ex: Full-market Limit-Up Pool (ZT), Broken-Board Pool (ZB),
   Limit-Down Pool (DT), and Strong-Stock Pool (QS).
2. Tencent Finance proxy.finance.qq.com: Full-market Industry & Concept Sector
   Rankings (1D/5D/20D return, turnover, net main-force flow, breadth, leader)
   and Full-Market Top-60 Turnover Ranking (for institutional Zhongjun detection).
3. Tencent web.ifzq.gtimg.cn & qt.gtimg.cn: Live major A-share indices, exact
   two-market turnover, and 50-day daily K-lines for automatic 2-wave / 3-wave
   crossing-dragon (二波/三波穿越龙) structural recognition.
4. Domestic & Overseas News: WallstreetCN (A-Stock/Tech/Global), Sina Finance,
   CNBC, WSJ, BBC Business, Investing.com.

Outputs docs/data/live_data.json for GitHub Pages.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

CN_TZ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "data" / "live_data.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Referer": "https://quote.eastmoney.com/",
}

SECTOR_KEYWORDS: dict[str, list[str]] = {
    "大消费": [
        "消费", "内需", "食品", "饮料", "白酒", "茅台", "零售", "旅游", "餐饮", "免税",
        "商超", "酒店", "家电", "小家电", "厨卫", "影视", "乳品", "渔业", "社零", "元旦",
        "春节", "西安饮食", "retail", "consumer",
    ],
    "AI算力与科技": [
        "算力", "人工智能", "大模型", "DeepSeek", "芯片", "半导体", "光模块", "CPO",
        "GPU", "英伟达", "Nvidia", "华为", "昇腾", "科创", "MiniMax", "数据中心", "量子",
        "软件", "通信", "IT服务", "Manus", "CES", "OpenAI", "Anthropic", "Claude", "AI",
        "chip", "chips", "semiconductor", "artificial intelligence", "data center",
    ],
    "高股息与红利": [
        "高股息", "红利", "银行", "分红", "派息", "险资", "央企", "国企", "煤炭", "电力",
        "电网", "水电", "工商银行", "建设银行", "dividend",
    ],
    "医药与创新药": [
        "创新药", "医药", "生物制药", "CXO", "医疗", "医保", "集采", "FDA", "临床",
        "biotech", "pharma", "health",
    ],
    "汽车与机器人": [
        "机器人", "具身智能", "智驾", "自动驾驶", "特斯拉", "Tesla", "汽车", "新能源车",
        "电机", "通用设备", "低空", "无人机", "robotics", "EV", "autonomous",
    ],
    "宏观与利率汇率": [
        "中央经济工作会议", "政治局", "央行", "美联储", "FOMC", "Fed", "降息", "加息",
        "LPR", "CPI", "PPI", "非农", "GDP", "汇率", "人民币", "美元", "国债", "欧央行",
        "ECB", "日央行", "BOJ", "inflation", "Treasury", "interest rate", "tariff", "金融系统",
    ],
    "大宗商品与能源": [
        "原油", "黄金", "白银", "有色", "铜", "稀土", "石油", "OPEC", "金价", "油价",
        "农化", "化工", "gold", "oil", "crude", "commodity", "copper", "mining",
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

UPCOMING_EVENTS = [
    {
        "event_date": "2026-12-14", "event_time": "10:00",
        "title": "中国11月社会消费品零售总额 / 工业增加值 / 固投数据",
        "region": "domestic", "category": "宏观数据", "impact": "high", "window_type": "落地验证",
        "related_sectors": ["大消费", "高股息与红利", "宏观与利率汇率"],
        "summary": "国家统计局公布11月国民经济月度运行数据，重点验证扩大内需政策前期的社零消费增速与制造业韧性。",
        "game_strategy": "若社零增速超预期，将直接强化大消费主线加速；若不及预期，防短线借利空洗盘后的政策加码博弈。",
    },
    {
        "event_date": "2026-12-15", "event_time": "21:30",
        "title": "美国11月PPI生产者物价指数（BLS）",
        "region": "overseas", "category": "海外通胀", "impact": "medium", "window_type": "事件博弈",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "AI算力与科技"],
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
        "related_sectors": ["宏观与利率汇率", "AI算力与科技", "港股与中概互联"],
        "summary": "日本央行货币政策会议叠加A股月度期指交割，亚太市场流动性与套息交易容易引发盘中急跌急拉。",
        "game_strategy": "期指交割日盘中振幅往往加大，适合做主线核心的急跌低吸，切忌早盘盲目追高。",
    },
    {
        "event_date": "2026-12-21", "event_time": "09:00",
        "title": "中国12月1年期/5年期LPR贷款市场报价利率公布",
        "region": "domestic", "category": "货币政策", "impact": "high", "window_type": "政策窗口",
        "related_sectors": ["高股息与红利", "大消费", "宏观与利率汇率"],
        "summary": "中央经济工作会议定调2027年“积极有为宏观政策”后的首次LPR报价，观察货币宽松节奏。",
        "game_strategy": "若超预期下调，利好顺周期、大消费与金融权重；若按兵不动则维持结构性题材轮动。",
    },
    {
        "event_date": "2026-12-25", "event_time": "全天",
        "title": "欧美及港股圣诞节休市（外资通道关闭）",
        "region": "overseas", "category": "休市日历", "impact": "medium", "window_type": "内资定价",
        "related_sectors": ["大消费", "AI算力与科技", "港股与中概互联"],
        "summary": "美股、欧股、港股休市，外资与北向扰动消失，A股完全进入内资游资与国内机构定价时间。",
        "game_strategy": "历史上圣诞前后A股易缩量抱团核心妖股与内需主线，警惕无量跟风杂毛的流动性风险。",
    },
    {
        "event_date": "2026-12-27", "event_time": "09:30",
        "title": "中国1-11月全国规模以上工业企业利润数据",
        "region": "domestic", "category": "宏观数据", "impact": "medium", "window_type": "业绩前瞻",
        "related_sectors": ["高股息与红利", "AI算力与科技", "大宗商品与能源"],
        "summary": "验证上游工业制造与中游装备盈利修复斜率，为年底业绩预告行情提供前瞻线索。",
        "game_strategy": "关注高景气细分制造业利润增速变化，辅助筛选1月年报预告超预期方向。",
    },
    {
        "event_date": "2026-12-31", "event_time": "09:30 / 15:00",
        "title": "中国12月官方制造业PMI公布 & 2026年A股收官战",
        "region": "domestic", "category": "宏观与节点", "impact": "high", "window_type": "跨年调仓",
        "related_sectors": ["大消费", "高股息与红利", "AI算力与科技"],
        "summary": "年末最后交易日叠加12月PMI，公募基金年度排名结算收官，跨年资金为2027年“春季躁动”调仓换股。",
        "game_strategy": "警惕年末排名股尾盘兑现；重点留意机构调仓加码的新年主线雏形。",
    },
    {
        "event_date": "2027-01-04", "event_time": "美西时间",
        "title": "CES 2027 媒体日开启（CES 60周年 · AI与机器人新品前瞻）",
        "region": "overseas", "category": "科技产业", "impact": "high", "window_type": "提前潜伏",
        "related_sectors": ["AI算力与科技", "汽车与机器人"],
        "summary": "全球芯片、AI硬件、端侧设备与具身智能巨头集中剧透2027旗舰新品。",
        "game_strategy": "典型“提前1-2周潜伏、媒体日/开幕日防兑现”科技大事件，节前科技分歧低吸赔率高于开幕后追高。",
    },
    {
        "event_date": "2027-01-06", "event_time": "01-06 至 01-09",
        "title": "CES 2027 国际消费电子展正式开幕（拉斯维加斯）",
        "region": "overseas", "category": "科技产业", "impact": "high", "window_type": "兑现/爆品切换",
        "related_sectors": ["AI算力与科技", "汽车与机器人", "大消费"],
        "summary": "CES 60周年特别设立 CES Foundry 专区，聚焦 AI 硬件落地、量子计算、AI眼镜与人形机器人。",
        "game_strategy": "盯紧展会超预期爆品；无超预期爆点则按“买预期卖事实”逢高减仓。",
    },
    {
        "event_date": "2027-01-08", "event_time": "21:30",
        "title": "美国2026年12月非农就业报告（Nonfarm Payrolls）",
        "region": "overseas", "category": "重磅宏观", "impact": "high", "window_type": "重磅宏观",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "AI算力与科技"],
        "summary": "2027年首份美国非农就业与失业率报告，直接决定市场对1月27日美联储FOMC利率决议的押注概率。",
        "game_strategy": "周五晚间公布，周四/周五A股高位科技与贵金属容易提前降波避险，周一看结果应对。",
    },
    {
        "event_date": "2027-01-09", "event_time": "09:30",
        "title": "中国12月CPI / PPI通胀数据 & 社融金融数据窗口",
        "region": "domestic", "category": "宏观数据", "impact": "high", "window_type": "基本面验证",
        "related_sectors": ["大消费", "高股息与红利", "宏观与利率汇率"],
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
        "related_sectors": ["AI算力与科技", "大消费", "医药与创新药", "高股息与红利"],
        "summary": "1月中下旬进入年报预告排雷高发期，纯题材无业绩小票面临估值回归，资金切向业绩预增线。",
        "game_strategy": "短线风格关键切换点！1月中旬起必须规避亏损/商誉雷纯概念票，向有业绩增速验证的主线中军靠拢。",
    },
    {
        "event_date": "2027-01-20", "event_time": "09:00",
        "title": "中国2027年1月LPR报价 & 2026年全年GDP数据窗口",
        "region": "domestic", "category": "重磅宏观", "impact": "high", "window_type": "开年定调",
        "related_sectors": ["大消费", "高股息与红利", "宏观与利率汇率"],
        "summary": "2027年首次LPR报价叠加全年GDP与12月国民经济运行数据发布，决定春季躁动行情的宏观斜率。",
        "game_strategy": "关注降息预期与经济数据是否形成共振；数据超预期利好顺周期与消费权重。",
    },
    {
        "event_date": "2027-01-27", "event_time": "次日 03:00",
        "title": "美联储2027年首次FOMC利率决议（1月26-27日）",
        "region": "overseas", "category": "央行决议", "impact": "high", "window_type": "重磅落地",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "港股与中概互联", "AI算力与科技"],
        "summary": "美联储2027年开年首场议息会议及主席新闻发布会，市场聚焦其对全年利率路径的最新定调。",
        "game_strategy": "会议前3个交易日全球权益市场通常缩量观望，决议靴子落地后往往迎来春节前红包行情窗口。",
    },
    {
        "event_date": "2027-01-31", "event_time": "09:30",
        "title": "中国1月官方制造业PMI & 年报业绩预告收官截止日",
        "region": "domestic", "category": "宏观与财报", "impact": "high", "window_type": "排雷结束",
        "related_sectors": ["AI算力与科技", "大消费", "医药与创新药"],
        "summary": "年报业绩预告强制披露截止，业绩雷集中出清完毕，短线资金风险偏好往往显著回升。",
        "game_strategy": "1月31日业绩雷彻底落地后，往往是春节前后题材股与科技成长股情绪回暖的重要拐点。",
    },
    {
        "event_date": "2027-02-05", "event_time": "21:30",
        "title": "美国2027年1月非农就业报告（Nonfarm Payrolls）",
        "region": "overseas", "category": "重磅宏观", "impact": "high", "window_type": "重磅宏观",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "港股与中概互联"],
        "summary": "年初首次就业市场年度基准修正叠加1月非农数据，易引发美元与美债收益率剧烈波动。",
        "game_strategy": "恰逢春节长假前夕，警惕外盘波动对节前持仓意愿的影响。",
    },
    {
        "event_date": "2027-02-06", "event_time": "全天",
        "title": "2027年农历春节长假消费与票房数据窗口（除夕至初六）",
        "region": "domestic", "category": "节日催化", "impact": "high", "window_type": "假期催化",
        "related_sectors": ["大消费", "AI算力与科技", "港股与中概互联"],
        "summary": "春节旅游人次、免税零售、电影票房以及假期海外AI/美股科技大事件将直接决定节后首周A股开盘主线。",
        "game_strategy": "节前轻仓过节防外盘黑天鹅，节后紧盯假期发酵最强的科技新催化与超预期消费数据。",
    },
    {
        "event_date": "2027-02-11", "event_time": "21:30",
        "title": "美国2027年1月CPI消费者物价指数（BLS）",
        "region": "overseas", "category": "海外通胀", "impact": "high", "window_type": "风险锚点",
        "related_sectors": ["宏观与利率汇率", "大宗商品与能源", "AI算力与科技"],
        "summary": "1月年度权重调整后的首份美国CPI报告，决定3月FOMC利率预期方向。",
        "game_strategy": "关注核心服务通胀环比变化，决定节后成长股估值扩张空间。",
    },
]


# ---------------------------------------------------------------------------
# HTTP & Parsing Helpers
# ---------------------------------------------------------------------------

def _http_get(url: str, timeout: int = 9, encoding: str = "utf-8") -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(encoding, errors="replace")


def _get_json(url: str, timeout: int = 9) -> Any:
    return json.loads(_http_get(url, timeout=timeout))


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _clamp(v: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, v)), 1)


def _fmt_fbt(fbt: Any) -> str:
    s = str(int(fbt or 0)).zfill(6)
    return f"{s[:2]}:{s[2:4]}:{s[4:6]}" if len(s) == 6 else "--"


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


# ---------------------------------------------------------------------------
# 1. Full-Market Live A-Share Fetchers
# ---------------------------------------------------------------------------

def fetch_em_pools() -> dict[str, Any]:
    """Resolve latest trading date and fetch full-market ZT, ZB, DT, and QS pools."""
    today = datetime.now(CN_TZ).date()
    zt_data: dict[str, Any] = {}
    trade_date_str = ""

    for delta in range(0, 11):
        d = (today - timedelta(days=delta)).strftime("%Y%m%d")
        url = (
            "https://push2ex.eastmoney.com/getTopicZTPool?"
            f"ut=7eea3edcaed734bea9cbfc24409ed989&dpt=wz.ztzt&Pageindex=0&pagesize=200&sort=lbc:desc&date={d}"
        )
        try:
            resp = _get_json(url, timeout=8)
            data = resp.get("data") or {}
            pool = data.get("pool") or []
            if pool:
                zt_data = data
                trade_date_str = str(data.get("qdate") or d)
                break
        except Exception:
            continue

    if not trade_date_str:
        raise RuntimeError("No valid ZT pool found in last 10 days")

    def _pull(endpoint: str, pagesize: int, sort: str) -> list[dict[str, Any]]:
        u = (
            f"https://push2ex.eastmoney.com/{endpoint}?"
            f"ut=7eea3edcaed734bea9cbfc24409ed989&dpt=wz.ztzt&Pageindex=0&pagesize={pagesize}&sort={sort}&date={trade_date_str}"
        )
        try:
            d = _get_json(u, timeout=8).get("data") or {}
            return d.get("pool") or []
        except Exception:
            return []

    zb_pool = _pull("getTopicZBPool", 120, "fbt:asc")
    dt_pool = _pull("getTopicDTPool", 100, "fund:asc")
    qs_pool = _pull("getTopicQSPool", 300, "amount:desc")

    fmt_date = f"{trade_date_str[:4]}-{trade_date_str[4:6]}-{trade_date_str[6:8]}"
    return {
        "trade_date": fmt_date,
        "qdate": trade_date_str,
        "zt": zt_data.get("pool") or [],
        "zt_total": int(zt_data.get("tc") or len(zt_data.get("pool") or [])),
        "zb": zb_pool,
        "zb_total": len(zb_pool),
        "dt": dt_pool,
        "dt_total": len(dt_pool),
        "qs": qs_pool,
    }


def fetch_qq_boards() -> dict[str, list[dict[str, Any]]]:
    """Fetch full-market industry (hy2) & concept (gn) board rankings from Tencent."""
    def _rank(board_type: str, sort_type: str, count: int) -> list[dict[str, Any]]:
        url = (
            "https://proxy.finance.qq.com/cgi/cgi-bin/rank/pt/getRank?"
            f"_appver=11.17.0&board_type={board_type}&sort_type={sort_type}&direct=down&offset=0&count={count}"
        )
        data = _get_json(url, timeout=8).get("data") or {}
        out = []
        for b in data.get("rank_list") or []:
            zgb = str(b.get("zgb") or "0/1")
            try:
                up_n, tot_n = [int(x) for x in zgb.split("/")]
            except Exception:
                up_n, tot_n = 0, 1
            lzg = b.get("lzg") or {}
            out.append({
                "code": b.get("code", ""),
                "name": b.get("name", ""),
                "board_type": "行业" if board_type == "hy2" else "概念",
                "zdf": round(_f(b.get("zdf")), 2),
                "zdf_d5": round(_f(b.get("zdf_d5")), 2),
                "zdf_d20": round(_f(b.get("zdf_d20")), 2),
                "turnover_yi": round(_f(b.get("turnover")) / 1e4, 1),
                "ltsz_yi": round(_f(b.get("ltsz")), 1),
                "hsl": round(_f(b.get("hsl")), 2),
                "zljlr_yi": round(_f(b.get("zljlr")) / 1e4, 2),
                "zljlr_d5_yi": round(_f(b.get("zljlr_d5")) / 1e4, 2),
                "zljlr_d20_yi": round(_f(b.get("zljlr_d20")) / 1e4, 2),
                "zgb": zgb,
                "up_ratio": round(up_n / max(1, tot_n), 3),
                "stock_count": tot_n,
                "leader_name": lzg.get("name", ""),
                "leader_code": re.sub(r"^[a-z]{2}", "", str(lzg.get("code", ""))),
                "leader_pct": round(_f(lzg.get("zdf")), 2),
                "leader_price": round(_f(lzg.get("zxj")), 2),
            })
        return out

    hy_gain = _rank("hy2", "priceRatio", 30)
    hy_turn = _rank("hy2", "turnover", 20)
    gn_gain = _rank("gn", "priceRatio", 25)
    gn_turn = _rank("gn", "turnover", 15)
    return {
        "hy_gain": hy_gain,
        "hy_turn": hy_turn,
        "gn_gain": gn_gain,
        "gn_turn": gn_turn,
    }


def fetch_qq_top_turnover(count: int = 60) -> list[dict[str, Any]]:
    """Fetch top-turnover A-share stocks across the entire market for Zhongjun detection."""
    url = (
        "https://proxy.finance.qq.com/cgi/cgi-bin/rank/hs/getBoardRankList?"
        f"_appver=11.17.0&board_code=aStock&sort_type=turnover&direct=down&offset=0&count={count}"
    )
    data = _get_json(url, timeout=8).get("data") or {}
    out = []
    for s in data.get("rank_list") or []:
        raw_code = str(s.get("code", ""))
        clean_code = re.sub(r"^[a-z]{2}", "", raw_code)
        out.append({
            "symbol": raw_code,
            "code": clean_code,
            "name": s.get("name", ""),
            "price": round(_f(s.get("zxj")), 2),
            "pct": round(_f(s.get("zdf")), 2),
            "pct_d5": round(_f(s.get("zdf_d5")), 2),
            "pct_d20": round(_f(s.get("zdf_d20")), 2),
            "turnover_yi": round(_f(s.get("turnover")) / 1e4, 2),
            "ltsz_yi": round(_f(s.get("ltsz")), 1),
            "hsl": round(_f(s.get("hsl")), 2),
            "zljlr_yi": round(_f(s.get("zljlr")) / 1e4, 2),
        })
    return out


def fetch_tencent_indices() -> dict[str, dict[str, Any]]:
    codes = ["s_sh000001", "s_sz399001", "s_sz399006", "s_sh000688"]
    raw = _http_get("https://qt.gtimg.cn/q=" + ",".join(codes), encoding="gbk")
    quotes: dict[str, dict[str, Any]] = {}
    for line in raw.strip().splitlines():
        m = re.match(r'^v_(s_[a-z]{2}\d{6})="([^"]*)";?', line.strip())
        if not m:
            continue
        p = m.group(2).split("~")
        if len(p) >= 8:
            quotes[m.group(1)] = {
                "name": p[1],
                "price": round(_f(p[3]), 2),
                "pct": round(_f(p[5]), 2),
                "amount_wan": _f(p[7]),
            }
    return quotes


# ---------------------------------------------------------------------------
# 2. Automatic 5-Dimension Mainline Discovery Engine (Full Market, Zero Hardcoding)
# ---------------------------------------------------------------------------

def _board_matches_hybk(board_name: str, hybk: str) -> bool:
    if not board_name or not hybk:
        return False
    b = board_name.replace("Ⅱ", "").replace("Ⅰ", "").strip()
    h = hybk.replace("Ⅱ", "").replace("Ⅰ", "").strip()
    if b == h or h in b or b in h:
        return True
    # Prefix 2-char match for truncated EM hybk like "旅游及景" vs "旅游及景区", "汽车零部" vs "汽车零部件"
    return len(h) >= 2 and len(b) >= 2 and (b[:2] == h[:2] or b[:3] == h[:3])


def _count_news_heat(board_name: str, news_items: list[dict[str, Any]]) -> tuple[int, list[str]]:
    tokens = [board_name]
    b = board_name.replace("Ⅱ", "").replace("概念", "").strip()
    if len(b) >= 2:
        tokens.append(b[:2])
    # Map industry name to macro theme keywords too
    theme_map = [
        (["餐饮", "酒店", "旅游", "零售", "家电", "厨卫", "食品", "乳品", "白酒", "影视", "渔业", "文娱"], "大消费"),
        (["半导体", "芯片", "算力", "通信", "软件", "IT", "量子", "AI", "Manus", "光模块", "电子"], "AI算力与科技"),
        (["银行", "电力", "电网", "煤炭", "红利", "公用"], "高股息与红利"),
        (["医药", "医疗", "生物", "制药", "化学制药"], "医药与创新药"),
        (["汽车", "电机", "机器人", "通用设备", "专用设备"], "汽车与机器人"),
        (["黄金", "贵金属", "有色", "石油", "农化", "化工"], "大宗商品与能源"),
    ]
    theme_label = ""
    for kws, lbl in theme_map:
        if any(k in board_name for k in kws):
            theme_label = lbl
            break

    hits = []
    for n in news_items:
        txt = f"{n['title']} {n.get('summary', '')}"
        matched = any(t in txt for t in tokens if len(t) >= 2)
        if not matched and theme_label and theme_label in n.get("related_sectors", []):
            matched = True
        if matched and n["importance"] in ("S", "A"):
            hits.append(n["title"])
    return len(hits), hits[:2]


def discover_mainlines(
    boards: dict[str, list[dict[str, Any]]],
    pools: dict[str, Any],
    top_turnover: list[dict[str, Any]],
    news_items: list[dict[str, Any]],
    sh_pct: float,
    total_trillion: float,
) -> list[dict[str, Any]]:
    """Automatically score and classify active full-market sectors into True/Watch/Fake mainlines."""
    zt_list = pools.get("zt") or []
    zb_list = pools.get("zb") or []
    dt_list = pools.get("dt") or []

    # Merge unique candidate boards: prioritize hy2 (gainers + high-turnover) + top concept boards
    cand_map: dict[str, dict[str, Any]] = {}
    for src_key in ("hy_gain", "hy_turn", "gn_gain"):
        for b in boards.get(src_key, []):
            name = b["name"]
            # Skip ultra-tiny micro-concepts (< 5 stocks or < 12亿 turnover)
            if b["stock_count"] < 4 or b["turnover_yi"] < 12.0:
                continue
            if "ST" in name or "退市" in name or "昨日" in name or "连板" in name or "涨停" in name:
                continue
            if name not in cand_map:
                cand_map[name] = b

    total_market_yi = max(total_trillion * 10000.0, 8000.0)
    scored: list[dict[str, Any]] = []

    for name, b in cand_map.items():
        # Match ZT, ZB, DT stocks belonging to this sector
        sec_zt = [s for s in zt_list if _board_matches_hybk(name, s.get("hybk", ""))]
        sec_zb = [s for s in zb_list if _board_matches_hybk(name, s.get("hybk", ""))]
        sec_dt = [s for s in dt_list if _board_matches_hybk(name, s.get("hybk", ""))]

        zt_cnt = len(sec_zt)
        zb_cnt = len(sec_zb)
        dt_cnt = len(sec_dt)
        max_lbc = max((int(s.get("lbc") or 0) for s in sec_zt), default=0)
        max_ct = max((int((s.get("zttj") or {}).get("ct") or 0) for s in sec_zt), default=0)
        cross_cnt = sum(
            1 for s in sec_zt
            if int((s.get("zttj") or {}).get("days") or 0) > int((s.get("zttj") or {}).get("ct") or 0) >= 3
        )
        # Check if leader stock appears in ZT even if hybk name differs (for Concept boards)
        leader_in_zt = next((s for s in zt_list if s.get("c") == b["leader_code"]), None)
        if leader_in_zt and leader_in_zt not in sec_zt:
            sec_zt = [leader_in_zt] + sec_zt
            zt_cnt = len(sec_zt)
            max_lbc = max(max_lbc, int(leader_in_zt.get("lbc") or 0))
            max_ct = max(max_ct, int((leader_in_zt.get("zttj") or {}).get("ct") or 0))

        # Keep only boards that have real market relevance (high gain, high turnover, or >=2 limit-ups)
        if b["zdf"] < 1.2 and b["turnover_yi"] < 180 and zt_cnt < 2:
            continue

        zdf = b["zdf"]
        zdf5 = b["zdf_d5"]
        zdf20 = b["zdf_d20"]
        alpha = zdf - sh_pct
        turn_yi = b["turnover_yi"]
        turn_share = round(turn_yi / total_market_yi * 100.0, 2)
        up_ratio = b["up_ratio"]
        news_hits, sample_news = _count_news_heat(name, news_items)

        # ---- 5-Dimension Automatic Quantitative Scoring (0-100) ----
        # D1: 抗分歧修复力 (0-25): 5日持续性 + 20日趋势韧性 + 穿越反包 + 连板高度 - 跌停扣分
        d1 = 8.0
        d1 += max(-4.0, min(8.5, zdf5 * 0.65))
        d1 += max(-2.5, min(4.0, zdf20 * 0.22))
        d1 += min(4.5, max_lbc * 1.2)
        d1 += min(3.0, cross_cnt * 2.0)
        if sh_pct < 0 and zdf > 1.0:
            d1 += min(2.5, alpha * 0.6)
        d1 -= min(4.5, dt_cnt * 2.0 + max(0, zb_cnt - zt_cnt) * 1.0)
        d1 = _clamp(d1, 2.0, 25.0)

        # D2: 资金容量与中军共振 (0-25): 板块成交额 + 流通市值 + 主力净流
        d2 = 6.0
        if turn_yi >= 400:
            d2 += 15.0
        elif turn_yi >= 150:
            d2 += 12.5
        elif turn_yi >= 80:
            d2 += 10.5
        elif turn_yi >= 45:
            d2 += 8.0
        elif turn_yi >= 20:
            d2 += 5.5
        else:
            d2 += 2.5
        if b["zljlr_yi"] > 0:
            d2 += min(3.0, 1.2 + b["zljlr_yi"] * 0.15)
        if b["zljlr_d5_yi"] > 0:
            d2 += min(2.5, 1.0 + b["zljlr_d5_yi"] * 0.08)
        if b["ltsz_yi"] >= 1500:
            d2 += 1.5
        d2 = _clamp(d2, 3.0, 25.0)

        # D3: 梯队完整与高低切 (0-20): 涨停家数 + 涨股比 + 梯队分层
        d3 = 4.0
        d3 += min(7.5, zt_cnt * 2.4)
        d3 += min(7.0, up_ratio * 7.8)
        has_high = any(int(s.get("lbc") or 0) >= 3 or int((s.get("zttj") or {}).get("ct") or 0) >= 3 for s in sec_zt)
        has_low = any(int(s.get("lbc") or 0) in (1, 2) for s in sec_zt)
        if has_high and has_low:
            d3 += 3.0
        elif has_high or zt_cnt >= 2:
            d3 += 1.5
        d3 = _clamp(d3, 2.0, 20.0)

        # D4: 大盘共振与虹吸效应 (0-15): 超额涨幅 + 广度 + 成交占比
        d4 = 4.5
        d4 += max(-3.0, min(6.5, alpha * 1.4))
        d4 += min(2.5, turn_share * 0.9)
        if up_ratio >= 0.75:
            d4 += 2.0
        elif up_ratio >= 0.55:
            d4 += 1.0
        d4 = _clamp(d4, 1.5, 15.0)

        # D5: 逻辑天花板与催化热度 (0-15): 24h新闻催化密度 + 20日趋势资金认可
        d5 = 6.0
        d5 += min(5.5, news_hits * 0.9)
        d5 += max(-2.0, min(4.0, zdf20 * 0.25))
        d5 = _clamp(d5, 3.0, 15.0)

        total = round(d1 + d2 + d3 + d4 + d5, 1)

        # Hard-veto discipline rules
        hard_veto = None
        if total >= 75 and (d1 < 12.0 or (zdf5 < 2.0 and max_lbc < 2)):
            verdict, label = "WATCH_CANDIDATE", "潜在主线（待分歧验证）"
            hard_veto = "5日持续性或抗分歧修复尚未通过强分歧考验，防一日游脉冲"
        elif total >= 75 and d2 < 10.0:
            verdict, label = "WATCH_CANDIDATE", "小票题材（缺大容量中军）"
            hard_veto = "板块成交容量偏小，缺乏机构中军承接，谨防情绪退潮踩踏"
        elif total >= 75:
            verdict, label = "TRUE_MAINLINE", "确认真主线"
        elif total >= 58:
            verdict, label = "WATCH_CANDIDATE", "潜在主线 / 分歧观察"
        else:
            verdict, label = "FAKE_MAINLINE", "伪主线 / 轮动支线"

        # Stage label
        if zdf >= 2.0 and zdf5 >= 6.0 and up_ratio >= 0.7:
            stage = "主升加速 · 板块普涨"
        elif zdf >= 1.5 and zdf5 < 3.0:
            stage = "首日/低位启动 · 待次日验证"
        elif zdf <= -1.5 and turn_yi >= 200:
            stage = "大容量强分歧 · 观察次日反包"
        elif zdf > 0 and zdf5 > 3.0:
            stage = "震荡走强 · 换手上行"
        else:
            stage = "轮动分化 · 控仓观察"

        # Pick sector's top board height label
        sec_zt_sorted = sorted(
            sec_zt,
            key=lambda s: (int(s.get("lbc") or 0), int((s.get("zttj") or {}).get("ct") or 0), _f(s.get("fund"))),
            reverse=True,
        )
        if sec_zt_sorted:
            top_s = sec_zt_sorted[0]
            tj = top_s.get("zttj") or {}
            hb = f"{top_s['n']} {tj.get('days', 1)}天{tj.get('ct', 1)}板" if tj.get("days", 0) > 1 else f"{top_s['n']} 首板"
        else:
            hb = f"{b['leader_name']} ({b['leader_pct']:+.2f}%)" if b["leader_name"] else "无涨停"

        # Auto-build 4-role leaders for this sector
        core_obj = None
        catch_obj = None
        cross_obj = None
        for s in sec_zt_sorted:
            tj = s.get("zttj") or {}
            days, ct, lbc = int(tj.get("days") or 1), int(tj.get("ct") or 1), int(s.get("lbc") or 1)
            ref = {
                "name": s["n"],
                "code": s["c"],
                "price": round(_f(s.get("p")) / 1000.0, 2),
                "pct": round(_f(s.get("zdp")), 2),
                "turnover_yi": round(_f(s.get("amount")) / 1e8, 2),
                "tag": f"{lbc}连板 · {days}天{ct}板 · 首封{_fmt_fbt(s.get('fbt'))}",
            }
            if core_obj is None:
                core_obj = ref
            elif days > ct >= 3 and cross_obj is None:
                cross_obj = ref
            elif catch_obj is None:
                catch_obj = ref

        if core_obj is None and b["leader_name"]:
            core_obj = {
                "name": b["leader_name"],
                "code": b["leader_code"],
                "price": b["leader_price"],
                "pct": b["leader_pct"],
                "turnover_yi": 0,
                "tag": "当日板块领涨先锋",
            }
        # Find a high-turnover stock for Zhongjun
        sec_zj = None
        for s in top_turnover:
            # Match by leader code or ZT hybk or sector name similarity
            if s["code"] == b["leader_code"] or any(z.get("c") == s["code"] for z in sec_zt):
                sec_zj = {
                    "name": s["name"], "code": s["code"], "price": s["price"],
                    "pct": s["pct"], "turnover_yi": s["turnover_yi"],
                    "tag": f"全A成交前60 · 5日{s['pct_d5']:+.1f}%",
                }
                break
        if sec_zj is None:
            sec_zj = {
                "name": f"{name}板块容量",
                "code": b["code"],
                "price": 0,
                "pct": zdf,
                "turnover_yi": turn_yi,
                "tag": f"板块成交{turn_yi}亿 · 5日主力{b['zljlr_d5_yi']:+.1f}亿",
            }

        reason = (
            f"自动量化判定：当日涨幅 {zdf:+.2f}%（相对沪指 {alpha:+.2f}%），5日累计 {zdf5:+.2f}%、20日 {zdf20:+.2f}%；"
            f"板块成交 {turn_yi} 亿（占两市 {turn_share}%），上涨家数 {b['zgb']}，实盘涨停 {zt_cnt} 只"
            + (f"（含 {cross_cnt} 只跨日反包穿越活口）" if cross_cnt else "")
            + (f"；炸板 {zb_cnt} 只" if zb_cnt else "")
            + (f"；跌停 {dt_cnt} 只" if dt_cnt else "")
            + (f"。【硬否决：{hard_veto}】" if hard_veto else "。")
        )

        if verdict == "TRUE_MAINLINE":
            action = "围绕该主线核心龙头分歧换手与大容量中军回踩承接操作，严禁高潮一致追后排杂毛。"
            risk = "连续走强后短线获利盘累积，盯紧总龙头封单与板块涨股比，防一致转分歧。"
        elif verdict == "WATCH_CANDIDATE":
            action = "轻仓跟踪前排核心或中军承接，等待经历一次强分歧反包放量确认后再升格主线。"
            risk = "若次日缩量分化且无活口反包，容易退化为轮动支线，严守止损。"
        else:
            action = "按轮动支线/分歧回调方向处理，严禁重仓追高接力，手中持仓宜借脉冲逢高兑现。"
            risk = "持续性或资金容量不足，T+1 下追高次日极易缺乏溢价。"

        catalyst = (
            f"24h 关联 S/A 级催化 {news_hits} 条"
            + (f"（如：{sample_news[0][:44]}…）" if sample_news else "；当前以资金盘面趋势驱动为主。")
        )

        scored.append({
            "code": b["code"] or name,
            "name": f"{name}（{b['board_type']}）",
            "raw_name": name,
            "board_type": b["board_type"],
            "daily_change": zdf,
            "change_d5": zdf5,
            "change_d20": zdf20,
            "turnover_bn": turn_yi,
            "turnover_share": turn_share,
            "zgb": b["zgb"],
            "zljlr_yi": b["zljlr_yi"],
            "limit_up_count": zt_cnt,
            "broken_count": zb_cnt,
            "limit_down_count": dt_cnt,
            "max_board_height": hb,
            "anti_divergence_score": d1,
            "capital_capacity_score": d2,
            "echelon_rotation_score": d3,
            "index_resonance_score": d4,
            "logic_ceiling_score": d5,
            "total_score": total,
            "verdict": verdict,
            "verdict_label": label,
            "stage": stage,
            "leaders": {
                "core_dragon": core_obj,
                "catchup_dragon": catch_obj or {"name": "暂无明确低位补涨", "code": "--", "price": 0, "pct": 0, "turnover_yi": 0, "tag": "观察明日1进2竞价"},
                "zhongjun": sec_zj,
                "crossing_dragon": cross_obj or {"name": "暂无反包穿越活口", "code": "--", "price": 0, "pct": 0, "turnover_yi": 0, "tag": "需经历强分歧反包验证"},
            },
            "catalyst": catalyst,
            "verdict_reason": reason,
            "action_guide": action,
            "risk_warning": risk,
            "divergence_log": [
                {"date": "20日趋势", "event": f"近20个交易日累计涨跌 {zdf20:+.2f}%，主力净流 {b['zljlr_d20_yi']:+.1f} 亿"},
                {"date": "5日强度", "event": f"近5个交易日累计涨跌 {zdf5:+.2f}%，主力净流 {b['zljlr_d5_yi']:+.1f} 亿"},
                {"date": pools["trade_date"][5:], "event": f"当日 {zdf:+.2f}%，涨股比 {b['zgb']}，涨停 {zt_cnt} 只，炸板 {zb_cnt} 只，成交 {turn_yi} 亿"},
            ],
        })

    # Prioritize balanced view: top scored overall (mix of true/watch/fake)
    scored.sort(key=lambda x: x["total_score"], reverse=True)
    # Keep top 12 highest-score + 2 lowest/pullback high-turnover sectors if not already in top 12
    top12 = scored[:12]
    high_turn_pullbacks = [s for s in scored[12:] if s["turnover_bn"] >= 200][:2]
    return top12 + high_turn_pullbacks


# ---------------------------------------------------------------------------
# 3. Automatic 4-Role Dragon Stock Detection Engine (Zero Hardcoding)
# ---------------------------------------------------------------------------

def _fetch_stock_kline(code: str) -> tuple[str, list[Any]]:
    """Fetch last 60 daily forward-adjusted K-line bars (QQ Proxy primary + Sina fallback)."""
    mkt = "sh" if code.startswith(("6", "9")) else "sz"
    sym = f"{mkt}{code}"
    # Primary: Tencent proxy.finance.qq.com (high-availability CDN)
    url1 = f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={sym},day,,,60,qfq"
    try:
        j = _get_json(url1, timeout=6)
        node = (j.get("data") or {}).get(sym) or {}
        rows = node.get("qfqday") or node.get("day") or []
        if rows:
            return code, rows
    except Exception:
        pass
    # Fallback: Sina Finance daily K-line
    url2 = (
        "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        f"CN_MarketData.getKLineData?symbol={sym}&scale=240&ma=no&datalen=60"
    )
    try:
        arr = _get_json(url2, timeout=6)
        if isinstance(arr, list) and arr:
            rows = [
                [r.get("day", ""), r.get("open", 0), r.get("close", 0), r.get("high", 0), r.get("low", 0), r.get("volume", 0)]
                for r in arr
                if isinstance(r, dict)
            ]
            return code, rows
    except Exception:
        pass
    return code, []


def _analyze_multi_wave_kline(code: str, rows: list[Any]) -> dict[str, Any] | None:
    """Detect genuine 2-wave / 3-wave cycle-crossing structures on 50-day K-lines."""
    if len(rows) < 20:
        return None
    bars = []
    for i, r in enumerate(rows):
        if len(r) < 5:
            continue
        o, c, h, l = _f(r[1]), _f(r[2]), _f(r[3]), _f(r[4])
        pc = _f(rows[i - 1][2]) if i > 0 else o
        pct = (c / pc - 1.0) * 100.0 if pc > 0 else 0.0
        bars.append({"d": str(r[0]), "o": o, "c": c, "h": h, "l": l, "pct": pct})
    bars = bars[-50:]
    n = len(bars)
    if n < 20:
        return None

    is_20 = code.startswith(("300", "301", "688"))
    zt_th = 19.3 if is_20 else 9.5

    # Macro ZigZag: separate distinct waves only on genuine washouts (-12.5% or >=3d & -9.5%)
    pivots: list[tuple[str, int, float, str]] = []
    state: str | None = None
    low_i, low_p = 0, bars[0]["l"]
    high_i, high_p = 0, bars[0]["h"]
    for idx in range(1, n):
        b = bars[idx]
        if state is None:
            if b["h"] >= low_p * 1.18:
                pivots.append(("L", low_i, low_p, bars[low_i]["d"]))
                state = "up"
                high_i, high_p = idx, b["h"]
            elif b["l"] < low_p:
                low_i, low_p = idx, b["l"]
            if state is None and b["l"] <= high_p * 0.87:
                pivots.append(("H", high_i, high_p, bars[high_i]["d"]))
                state = "down"
                low_i, low_p = idx, b["l"]
            elif state is None and b["h"] > high_p:
                high_i, high_p = idx, b["h"]
        elif state == "up":
            if b["h"] >= high_p:
                high_i, high_p = idx, b["h"]
            else:
                dd = (b["l"] / high_p - 1.0) * 100.0
                if dd <= -12.5 or (dd <= -9.5 and (idx - high_i) >= 3):
                    pivots.append(("H", high_i, high_p, bars[high_i]["d"]))
                    state = "down"
                    low_i, low_p = idx, b["l"]
        elif state == "down":
            if b["l"] <= low_p:
                low_i, low_p = idx, b["l"]
            elif b["h"] >= low_p * 1.16:
                pivots.append(("L", low_i, low_p, bars[low_i]["d"]))
                state = "up"
                high_i, high_p = idx, b["h"]
    if state == "up":
        pivots.append(("H", high_i, high_p, bars[high_i]["d"]))
    elif state == "down":
        pivots.append(("L", low_i, low_p, bars[low_i]["d"]))

    raw_waves: list[dict[str, Any]] = []
    for k in range(len(pivots) - 1):
        if pivots[k][0] == "L" and pivots[k + 1][0] == "H":
            li, lp, ld = pivots[k][1], pivots[k][2], pivots[k][3]
            hi, hp, hd = pivots[k + 1][1], pivots[k + 1][2], pivots[k + 1][3]
            gain = (hp / lp - 1.0) * 100.0 if lp > 0 else 0.0
            zt_w = sum(1 for x in bars[li : hi + 1] if x["pct"] >= zt_th)
            if gain >= 19.0 and (zt_w >= 1 or gain >= 28.0):
                raw_waves.append({
                    "li": li, "hi": hi, "ld": ld, "hd": hd,
                    "lp": round(lp, 2), "hp": round(hp, 2),
                    "gain": round(gain, 1), "zt": zt_w,
                })

    # Merge micro intra-wave shakeouts (<=2 days gap & shallow dip)
    waves: list[dict[str, Any]] = []
    for w in raw_waves:
        if waves:
            prev = waves[-1]
            dip = (w["lp"] / prev["hp"] - 1.0) * 100.0
            gap = w["li"] - prev["hi"]
            if gap <= 2 and dip > -15.5:
                prev["hi"] = w["hi"]
                prev["hd"] = w["hd"]
                prev["hp"] = max(prev["hp"], w["hp"])
                prev["gain"] = round((prev["hp"] / prev["lp"] - 1.0) * 100.0, 1)
                prev["zt"] = sum(1 for x in bars[prev["li"] : prev["hi"] + 1] if x["pct"] >= zt_th)
                continue
        waves.append(w)

    zt_50 = sum(1 for x in bars if x["pct"] >= zt_th)
    last = bars[-1]
    max_h = max(x["h"] for x in bars)
    min_l = min(x["l"] for x in bars)
    total_amp = (max_h / min_l - 1.0) * 100.0 if min_l > 0 else 0.0
    from_high = (last["c"] / max_h - 1.0) * 100.0 if max_h > 0 else 0.0

    if len(waves) >= 2:
        last_w = waves[-1]
        prev_w = waves[-2]
        is_recent = (n - 1 - last_w["hi"]) <= 5
        broke_or_near = last_w["hp"] >= prev_w["hp"] * 0.96
        if is_recent and broke_or_near and from_high >= -18.5 and zt_50 >= 3 and total_amp >= 50.0:
            disp_waves = waves[-3:] if len(waves) > 3 else waves
            wave_path = " → ".join(
                f"{w['ld'][5:]}~{w['hd'][5:]}(+{w['gain']}%,{w['zt']}板)" for w in disp_waves
            )
            return {
                "wave_cnt": len(waves),
                "wave_label": "三波穿越" if len(waves) >= 3 else "二波穿越",
                "wave_path": wave_path,
                "zt_50": zt_50,
                "total_amp": round(total_amp, 1),
                "from_high": round(from_high, 1),
            }
    return None


def detect_four_dragons(
    pools: dict[str, Any],
    top_turnover: list[dict[str, Any]],
    sectors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Automatically classify live A-share stocks into 核心龙头 / 穿越龙 / 补涨龙 / 容量中军."""
    zt = pools.get("zt") or []
    zb = pools.get("zb") or []
    dt = pools.get("dt") or []
    qs = pools.get("qs") or []
    dragons: list[dict[str, Any]] = []
    used_codes: set[str] = set()

    if not zt:
        return dragons

    zt_sorted = sorted(
        zt,
        key=lambda s: (
            int(s.get("lbc") or 0),
            int((s.get("zttj") or {}).get("ct") or 0),
            -int(s.get("fbt") or 999999),
            _f(s.get("fund")),
        ),
        reverse=True,
    )
    max_lbc = max((int(s.get("lbc") or 1) for s in zt), default=1)

    def _make_zt_card(
        s: dict[str, Any],
        role: str,
        role_label: str,
        logic: str,
        strategy: str,
        risk: str,
        wave_label: str = "",
    ) -> dict[str, Any]:
        tj = s.get("zttj") or {}
        days, ct, lbc = int(tj.get("days") or 1), int(tj.get("ct") or 1), int(s.get("lbc") or 1)
        fbt = _fmt_fbt(s.get("fbt"))
        fund_yi = round(_f(s.get("fund")) / 1e8, 2)
        amt_yi = round(_f(s.get("amount")) / 1e8, 2)
        ltsz_yi = round(_f(s.get("ltsz")) / 1e8, 1)
        hs = round(_f(s.get("hs")), 1)
        board_tag = f"{lbc}连板 · {days}天{ct}板" if days > lbc else f"{lbc}连板 · 首封{fbt}"
        card = {
            "code": s["c"],
            "name": s["n"],
            "role": role,
            "role_label": role_label,
            "sector_name": s.get("hybk") or "热门题材",
            "board_tag": board_tag,
            "price": round(_f(s.get("p")) / 1000.0, 2),
            "pct": round(_f(s.get("zdp")), 2),
            "turnover_yi": amt_yi,
            "fund_yi": fund_yi,
            "ltsz_yi": ltsz_yi,
            "hs": hs,
            "fbt": fbt,
            "lbc": lbc,
            "days_ct": f"{days}天{ct}板",
            "logic": logic,
            "strategy": strategy,
            "risk": risk,
        }
        if wave_label:
            card["wave_label"] = wave_label
        return card

    # --- Role 1: 主线核心龙头 (Highest lbc >= 3, top 3-4 market space leaders) ---
    core_candidates = [s for s in zt_sorted if int(s.get("lbc") or 0) >= max(3, max_lbc - 2)][:4]
    if not core_candidates:
        core_candidates = zt_sorted[:3]
    for s in core_candidates:
        tj = s.get("zttj") or {}
        lbc, days, ct = int(s.get("lbc") or 1), int(tj.get("days") or 1), int(tj.get("ct") or 1)
        fbt = _fmt_fbt(s.get("fbt"))
        fund_yi = round(_f(s.get("fund")) / 1e8, 2)
        hs = round(_f(s.get("hs")), 1)
        is_top = lbc == max_lbc
        logic = (
            f"全市场{'最高身位总龙头' if is_top else '前排核心高标'}（{lbc}连板 / {days}天{ct}板），"
            f"所属【{s.get('hybk')}】，首封 {fbt}，收盘封单 {fund_yi} 亿，换手率 {hs}%。"
        )
        strategy = (
            "作为当日全市场与主线情绪总开关；一字缩量阶段不盲顶，重点观察首次爆量分歧换手承接，或作为锚定信号指导低位补涨。"
            if hs < 6.0 else
            "充分换手走出的前排高标，次日盯紧集合竞价承接与弱转强确认，严守跌破关键均线止损纪律。"
        )
        risk = "高位连板获利盘丰厚且临近异动监管区间，若次日放量滞涨断板易引发板块分歧。"
        dragons.append(_make_zt_card(s, "core_dragon", "主线核心龙头", logic, strategy, risk))
        used_codes.add(s["c"])

    # --- Role 2: 穿越龙 (v2.2: 50-Day K-Line Multi-Wave 2波/3波 Scanner + ZT反包 + QS新高) ---
    # Gather active market candidates across ZT, ZB, DT, QS for concurrent K-line wave scan
    wave_cands: dict[str, dict[str, Any]] = {}
    for src, pool in (("ZT", zt), ("ZB", zb), ("DT", dt), ("QS", qs)):
        for s in pool:
            code = str(s.get("c", ""))
            name = str(s.get("n", ""))
            if not code or code in used_codes or "ST" in name or code.startswith(("8", "4", "92")):
                continue
            amt_yi = _f(s.get("amount")) / 1e8
            tj = s.get("zttj") or {}
            ct = int(tj.get("ct") or 0)
            nh = int(s.get("nh") or 0)
            hs = _f(s.get("hs"))
            keep = (
                (src == "ZT" and (ct >= 2 or amt_yi >= 6.0))
                or (src == "ZB" and (ct >= 2 or amt_yi >= 6.0))
                or (src == "DT" and (amt_yi >= 10.0 or hs >= 14.0))
                or (src == "QS" and (ct >= 2 or (nh == 1 and amt_yi >= 10.0) or amt_yi >= 20.0))
            )
            if keep and code not in wave_cands:
                wave_cands[code] = {"src": src, "raw": s}

    kline_map: dict[str, list[Any]] = {}
    if wave_cands:
        with ThreadPoolExecutor(max_workers=6) as ex:
            kline_map = dict(ex.map(_fetch_stock_kline, list(wave_cands.keys())))

    multi_wave_hits: list[dict[str, Any]] = []
    for code, entry in wave_cands.items():
        s = entry["raw"]
        src = entry["src"]
        amt_yi = round(_f(s.get("amount")) / 1e8, 2)
        res = _analyze_multi_wave_kline(code, kline_map.get(code, []))
        if not res:
            continue
        # For non-ZT/ZB pullback stocks in QS, require solid liquidity (>= 8亿)
        if src == "QS" and amt_yi < 8.0:
            continue
        if src == "ZT" and amt_yi < 4.5:
            continue
        multi_wave_hits.append({"code": code, "src": src, "raw": s, "wave": res, "amt_yi": amt_yi})

    # Sort: 3-wave before 2-wave, active bullish/ZT/ZB slightly ahead of DT, then turnover
    def _wave_sort_key(item: dict[str, Any]) -> tuple[int, int, float]:
        w_tier = 3 if item["wave"]["wave_cnt"] >= 3 else 2
        src_rank = {"ZT": 4, "ZB": 3, "QS": 2, "DT": 1}.get(item["src"], 0)
        zdp = _f(item["raw"].get("zdp"))
        return (w_tier, 1 if zdp > -5.0 else 0, item["amt_yi"] + src_rank * 4.0)

    multi_wave_hits.sort(key=_wave_sort_key, reverse=True)

    cross_cards: list[dict[str, Any]] = []
    for item in multi_wave_hits[:14]:
        s = item["raw"]
        src = item["src"]
        w = item["wave"]
        amt_yi = item["amt_yi"]
        ltsz_yi = round(_f(s.get("ltsz")) / 1e8, 1)
        hs = round(_f(s.get("hs")), 1)
        zdp = round(_f(s.get("zdp")), 2)
        price = round(_f(s.get("p")) / 1000.0, 2)
        hy = s.get("hybk") or "热门主线"
        w_lbl = w["wave_label"]
        w_path = w["wave_path"]

        if src == "ZT":
            lbc = int(s.get("lbc") or 1)
            fbt = _fmt_fbt(s.get("fbt"))
            fund_yi = round(_f(s.get("fund")) / 1e8, 2)
            state_txt = "涨停加速新高"
            board_tag = f"{lbc}连板 · 50日{w['zt_50']}板"
            logic = (
                f"【{w_lbl}龙 · {state_txt}】近50日累计 {w['zt_50']} 个涨停（波段轨迹：{w_path}），"
                f"经历多轮分歧深洗不死并于今日强势封板（封单 {fund_yi} 亿、换手 {hs}%），所属【{hy}】。"
            )
            strategy = "多波穿越强活口，次日盯紧早盘分歧换手承接或回踩5日线低吸机会，避免无量缩量顶一字。"
            risk = "多波主升累计涨幅大，若次日大幅高开无承接须防获利盘集中兑现。"
            card = _make_zt_card(s, "crossing_dragon", "穿越龙", logic, strategy, risk, wave_label=w_lbl)
            card["board_tag"] = board_tag
        elif src == "DT" or zdp <= -8.0:
            state_txt = "高位巨量分歧/反核观察"
            board_tag = f"高位分歧 · 50日{w['zt_50']}板"
            logic = (
                f"【{w_lbl}龙 · {state_txt}】前期超高辨识度跨周期老妖（近50日 {w['zt_50']} 板，波段轨迹：{w_path}），"
                f"当日高位成交 {amt_yi} 亿、换手 {hs}% 后跳水大跌 {zdp:+.2f}%，所属【{hy}】。首次强分歧需观察能否反核。"
            )
            strategy = "严禁跌停板盲目接飞刀！次日盯紧集合竞价是否超预期反核翻红；若继续低开闷杀则确认周期见顶退潮。"
            risk = "高位天量分歧波动剧烈，若反核失败极易触发连续补跌 A 杀，切忌死扛。"
            card = {
                "code": s["c"], "name": s["n"], "role": "crossing_dragon", "role_label": "穿越龙",
                "wave_label": w_lbl, "sector_name": hy, "board_tag": board_tag,
                "price": price, "pct": zdp, "turnover_yi": amt_yi, "fund_yi": 0.0,
                "ltsz_yi": ltsz_yi, "hs": hs, "fbt": "--", "lbc": 0,
                "days_ct": f"50日{w['zt_50']}板", "logic": logic, "strategy": strategy, "risk": risk,
            }
        elif src == "ZB":
            state_txt = "炸板大换手"
            board_tag = f"炸板换手 · 50日{w['zt_50']}板"
            logic = (
                f"【{w_lbl}龙 · {state_txt}】近50日斩获 {w['zt_50']} 个涨停（波段轨迹：{w_path}），"
                f"当日盘中冲板炸板后仍逆势收涨 {zdp:+.2f}%、成交 {amt_yi} 亿、换手 {hs}%，所属【{hy}】，距高点仅 {w['from_high']:+.1f}%。"
            )
            strategy = "炸板大换手属于典型分歧洗盘节点：次日若高开/平开快速弱转强反包则延续趋势，低开破5日线则观望。"
            risk = "炸板留上影线代表高位分歧加大，若次日资金不肯回流反包需谨防冲高回落。"
            card = {
                "code": s["c"], "name": s["n"], "role": "crossing_dragon", "role_label": "穿越龙",
                "wave_label": w_lbl, "sector_name": hy, "board_tag": board_tag,
                "price": price, "pct": zdp, "turnover_yi": amt_yi, "fund_yi": 0.0,
                "ltsz_yi": ltsz_yi, "hs": hs, "fbt": _fmt_fbt(s.get("fbt")), "lbc": 0,
                "days_ct": f"50日{w['zt_50']}板", "logic": logic, "strategy": strategy, "risk": risk,
            }
        elif zdp >= 0:
            state_txt = "趋势新高走强" if int(s.get("nh") or 0) == 1 or w["from_high"] >= -3.5 else "趋势换手承接"
            board_tag = f"{state_txt} · 50日{w['zt_50']}板"
            logic = (
                f"【{w_lbl}龙 · {state_txt}】近50日累计 {w['zt_50']} 板（波段轨迹：{w_path}），"
                f"虽未封板但在分歧盘面下逆势收涨 {zdp:+.2f}%，成交 {amt_yi} 亿、换手 {hs}%，距高点 {w['from_high']:+.1f}%，所属【{hy}】。"
            )
            strategy = "趋势多波穿越龙无需追高打板，适合依托5日/10日均线分歧低吸博弈主升延续，破位止损。"
            risk = "多波趋势末端若出现放量滞涨或跌破5日均线，须果断兑现利润。"
            card = {
                "code": s["c"], "name": s["n"], "role": "crossing_dragon", "role_label": "穿越龙",
                "wave_label": w_lbl, "sector_name": hy, "board_tag": board_tag,
                "price": price, "pct": zdp, "turnover_yi": amt_yi, "fund_yi": 0.0,
                "ltsz_yi": ltsz_yi, "hs": hs, "fbt": "--", "lbc": 0,
                "days_ct": f"50日{w['zt_50']}板", "logic": logic, "strategy": strategy, "risk": risk,
            }
        else:
            state_txt = "分歧回踩观察"
            board_tag = f"回踩分歧 · 50日{w['zt_50']}板"
            logic = (
                f"【{w_lbl}龙 · {state_txt}】近50日累计 {w['zt_50']} 板（波段轨迹：{w_path}），"
                f"当日随大盘分歧回调 {zdp:+.2f}%（成交 {amt_yi} 亿、换手 {hs}%，距高点 {w['from_high']:+.1f}%），所属【{hy}】，仍处于多波强势区间。"
            )
            strategy = "多波老龙回踩阶段不急于左侧抄底，观察次日在5日/10日线缩量止跌并出现放量反包信号时再出手。"
            risk = "若次日继续放量破位收阴，则意味着本轮多波趋势正式结束，严守纪律。"
            card = {
                "code": s["c"], "name": s["n"], "role": "crossing_dragon", "role_label": "穿越龙",
                "wave_label": w_lbl, "sector_name": hy, "board_tag": board_tag,
                "price": price, "pct": zdp, "turnover_yi": amt_yi, "fund_yi": 0.0,
                "ltsz_yi": ltsz_yi, "hs": hs, "fbt": "--", "lbc": 0,
                "days_ct": f"50日{w['zt_50']}板", "logic": logic, "strategy": strategy, "risk": risk,
            }

        cross_cards.append(card)
        used_codes.add(s["c"])

    # Supplement 2B: ZT high-frequency crossing dragons not split by -12.5% dip (e.g. 好当家 22天11板)
    cross_zt_extra = [
        s for s in zt
        if s["c"] not in used_codes
        and int((s.get("zttj") or {}).get("days") or 0) > int((s.get("zttj") or {}).get("ct") or 0) >= 3
    ]
    cross_zt_extra.sort(
        key=lambda s: (int((s.get("zttj") or {}).get("ct") or 0), _f(s.get("amount"))),
        reverse=True,
    )
    for s in cross_zt_extra[:3]:
        tj = s.get("zttj") or {}
        days, ct = int(tj.get("days") or 1), int(tj.get("ct") or 1)
        amt_yi = round(_f(s.get("amount")) / 1e8, 2)
        fund_yi = round(_f(s.get("fund")) / 1e8, 2)
        logic = (
            f"【涨停反包穿越龙】{days}天内高频斩获 {ct} 个涨停（经历分歧断板不死、今日再度反包涨停），"
            f"所属【{s.get('hybk')}】，成交 {amt_yi} 亿、封单 {fund_yi} 亿，具备极强跨周期资金记忆。"
        )
        strategy = "穿越龙进退较一字板从容，适合在次日分歧回踩均线或早盘弱转强承接时低吸博弈换手晋级。"
        risk = "跨周期累涨幅已高，若次日无量大幅高开谨防获利盘集中兑现。"
        cross_cards.append(_make_zt_card(s, "crossing_dragon", "穿越龙", logic, strategy, risk, wave_label="反包穿越"))
        used_codes.add(s["c"])

    # Supplement 2C: QS 60-day new-high strong crossing dragons (e.g. 电科网安 10天6板)
    cross_qs_extra = [
        s for s in qs
        if s["c"] not in used_codes
        and int(s.get("nh") or 0) == 1
        and 1.5 <= _f(s.get("zdp")) < 9.5
        and (_f(s.get("amount")) / 1e8) >= 18.0
        and int((s.get("zttj") or {}).get("ct") or 0) >= 3
    ]
    cross_qs_extra.sort(
        key=lambda s: (int((s.get("zttj") or {}).get("ct") or 0) * 15.0 + _f(s.get("amount")) / 1e8),
        reverse=True,
    )
    for s in cross_qs_extra[:2]:
        tj = s.get("zttj") or {}
        days, ct = int(tj.get("days") or 0), int(tj.get("ct") or 0)
        amt_yi = round(_f(s.get("amount")) / 1e8, 2)
        ltsz_yi = round(_f(s.get("ltsz")) / 1e8, 1)
        hs = round(_f(s.get("hs")), 1)
        zdp = round(_f(s.get("zdp")), 2)
        ct_tag = f"{days}天{ct}板 · 创60日新高"
        logic = (
            f"【趋势新高穿越龙】近期 {days}天{ct}板 且在大盘回调日逆势收涨 {zdp:+.2f}% 创60日新高，"
            f"所属【{s.get('hybk')}】，单日成交 {amt_yi} 亿、换手 {hs}%，属于大资金换手走出的趋势穿越活口。"
        )
        strategy = "趋势穿越龙无需打板追高，重点观察盘中回踩5日线/分时均线的低吸承接，跌破前一日低点止损。"
        risk = "高位大换手分歧加剧，若次日放量滞涨或跌破关键均线须果断止盈。"
        cross_cards.append({
            "code": s["c"], "name": s["n"], "role": "crossing_dragon", "role_label": "穿越龙",
            "wave_label": "趋势穿越", "sector_name": s.get("hybk") or "强势趋势", "board_tag": ct_tag,
            "price": round(_f(s.get("p")) / 1000.0, 2), "pct": zdp, "turnover_yi": amt_yi,
            "fund_yi": 0.0, "ltsz_yi": ltsz_yi, "hs": hs, "fbt": "--", "lbc": 0,
            "days_ct": ct_tag, "logic": logic, "strategy": strategy, "risk": risk,
        })
        used_codes.add(s["c"])

    dragons.extend(cross_cards[:18])

    # --- Role 3: 补涨龙 (Auto-detected: 2 <= lbc < max_lbc, early sealing / strong seal fund) ---
    catch_candidates = [
        s for s in zt
        if s["c"] not in used_codes and 2 <= int(s.get("lbc") or 0) < max(max_lbc, 3)
    ]
    catch_candidates.sort(
        key=lambda s: (int(s.get("lbc") or 0), -int(s.get("fbt") or 999999), _f(s.get("fund"))),
        reverse=True,
    )
    # Fallback: if market is at ice-point with few 2-boards, include strongest early 20CM / high-fund 1-boards
    if len(catch_candidates) < 4:
        first_boards = [
            s for s in zt
            if s["c"] not in used_codes and int(s.get("lbc") or 0) == 1
        ]
        first_boards.sort(key=lambda s: (_f(s.get("fund")), -int(s.get("fbt") or 999999)), reverse=True)
        catch_candidates.extend(first_boards[: 6 - len(catch_candidates)])

    for s in catch_candidates[:6]:
        lbc = int(s.get("lbc") or 1)
        fbt = _fmt_fbt(s.get("fbt"))
        fund_yi = round(_f(s.get("fund")) / 1e8, 2)
        amt_yi = round(_f(s.get("amount")) / 1e8, 2)
        logic = (
            f"低位身位补涨先锋（{lbc}连板，低于总龙头身位），所属【{s.get('hybk')}】，"
            f"首封 {fbt}、封单 {fund_yi} 亿、成交 {amt_yi} 亿，承接高位龙头买不到时的高低切资金。"
        )
        strategy = "只在总龙头继续强势期间做同身位 PK 最强的一只，快进快出不格局；总龙头一旦走弱需优先兑现。"
        risk = "中低位同身位淘汰赛残酷，一旦总龙头断板，补涨股容错率低于总龙头。"
        dragons.append(_make_zt_card(s, "catchup_dragon", "补涨龙", logic, strategy, risk))
        used_codes.add(s["c"])

    # --- Role 4: 容量中军 (Auto-detected from Full-Market Top-60 Turnover: ltsz >= 150亿, turnover >= 30亿) ---
    zj_pool = [
        s for s in top_turnover
        if s["code"] not in used_codes
        and s["ltsz_yi"] >= 150.0
        and s["turnover_yi"] >= 30.0
        and s["pct"] > -4.0
    ]
    # Rank by blended institutional strength: positive daily return + 5d momentum + liquidity
    zj_pool.sort(
        key=lambda s: (
            (18.0 if s["pct"] > 0 else 0.0)
            + min(20.0, s["turnover_yi"] * 0.12)
            + max(-8.0, min(12.0, s["pct"] * 2.5))
            + max(-5.0, min(10.0, s["pct_d5"] * 0.6))
        ),
        reverse=True,
    )
    for s in zj_pool[:8]:
        is_red = s["pct"] > 0
        tag = f"{'逆势领涨中军' if is_red else '百亿分歧中军'} · 5日{s['pct_d5']:+.1f}%"
        logic = (
            f"全A成交额榜前60自动筛选大容量中军：单日成交 {s['turnover_yi']} 亿、流通市值 {s['ltsz_yi']} 亿，"
            f"当日 {s['pct']:+.2f}%、5日 {s['pct_d5']:+.2f}%、20日 {s['pct_d20']:+.2f}%，主力净流 {s['zljlr_yi']:+.2f} 亿。"
        )
        strategy = (
            "大资金主战场，流动性充足且容错高于小票连板；适合沿5日/10日均线分歧低吸趋势持有。"
            if is_red else
            "百亿成交中军正处分歧换手阶段，等待放量企稳转强确认后再做右侧承接。"
        )
        risk = "权重体量大、短线连板爆发力不如小盘龙头；若大盘持续缩量需防趋势破位。"
        dragons.append({
            "code": s["code"],
            "name": s["name"],
            "role": "zhongjun",
            "role_label": "容量中军",
            "sector_name": "全A成交前60核心",
            "board_tag": tag,
            "price": s["price"],
            "pct": s["pct"],
            "turnover_yi": s["turnover_yi"],
            "fund_yi": 0.0,
            "ltsz_yi": s["ltsz_yi"],
            "hs": s["hsl"],
            "fbt": "--",
            "lbc": 0,
            "days_ct": f"20日{s['pct_d20']:+.1f}%",
            "logic": logic,
            "strategy": strategy,
            "risk": risk,
        })
        used_codes.add(s["code"])

    return dragons


# ---------------------------------------------------------------------------
# 4. Domestic & Overseas News Fetchers
# ---------------------------------------------------------------------------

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

    if any(w in text for w in ["大消费", "食品饮料", "零售", "西安饮食", "茅台", "扩大内需", "旅游", "家电"]):
        fb, note = "CONFIRMED", "结合今日全市场涨停池与板块涨幅榜，消费方向处于强势共振，关注核心承接"
    elif any(w in text for w in ["算力", "芯片", "科创50", "DeepSeek", "OpenAI", "Anthropic", "Nvidia", "量子"]):
        fb, note = "DIVERGENCE", "科技算力线资金容量最大但分化剧烈，以次日百亿中军与前排活口是否放量反包为准"
    elif any(_kw_match(w, text, lower) for w in ["加息", "退市", "暴跌", "利空", "关税", "tariff", "hike", "hawkish"]):
        fb, note = "FADE_RISK", "宏观偏鹰或风险事件催化，警惕承压方向低开惯性下杀"
    elif importance == "S":
        fb, note = "WATCHING", "大级别明牌催化，盯紧次日集合竞价与开盘30分钟资金承接力度"
    else:
        fb, note = "WATCHING", "常规资讯，以次日板块量能与涨停池真实反馈为准，切勿凭消息盲追"

    return {**item, "importance": importance, "related_sectors": sectors[:3], "tape_feedback": fb, "tape_note": note}


def fetch_wscn(channel: str, label: str, region: str, limit: int = 18) -> list[dict[str, Any]]:
    data = _get_json(f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel={channel}&limit={limit}")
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
            "title": title, "summary": body[:220] if body and body != title else "",
            "source": label, "region": region, "url": uri, "published_at": _ts_cn(it.get("display_time")),
        })
    return out


def fetch_sina(limit: int = 16) -> list[dict[str, Any]]:
    data = _get_json(f"https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2516&k=&num={limit}&page=1")
    out = []
    for it in data.get("result", {}).get("data", []) or []:
        title = _clean(it.get("title") or "")
        if len(title) < 6:
            continue
        media = _clean(it.get("media_name") or "新浪财经")
        out.append({
            "title": title, "summary": _clean(it.get("intro") or it.get("summary") or "")[:220],
            "source": f"新浪财经·{media}" if media and media != "新浪财经" else "新浪财经",
            "region": "domestic", "url": it.get("url") or it.get("wapurl") or "",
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
            "title": title, "summary": _clean(item.findtext("description") or "")[:230],
            "source": label, "region": region, "url": (item.findtext("link") or "").strip(),
            "published_at": _rss_cn(item.findtext("pubDate")),
        })
    return out


# ---------------------------------------------------------------------------
# 5. Market Sentiment Cycle & Orchestrator
# ---------------------------------------------------------------------------

def compute_cycle(
    zt_count: int,
    broken_rate: float,
    dt_count: int,
    max_lbc: int,
    total_trillion: float,
    true_mainline_cnt: int,
) -> dict[str, Any]:
    if zt_count >= 80 and broken_rate <= 25 and dt_count <= 8 and true_mainline_cnt >= 1 and total_trillion >= 1.4:
        return {
            "phase": "主升期",
            "badge": "高容错 · 聚焦主线",
            "max_position_pct": 75,
            "tip": f"全市场涨停 {zt_count} 家、炸板率仅 {broken_rate}%，赚钱效应强劲。可围绕真主线核心龙头分歧换手与中军趋势积极操作。",
        }
    if zt_count >= 45 and broken_rate <= 32 and dt_count <= 15 and true_mainline_cnt >= 1:
        return {
            "phase": "分歧震荡期（聚焦主线）",
            "badge": "结构行情 · 买分歧卖一致",
            "max_position_pct": 55,
            "tip": f"全市场涨停 {zt_count} 家、炸板率 {broken_rate}%、跌停 {dt_count} 家，高标存在分化。坚持买主线强分歧承接与穿越活口，不追支线脉冲。",
        }
    if true_mainline_cnt == 0 and zt_count >= 35 and dt_count <= 15:
        return {
            "phase": "无主线混沌期",
            "badge": "电风扇轮动 · 控仓防守",
            "max_position_pct": 30,
            "tip": f"当前缺少抗分歧真主线（涨停 {zt_count} 家分散在多分支），电风扇轮动极易两头挨打。降仓位，宁可错过也不强行重仓。",
        }
    if broken_rate > 36 or dt_count >= 18 or (zt_count < 35 and max_lbc <= 3):
        return {
            "phase": "退潮期 / 冰点临近",
            "badge": "低容错 · 空仓观望",
            "max_position_pct": 15,
            "tip": f"炸板率 {broken_rate}%、跌停 {dt_count} 家，高位亏钱效应扩散。短线第一铁律是管住手，空仓等待情绪冰点后的新周期穿越龙。",
        }
    return {
        "phase": "启动试错期",
        "badge": "轻仓试错 · 等分歧确认",
        "max_position_pct": 45,
        "tip": f"全市场涨停 {zt_count} 家、最高 {max_lbc} 连板，新周期正在发酵。轻仓试错前排核心与早期穿越活口，严守次日纠错止损。",
    }


def format_zt_ladder(pools: dict[str, Any]) -> dict[str, Any]:
    """Serialize compact real full-market ZT / ZB / DT pools for frontend raw inspection."""
    zt_clean = []
    for s in sorted(
        pools.get("zt") or [],
        key=lambda x: (int(x.get("lbc") or 0), int((x.get("zttj") or {}).get("ct") or 0), -int(x.get("fbt") or 999999)),
        reverse=True,
    ):
        tj = s.get("zttj") or {}
        zt_clean.append({
            "code": s["c"],
            "name": s["n"],
            "price": round(_f(s.get("p")) / 1000.0, 2),
            "pct": round(_f(s.get("zdp")), 2),
            "lbc": int(s.get("lbc") or 1),
            "days": int(tj.get("days") or 1),
            "ct": int(tj.get("ct") or 1),
            "hybk": s.get("hybk") or "--",
            "amount_yi": round(_f(s.get("amount")) / 1e8, 2),
            "fund_yi": round(_f(s.get("fund")) / 1e8, 2),
            "hs": round(_f(s.get("hs")), 1),
            "fbt": _fmt_fbt(s.get("fbt")),
            "zbc": int(s.get("zbc") or 0),
        })

    zb_clean = [
        {
            "code": s["c"], "name": s["n"], "price": round(_f(s.get("p")) / 1000.0, 2),
            "pct": round(_f(s.get("zdp")), 2), "hybk": s.get("hybk") or "--",
            "amount_yi": round(_f(s.get("amount")) / 1e8, 2), "zbc": int(s.get("zbc") or 1),
            "fbt": _fmt_fbt(s.get("fbt")),
        }
        for s in (pools.get("zb") or [])[:30]
    ]

    dt_clean = [
        {
            "code": s["c"], "name": s["n"], "price": round(_f(s.get("p")) / 1000.0, 2),
            "pct": round(_f(s.get("zdp")), 2), "hybk": s.get("hybk") or "--",
            "amount_yi": round(_f(s.get("amount")) / 1e8, 2), "days": int(s.get("days") or 1),
        }
        for s in (pools.get("dt") or [])[:30]
    ]

    return {"zt": zt_clean, "zb": zb_clean, "dt": dt_clean}


def main() -> None:
    now_cst = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S CST")
    prev_history: list[dict[str, Any]] = []
    if OUT_PATH.exists():
        try:
            old = json.loads(OUT_PATH.read_text(encoding="utf-8"))
            if isinstance(old.get("update_history"), list):
                prev_history = old["update_history"]
        except Exception:
            pass

    source_stats: dict[str, Any] = {}

    # 1. Fetch Live Full-Market A-Share Pools, Sector Rankings, Top Turnover, Indices
    pools: dict[str, Any] = {"trade_date": datetime.now(CN_TZ).strftime("%Y-%m-%d"), "zt": [], "zt_total": 0, "zb": [], "zb_total": 0, "dt": [], "dt_total": 0, "qs": []}
    try:
        pools = fetch_em_pools()
        source_stats["全市场涨停/炸板/跌停池"] = {
            "ok": True,
            "count": pools["zt_total"] + pools["zb_total"] + pools["dt_total"],
            "region": "domestic",
        }
    except Exception as exc:
        source_stats["全市场涨停/炸板/跌停池"] = {"ok": False, "count": 0, "region": "domestic", "error": str(exc)[:100]}

    boards: dict[str, list[dict[str, Any]]] = {"hy_gain": [], "hy_turn": [], "gn_gain": [], "gn_turn": []}
    try:
        boards = fetch_qq_boards()
        source_stats["全市场行业与概念涨幅榜"] = {
            "ok": True,
            "count": len(boards["hy_gain"]) + len(boards["gn_gain"]),
            "region": "domestic",
        }
    except Exception as exc:
        source_stats["全市场行业与概念涨幅榜"] = {"ok": False, "count": 0, "region": "domestic", "error": str(exc)[:100]}

    top_turnover: list[dict[str, Any]] = []
    try:
        top_turnover = fetch_qq_top_turnover(60)
        source_stats["全A成交额百亿中军榜"] = {"ok": True, "count": len(top_turnover), "region": "domestic"}
    except Exception as exc:
        source_stats["全A成交额百亿中军榜"] = {"ok": False, "count": 0, "region": "domestic", "error": str(exc)[:100]}

    indices: dict[str, dict[str, Any]] = {}
    try:
        indices = fetch_tencent_indices()
        source_stats["腾讯A股实时指数"] = {"ok": True, "count": len(indices), "region": "domestic"}
    except Exception as exc:
        source_stats["腾讯A股实时指数"] = {"ok": False, "count": 0, "region": "domestic", "error": str(exc)[:100]}

    # 2. Fetch Domestic & Overseas Financial News
    all_raw: list[dict[str, Any]] = []
    news_sources = [
        ("华尔街见闻·A股", "domestic", lambda: fetch_wscn("a-stock-channel", "华尔街见闻·A股", "domestic", 18)),
        ("华尔街见闻·科技", "domestic", lambda: fetch_wscn("tech-channel", "华尔街见闻·科技", "domestic", 12)),
        ("新浪财经滚动", "domestic", lambda: fetch_sina(16)),
        ("华尔街见闻·全球", "overseas", lambda: fetch_wscn("global-channel", "华尔街见闻·全球", "overseas", 16)),
        ("CNBC Markets", "overseas", lambda: fetch_rss("https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", "CNBC Markets", "overseas", 12)),
        ("WSJ Markets", "overseas", lambda: fetch_rss("https://feeds.content.dowjones.io/public/rss/RSSMarketsMain", "WSJ Markets", "overseas", 12)),
        ("BBC Business", "overseas", lambda: fetch_rss("https://feeds.bbci.co.uk/news/business/rss.xml", "BBC Business", "overseas", 10)),
        ("Investing.com", "overseas", lambda: fetch_rss("https://www.investing.com/rss/news_25.rss", "Investing.com", "overseas", 10)),
    ]
    for label, region, fn in news_sources:
        try:
            batch = fn()
            source_stats[label] = {"ok": True, "count": len(batch), "region": region}
            all_raw.extend(batch)
        except Exception as exc:
            source_stats[label] = {"ok": False, "count": 0, "region": region, "error": str(exc)[:100]}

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

    # 3. Compute Market Snapshot, Auto-Discovered Mainlines & 4-Role Dragons
    sh = indices.get("s_sh000001", {"price": 0.0, "pct": 0.0, "amount_wan": 85000000})
    sz = indices.get("s_sz399001", {"price": 0.0, "pct": 0.0, "amount_wan": 85000000})
    cyb = indices.get("s_sz399006", {"price": 0.0, "pct": 0.0})
    kc50 = indices.get("s_sh000688", {"price": 0.0, "pct": 0.0})
    total_trillion = round((sh.get("amount_wan", 0) + sz.get("amount_wan", 0)) / 1e8, 2)

    zt_cnt = pools["zt_total"]
    zb_cnt = pools["zb_total"]
    dt_cnt = pools["dt_total"]
    broken_rate = round(zb_cnt / max(1, zt_cnt + zb_cnt) * 100.0, 1)

    zt_list = pools.get("zt") or []
    zt_top = sorted(zt_list, key=lambda x: (int(x.get("lbc") or 0), int((x.get("zttj") or {}).get("ct") or 0)), reverse=True)
    if zt_top:
        t0 = zt_top[0]
        tj0 = t0.get("zttj") or {}
        max_lbc = int(t0.get("lbc") or 1)
        highest_board = f"{t0['n']} {max_lbc}连板({tj0.get('days', max_lbc)}天{tj0.get('ct', max_lbc)}板)"
    else:
        max_lbc = 0
        highest_board = "--"

    sectors = discover_mainlines(boards, pools, top_turnover, news_items, sh["pct"], total_trillion)
    dragon_stocks = detect_four_dragons(pools, top_turnover, sectors)
    true_cnt = sum(1 for s in sectors if s["verdict"] == "TRUE_MAINLINE")
    cycle = compute_cycle(zt_cnt, broken_rate, dt_cnt, max_lbc, total_trillion, true_cnt)

    ok_cnt = sum(1 for v in source_stats.values() if v.get("ok"))
    top_sec = sectors[0]["raw_name"] if sectors else "--"
    s_cnt = sum(1 for n in news_items if n["importance"] == "S")
    history_entry = {
        "time_cst": now_cst,
        "trade_date": pools["trade_date"],
        "sources_ok": f"{ok_cnt}/{len(source_stats)}",
        "zt_zb_dt": f"{zt_cnt}涨停 / {zb_cnt}炸 / {dt_cnt}跌停",
        "news_count": len(news_items[:120]),
        "s_news_count": s_cnt,
        "turnover_trillion": total_trillion,
        "top_mainline": f"{top_sec} ({sectors[0]['total_score']}分)" if sectors else "--",
        "cycle_phase": cycle["phase"],
    }
    update_history = ([history_entry] + prev_history)[:16]

    payload = {
        "updated_at_cst": now_cst,
        "trade_date": pools["trade_date"],
        "snapshot": {
            "sh_index": sh["price"], "sh_change": sh["pct"],
            "sz_index": sz["price"], "sz_change": sz["pct"],
            "cyb_index": cyb["price"], "cyb_change": cyb["pct"],
            "kc50_index": kc50["price"], "kc50_change": kc50["pct"],
            "total_turnover_trillion": total_trillion,
            "limit_up_count": zt_cnt,
            "broken_count": zb_cnt,
            "broken_board_rate": broken_rate,
            "limit_down_count": dt_cnt,
            "highest_board": highest_board,
            "cycle_phase": cycle["phase"],
            "cycle_badge": cycle["badge"],
            "max_position_pct": cycle["max_position_pct"],
            "discipline_tip": cycle["tip"],
        },
        "sectors": sectors,
        "dragon_stocks": dragon_stocks,
        "market_boards": {
            "industry_top": boards["hy_gain"][:15],
            "concept_top": boards["gn_gain"][:15],
        },
        "market_pools": format_zt_ladder(pools),
        "news": news_items[:120],
        "calendar": UPCOMING_EVENTS,
        "source_stats": source_stats,
        "update_history": update_history,
        "schedule_windows": [
            {"time": "07:30 CST", "label": "盘前早报 · 海外隔夜与国内政策检索"},
            {"time": "12:00 CST", "label": "午间监测 · 实时涨停池、炸板率与领涨板块"},
            {"time": "16:30 CST", "label": "盘后复盘 · 全市场自动重算真伪主线与四大龙头梯队"},
            {"time": "22:30 CST", "label": "海外夜报 · 美欧宏观数据与外盘映射"},
        ],
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[OK] {pools['trade_date']} | ZT={zt_cnt} ZB={zb_cnt}({broken_rate}%) DT={dt_cnt} | "
        f"sectors={len(sectors)} dragons={len(dragon_stocks)} news={len(news_items)} | "
        f"sources={ok_cnt}/{len(source_stats)}"
    )


if __name__ == "__main__":
    main()
