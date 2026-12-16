import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import math
import xml.etree.ElementTree as ET
from urllib.parse import quote
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="台股巴菲特價值＆明日K線預測評分系統",
    page_icon="📈",
    layout="wide",
)

# 內建台股主流權值、AI、航運、金融與熱門高股息 ETF 預設監控池
DEFAULT_STOCK_MAP = {
    "2330": "台積電",
    "2317": "鴻海",
    "2454": "聯發科",
    "2382": "廣達",
    "3231": "緯創",
    "2308": "台達電",
    "2303": "聯電",
    "3711": "日月光投控",
    "2357": "華碩",
    "2376": "技嘉",
    "3017": "奇鋐",
    "3037": "欣興",
    "2603": "長榮",
    "2609": "陽明",
    "2615": "萬海",
    "2881": "富邦金",
    "2882": "國泰金",
    "2891": "中信金",
    "2884": "玉山金",
    "2886": "兆豐金",
    "2885": "元大金",
    "2412": "中華電",
    "0050": "元大台灣50",
    "0056": "元大高股息",
    "00878": "國泰永續高股息",
    "00919": "群益台灣精選高息",
    "00929": "復華台灣科技優息",
    "00713": "元大台灣高息低波",
}

# 族群自動分類清單
AI_SEMI_MEGA_CODES = {
    "2330", "2317", "2454", "2382", "3231", "2308", "2303", "3711",
    "2357", "2376", "3017", "3037", "6669", "2345", "3034", "3443",
    "3661", "2408", "2379", "3008", "2395", "2327", "4938", "3260",
    "8069", "5274", "6415", "3533", "3324", "3653", "2368", "6239",
    "2449", "3702", "2301", "4958", "2356", "2324", "2353", "2377",
    "NVDA", "TSM", "AAPL", "AMD", "MSFT", "AVGO", "GOOGL", "META", "AMZN", "TSLA",
}

DEFENSIVE_FIN_CODES = {
    "2881", "2882", "2891", "2884", "2886", "2885", "2880", "2883",
    "2887", "2890", "2892", "2801", "2812", "2834", "5880", "5871",
    "5876", "2412", "3045", "4904", "1216", "2912", "9917", "9945",
}

# 重大總經與法說事件關鍵字
EVENT_TIMING_KEYWORDS = [
    "聯準會", "FOMC", "降息", "升息", "鮑爾", "CPI", "非農", "PCE",
    "關稅", "制裁", "禁令", "法說", "財報", "財測", "輝達", "NVIDIA",
    "台積電", "戰爭", "衝突", "Powell", "Fed", "tariff", "earnings", "guidance",
]

# 全球財經新聞正負向情緒詞庫
BULLISH_KEYWORDS = {
    "創高": 2.0, "新高": 1.8, "大漲": 1.8, "飆漲": 1.8, "強漲": 1.5, "反彈": 1.2,
    "降息": 1.8, "寬鬆": 1.5, "優於預期": 2.0, "超預期": 2.0, "調升": 1.6, "上調": 1.6,
    "目標價": 1.2, "買超": 1.6, "加碼": 1.4, "擴產": 1.5, "訂單": 1.4, "滿載": 1.6,
    "AI": 1.2, "受惠": 1.3, "成長": 1.2, "獲利": 1.2, "營收增": 1.5, "年增": 1.3,
    "利多": 1.6, "突破": 1.4, "回溫": 1.3, "復甦": 1.4, "看好": 1.4, "樂觀": 1.3,
    "surge": 1.8, "rally": 1.6, "gain": 1.2, "beat": 1.6, "upgrade": 1.6,
    "growth": 1.2, "bullish": 1.6, "cut rates": 1.6, "record high": 1.8,
}

BEARISH_KEYWORDS = {
    "大跌": -1.8, "重挫": -2.0, "暴跌": -2.0, "跳水": -1.8, "下殺": -1.6, "破底": -1.8,
    "升息": -1.6, "緊縮": -1.4, "通膨": -1.2, "衰退": -1.8, "關稅": -1.6, "制裁": -1.7,
    "禁令": -1.7, "戰爭": -1.8, "衝突": -1.5, "地緣": -1.3, "賣超": -1.6, "減碼": -1.4,
    "砍單": -2.0, "下修": -1.8, "調降": -1.6, "不如預期": -1.8, "低於預期": -1.8,
    "虧損": -1.7, "利空": -1.6, "恐慌": -1.7, "警告": -1.4, "風險": -1.0,
    "plunge": -2.0, "drop": -1.4, "fall": -1.3, "miss": -1.6, "downgrade": -1.6,
    "tariff": -1.6, "sanction": -1.7, "recession": -1.8, "inflation": -1.2, "bearish": -1.6,
}


def _parse_code_list(raw_text: str) -> list:
    if not raw_text:
        return []
    tokens = (
        str(raw_text)
        .replace("\n", ",")
        .replace("，", ",")
        .replace("、", ",")
        .replace(" ", ",")
        .split(",")
    )
    cleaned = [t.strip().upper() for t in tokens if t.strip()]
    return list(dict.fromkeys(cleaned))


def _init_watchlist_state():
    """優先從網址記憶參數 (?wl=...) 載入自選股，若無則載入預設清單"""
    if "watchlist_codes" not in st.session_state:
        qp_wl = str(st.query_params.get("wl", "")).strip()
        parsed_qp = _parse_code_list(qp_wl)
        if parsed_qp:
            st.session_state["watchlist_codes"] = parsed_qp
            st.session_state["wl_from_url"] = True
        else:
            st.session_state["watchlist_codes"] = list(DEFAULT_STOCK_MAP.keys())
            st.session_state["wl_from_url"] = False

    if "watchlist_editor" not in st.session_state:
        st.session_state["watchlist_editor"] = ", ".join(st.session_state["watchlist_codes"])


def _sync_watchlist(new_codes: list, notice: str = ""):
    """同步更新 Session 狀態、編輯框文字與網址記憶參數 (?wl=...)（於 callback 中呼叫，安全不衝突）"""
    cleaned = list(dict.fromkeys([c.strip().upper() for c in new_codes if c.strip()]))
    st.session_state["watchlist_codes"] = cleaned
    st.session_state["watchlist_editor"] = ", ".join(cleaned)
    st.session_state["wl_from_url"] = bool(cleaned)
    if cleaned:
        st.query_params["wl"] = ",".join(cleaned)
    elif "wl" in st.query_params:
        del st.query_params["wl"]
    if notice:
        st.session_state["wl_notice"] = notice


def _cb_quick_add():
    new_items = _parse_code_list(st.session_state.get("quick_add_input", ""))
    if not new_items:
        return
    current = list(st.session_state.get("watchlist_codes", []))
    added = [c for c in new_items if c not in current]
    _sync_watchlist(
        current + new_items,
        notice=(
            f"✅ 已加入「{'、'.join(added)}」並寫入目前網址！記得把更新後的網址重新「加到主畫面」或書籤，下次打開就不會不見。"
            if added
            else "ℹ️ 輸入的股票代號原本就已經在自選股清單裡了。"
        ),
    )
    st.session_state["quick_add_input"] = ""


def _cb_quick_remove():
    to_remove = set(st.session_state.get("quick_remove_select", []))
    if not to_remove:
        return
    current = list(st.session_state.get("watchlist_codes", []))
    remaining = [c for c in current if c not in to_remove]
    _sync_watchlist(
        remaining,
        notice=f"🗑️ 已移除「{'、'.join(sorted(to_remove))}」並更新網址記憶！記得重新將目前網址加入主畫面或書籤。",
    )
    st.session_state["quick_remove_select"] = []


def _cb_add_from_single(code: str):
    current = list(st.session_state.get("watchlist_codes", []))
    if code not in current:
        _sync_watchlist(
            current + [code],
            notice=f"⭐ 已將「{code}」加入自選股並寫入目前網址！記得將更新後的網址加入主畫面或書籤。",
        )


def _cb_save_and_scan():
    parsed_now = _parse_code_list(st.session_state.get("watchlist_editor", ""))
    _sync_watchlist(
        parsed_now,
        notice=f"💾 已儲存 {len(parsed_now)} 檔自選股到目前網址（?wl=...）！如要永久保留，請把目前網址重新加到手機主畫面或書籤。",
    )
    st.session_state["trigger_watch_scan"] = True


def _cb_reset_default():
    _sync_watchlist(
        list(DEFAULT_STOCK_MAP.keys()),
        notice="↩️ 已恢復預設 28 檔台股主流監控池，並同步更新網址。",
    )


def _to_float(val, default=None):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("X", "").replace("+", "").strip()
    if s in ("", "--", "N/A", "null", "None"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _clean_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    cols = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    if "Close" not in cols:
        return pd.DataFrame()
    df = df[cols].dropna(subset=["Close"]).copy()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df


def classify_dynamic_weights(
    code: str,
    name: str,
    info: dict,
    macro_pulse: dict,
    stock_news: list = None,
) -> dict:
    """
    自動判斷【標的所屬族群】與【當天市場時機】，動態計算 K 線趨勢 vs 全球消息的最佳比重。
    """
    c = str(code).strip().upper().replace(".TW", "").replace(".TWO", "")
    n = str(name or "").strip()
    info = info or {}
    q_type = str(info.get("quoteType", "")).upper()
    sector = str(info.get("sector", "")).lower()
    industry = str(info.get("industry", "")).lower()

    is_etf = c.startswith("00") or q_type == "ETF" or "ETF" in n.upper()
    is_financial = (
        c in DEFENSIVE_FIN_CODES
        or (len(c) == 4 and c.startswith(("28", "58")))
        or any(k in n for k in ["金控", "銀行", "產險", "人壽"])
        or "financial" in sector
    )

    if is_etf:
        group_name = "高股息／市值型 ETF"
        base_tech_w = 0.75
    elif (
        is_financial
        or any(k in n for k in ["中華電", "台灣大", "遠傳", "統一超"])
        or "utilities" in sector
    ):
        group_name = "內需金融／防禦型"
        base_tech_w = 0.75
    elif (
        c in AI_SEMI_MEGA_CODES
        or any(k in industry for k in ["semiconductor", "electronic", "computer", "hardware"])
        or "technology" in sector
        or any(k in n for k in ["積電", "發科", "半導體", "矽", "晶", "光電", "電子", "電腦", "科技", "伺服器", "奇鋐", "欣興", "廣達", "緯創", "鴻海"])
    ):
        group_name = "AI／半導體大型權值"
        base_tech_w = 0.55
    else:
        group_name = "一般波段／傳產航運"
        base_tech_w = 0.65

    timing_reasons = []
    news_boost = 0.0
    quotes = (macro_pulse or {}).get("quotes", {})

    sox_chg = abs(quotes.get("^SOX", {}).get("chg_pct", 0.0))
    tsm_chg = abs(quotes.get("TSM", {}).get("chg_pct", 0.0))
    ixic_chg = abs(quotes.get("^IXIC", {}).get("chg_pct", 0.0))
    vix_price = quotes.get("^VIX", {}).get("price", 0.0)
    vix_chg = quotes.get("^VIX", {}).get("chg_pct", 0.0)

    if sox_chg >= 2.2 or tsm_chg >= 2.5 or ixic_chg >= 1.8:
        news_boost += 0.08
        timing_reasons.append("美股科技／費半劇烈波動")

    if vix_price >= 24.0 or vix_chg >= 12.0:
        news_boost += 0.07
        timing_reasons.append(f"VIX 恐慌指數偏高({vix_price})")

    all_titles = [x.get("title", "") for x in (macro_pulse or {}).get("global_news", [])]
    if stock_news:
        all_titles.extend([x.get("title", "") for x in stock_news])

    matched_events = []
    for title in all_titles:
        for ekw in EVENT_TIMING_KEYWORDS:
            if ekw.lower() in title.lower() and ekw not in matched_events:
                matched_events.append(ekw)

    if len(matched_events) >= 2:
        news_boost += 0.07
        timing_reasons.append(f"重大事件焦點({'、'.join(matched_events[:3])})")
    elif len(matched_events) == 1:
        news_boost += 0.04
        timing_reasons.append(f"事件關注({matched_events[0]})")

    news_boost = min(0.15, news_boost)
    final_tech_w = round(max(0.40, min(0.80, base_tech_w - news_boost)), 2)
    final_global_w = round(1.0 - final_tech_w, 2)

    tech_pct = int(round(final_tech_w * 100))
    global_pct = 100 - tech_pct

    if timing_reasons:
        timing_label = f"⚡ 事件／波動時機（{' + '.join(timing_reasons)}，自動提高消息權重）"
    else:
        timing_label = "🌤️ 一般常態盤勢（依族群標準比重運行）"

    return {
        "group_name": group_name,
        "is_etf": is_etf,
        "is_financial": is_financial,
        "timing_label": timing_label,
        "tech_weight": final_tech_w,
        "global_weight": final_global_w,
        "ratio_text": f"{tech_pct}% : {global_pct}%",
        "short_ratio": f"{tech_pct}:{global_pct}",
    }


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]
    v = df["Volume"]

    df["MA5"] = c.rolling(5).mean()
    df["MA10"] = c.rolling(10).mean()
    df["MA20"] = c.rolling(20).mean()
    df["MA60"] = c.rolling(60).mean()
    df["MA120"] = c.rolling(120).mean()
    df["MA240"] = c.rolling(240).mean()

    df["VolMA5"] = v.rolling(5).mean()
    df["VolMA20"] = v.rolling(20).mean()
    df["VolRatio"] = (v / df["VolMA5"].replace(0, np.nan)).fillna(1.0)

    bb_std = c.rolling(20).std()
    df["BB_MID"] = df["MA20"]
    df["BB_UP"] = df["MA20"] + 2 * bb_std
    df["BB_LOW"] = df["MA20"] - 2 * bb_std

    prev_c = c.shift(1)
    tr = pd.concat(
        [(h - l), (h - prev_c).abs(), (l - prev_c).abs()],
        axis=1,
    ).max(axis=1)
    df["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=5, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI14"] = (100 - (100 / (1 + rs))).fillna(50)

    low_9 = l.rolling(9, min_periods=1).min()
    high_9 = h.rolling(9, min_periods=1).max()
    rsv = ((c - low_9) / (high_9 - low_9).replace(0, np.nan) * 100).fillna(50)
    k_vals, d_vals = [], []
    k, d = 50.0, 50.0
    for val in rsv:
        k = (2 / 3) * k + (1 / 3) * val
        d = (2 / 3) * d + (1 / 3) * k
        k_vals.append(k)
        d_vals.append(d)
    df["K"] = k_vals
    df["D"] = d_vals

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["DIF"] = ema12 - ema26
    df["DEA"] = df["DIF"].ewm(span=9, adjust=False).mean()
    df["MACD_HIST"] = df["DIF"] - df["DEA"]

    df["Bias20"] = (c - df["MA20"]) / df["MA20"] * 100
    df["Bias60"] = (c - df["MA60"]) / df["MA60"] * 100
    df["Bias240"] = (c - df["MA240"]) / df["MA240"] * 100
    return df


def _score_headline(title: str) -> float:
    t_lower = title.lower()
    score = 0.0
    for kw, w in BULLISH_KEYWORDS.items():
        if kw.lower() in t_lower:
            score += w
    for kw, w in BEARISH_KEYWORDS.items():
        if kw.lower() in t_lower:
            score += w
    return score


def _fetch_google_news_rss(query: str, limit: int = 8) -> list:
    url = f"https://news.google.com/rss/search?q={quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    items = []
    try:
        resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return items
        root = ET.fromstring(resp.content)
        for item in root.findall(".//item")[:limit]:
            title_el = item.find("title")
            pub_el = item.find("pubDate")
            link_el = item.find("link")
            title = title_el.text.strip() if (title_el is not None and title_el.text) else ""
            if not title:
                continue
            s = _score_headline(title)
            tag = "🟢 利多" if s > 0.3 else ("🔴 利空" if s < -0.3 else "⚪ 中性")
            items.append({
                "title": title,
                "score": round(s, 2),
                "tag": tag,
                "pubDate": pub_el.text.strip() if (pub_el is not None and pub_el.text) else "",
                "link": link_el.text.strip() if (link_el is not None and link_el.text) else "",
            })
    except Exception:
        pass
    return items


@st.cache_data(ttl=300, show_spinner=False)
def fetch_global_market_pulse():
    benchmarks = {
        "^SOX": "費城半導體",
        "^IXIC": "那斯達克",
        "^GSPC": "標普500",
        "TSM": "台積電ADR",
        "^VIX": "VIX恐慌指數",
        "TWD=X": "美元/台幣",
    }
    quotes = {}
    try:
        raw = yf.download(
            tickers=list(benchmarks.keys()),
            period="5d",
            group_by="ticker",
            auto_adjust=False,
            threads=True,
            progress=False,
        )
        if not raw.empty:
            for sym, label in benchmarks.items():
                try:
                    sub = _clean_ohlcv(raw[sym]) if sym in raw.columns.get_level_values(0) else pd.DataFrame()
                    if len(sub) >= 2:
                        last_p = float(sub["Close"].iloc[-1])
                        prev_p = float(sub["Close"].iloc[-2])
                        chg = ((last_p - prev_p) / prev_p * 100) if prev_p > 0 else 0.0
                        quotes[sym] = {
                            "name": label,
                            "price": round(last_p, 2),
                            "chg_pct": round(chg, 2),
                        }
                except Exception:
                    continue
    except Exception:
        pass

    idx_score = 0.0
    if "^SOX" in quotes:
        idx_score += max(-35, min(35, quotes["^SOX"]["chg_pct"] * 12))
    if "TSM" in quotes:
        idx_score += max(-30, min(30, quotes["TSM"]["chg_pct"] * 10))
    if "^IXIC" in quotes:
        idx_score += max(-20, min(20, quotes["^IXIC"]["chg_pct"] * 10))
    if "^VIX" in quotes:
        vix_val = quotes["^VIX"]["price"]
        if vix_val >= 28:
            idx_score -= 18
        elif vix_val >= 22:
            idx_score -= 8
        elif vix_val <= 15:
            idx_score += 8

    global_news = _fetch_google_news_rss("美股 聯準會 全球股市 半導體 when:1d", limit=8)
    if not global_news:
        global_news = _fetch_google_news_rss("美股 全球經濟 台股", limit=6)

    if global_news:
        avg_news = sum(n["score"] for n in global_news) / len(global_news)
        news_score = max(-100.0, min(100.0, avg_news * 32.0))
    else:
        news_score = 0.0

    macro_score = max(-100.0, min(100.0, idx_score * 0.65 + news_score * 0.35))

    return {
        "quotes": quotes,
        "global_news": global_news,
        "idx_score": round(idx_score, 1),
        "news_score": round(news_score, 1),
        "macro_score": round(macro_score, 1),
    }


@st.cache_data(ttl=300, show_spinner=False)
def fetch_stock_news(code: str, name: str):
    query_term = f"{name} {code}" if (name and name != code and not name.endswith(".TW")) else code
    news_list = _fetch_google_news_rss(f"{query_term} 股票 when:2d", limit=6)

    if not news_list:
        try:
            sym = code if (code.endswith(".TW") or code.endswith(".TWO") or code.isalpha()) else f"{code}.TW"
            yf_news = yf.Ticker(sym).news or []
            for item in yf_news[:6]:
                content = item.get("content") if isinstance(item.get("content"), dict) else item
                title = content.get("title", "")
                if title:
                    s = _score_headline(title)
                    tag = "🟢 利多" if s > 0.3 else ("🔴 利空" if s < -0.3 else "⚪ 中性")
                    news_list.append({
                        "title": title,
                        "score": round(s, 2),
                        "tag": tag,
                        "pubDate": str(content.get("pubDate", "")),
                        "link": "",
                    })
        except Exception:
            pass

    if news_list:
        avg_s = sum(n["score"] for n in news_list) / len(news_list)
        stock_news_score = max(-100.0, min(100.0, avg_s * 35.0))
    else:
        stock_news_score = 0.0

    return news_list, round(stock_news_score, 1)


@st.cache_data(ttl=180, show_spinner=False)
def fetch_daily_twse_full():
    headers = {"User-Agent": "Mozilla/5.0"}
    day_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    avg_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_AVG_ALL"
    val_url = "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"

    try:
        r_day = requests.get(day_url, timeout=10, headers=headers)
        if r_day.status_code != 200:
            return pd.DataFrame(), ""
        day_rows = r_day.json()
    except Exception:
        return pd.DataFrame(), ""

    avg_map = {}
    try:
        r_avg = requests.get(avg_url, timeout=8, headers=headers)
        if r_avg.status_code == 200:
            for item in r_avg.json():
                c = str(item.get("Code", "")).strip()
                m_avg = _to_float(item.get("MonthlyAveragePrice"))
                if c and m_avg and m_avg > 0:
                    avg_map[c] = m_avg
    except Exception:
        pass

    val_map = {}
    try:
        r_val = requests.get(val_url, timeout=8, headers=headers)
        if r_val.status_code == 200:
            for item in r_val.json():
                c = str(item.get("Code", "")).strip()
                if c:
                    val_map[c] = {
                        "pe": _to_float(item.get("PEratio")),
                        "dy": _to_float(item.get("DividendYield")),
                        "pb": _to_float(item.get("PBratio")),
                    }
    except Exception:
        pass

    data_date = ""
    parsed = []
    for r in day_rows:
        code = str(r.get("Code", "")).strip()
        if not ((len(code) == 4 and code.isdigit()) or code.startswith("00")):
            continue

        if not data_date and r.get("Date"):
            data_date = str(r.get("Date")).strip()

        close = _to_float(r.get("ClosingPrice"), 0.0)
        high_p = _to_float(r.get("HighestPrice"), close)
        low_p = _to_float(r.get("LowestPrice"), close)
        vol_shares = _to_float(r.get("TradeVolume"), 0.0)
        val_ntd = _to_float(r.get("TradeValue"), 0.0)
        change = _to_float(r.get("Change"), 0.0)

        if close <= 0 or vol_shares <= 0:
            continue

        prev_close = close - change
        chg_pct = (change / prev_close * 100) if prev_close > 0 else 0.0
        vol_lots = int(round(vol_shares / 1000))
        val_yi = round(val_ntd / 1e8, 2)

        m_avg = avg_map.get(code)
        bias_m = ((close - m_avg) / m_avg * 100) if (m_avg and m_avg > 0) else None

        v_info = val_map.get(code, {})
        pe = v_info.get("pe")
        dy = v_info.get("dy")
        pb = v_info.get("pb")

        d_short = 50.0
        if chg_pct >= 5.0:
            d_short += 16
        elif chg_pct >= 2.0:
            d_short += 11
        elif chg_pct > 0:
            d_short += 5
        elif chg_pct <= -4.0:
            d_short -= 14
        elif chg_pct < 0:
            d_short -= 6

        if high_p > low_p:
            intraday_pos = (close - low_p) / (high_p - low_p)
            if intraday_pos >= 0.8 and chg_pct > 0:
                d_short += 8
            elif intraday_pos <= 0.2 and chg_pct < 0:
                d_short -= 6

        if val_yi >= 30:
            d_short += 10
        elif val_yi >= 10:
            d_short += 6
        elif vol_lots < 300:
            d_short -= 12

        if bias_m is not None:
            if 0 <= bias_m <= 6:
                d_short += 8
            elif bias_m > 12:
                d_short -= 6
            elif bias_m < -3:
                d_short -= 7

        d_short = int(max(0, min(100, round(d_short))))

        d_long = 50.0
        if dy is not None:
            if dy >= 6.0:
                d_long += 18
            elif dy >= 4.5:
                d_long += 12
            elif dy >= 3.0:
                d_long += 6
        if pe is not None and pe > 0:
            if pe <= 14:
                d_long += 12
            elif pe <= 20:
                d_long += 6
            elif pe > 35:
                d_long -= 8
        if pb is not None and pb > 0:
            if pb <= 1.2:
                d_long += 6
            elif pb > 4.5:
                d_long -= 4
        if bias_m is not None:
            if -6 <= bias_m <= 2:
                d_long += 8
            elif bias_m > 12:
                d_long -= 6

        d_long = int(max(0, min(100, round(d_long))))
        d_total = int(round(d_short * 0.5 + d_long * 0.5))

        parsed.append(
            {
                "代號": code,
                "名稱": str(r.get("Name", "")).strip(),
                "收盤價": round(close, 2),
                "漲跌幅(%)": round(chg_pct, 2),
                "成交張數": vol_lots,
                "成交金額(億)": val_yi,
                "月均價": round(m_avg, 2) if m_avg else None,
                "月均乖離(%)": round(bias_m, 2) if bias_m is not None else None,
                "殖利率(%)": round(dy, 2) if dy is not None else None,
                "本益比": round(pe, 1) if pe is not None else None,
                "每日動能分": d_short,
                "每日價值分": d_long,
                "每日綜合分": d_total,
            }
        )

    return pd.DataFrame(parsed), data_date


@st.cache_data(ttl=120, show_spinner=False)
def fetch_stock_data(raw_code: str, name_hint: str = None):
    code = raw_code.strip().upper()
    if not code:
        return None
    base_code = code.replace(".TW", "").replace(".TWO", "")

    if code.endswith(".TW") or code.endswith(".TWO") or code.isalpha():
        candidates = [code]
    else:
        candidates = [f"{code}.TW", f"{code}.TWO"]

    for symbol in candidates:
        try:
            ticker = yf.Ticker(symbol)
            df = _clean_ohlcv(ticker.history(period="15mo", auto_adjust=False))
            if len(df) >= 20:
                try:
                    info = ticker.info or {}
                except Exception:
                    info = {}

                div_yield = None
                try:
                    divs = ticker.dividends
                    if divs is not None and not divs.empty:
                        if divs.index.tz is not None:
                            divs.index = divs.index.tz_localize(None)
                        one_year_ago = pd.Timestamp.now() - pd.Timedelta(days=365)
                        recent_div = float(divs[divs.index >= one_year_ago].sum())
                        last_close = float(df["Close"].iloc[-1])
                        if recent_div > 0 and last_close > 0:
                            div_yield = (recent_div / last_close) * 100
                except Exception:
                    div_yield = None

                if div_yield is None:
                    raw_dy = info.get("dividendYield")
                    if raw_dy is not None:
                        div_yield = raw_dy * 100 if raw_dy < 1 else float(raw_dy)

                cn_name = name_hint or DEFAULT_STOCK_MAP.get(base_code)
                api_name = info.get("shortName") or info.get("longName") or symbol
                display_name = cn_name if cn_name else api_name

                return {
                    "code": base_code,
                    "symbol": symbol,
                    "name": display_name,
                    "df": add_indicators(df),
                    "info": info,
                    "div_yield": div_yield,
                }
        except Exception:
            continue
    return None


@st.cache_data(ttl=180, show_spinner=False)
def fetch_batch_scan(codes_tuple: tuple, name_map_items: tuple = ()):
    name_lookup = dict(name_map_items)
    raw_codes = [c.strip().upper() for c in codes_tuple if c.strip()]
    tw_tickers = []
    code_to_symbol = {}
    for c in raw_codes:
        if c.endswith(".TW") or c.endswith(".TWO") or c.isalpha():
            sym = c
        else:
            sym = f"{c}.TW"
        tw_tickers.append(sym)
        code_to_symbol[c] = sym

    results = {}
    if not tw_tickers:
        return results

    try:
        raw_df = yf.download(
            tickers=tw_tickers,
            period="15mo",
            group_by="ticker",
            auto_adjust=False,
            threads=True,
            progress=False,
        )
    except Exception:
        raw_df = pd.DataFrame()

    for c in raw_codes:
        sym = code_to_symbol[c]
        base_code = c.replace(".TW", "").replace(".TWO", "")
        sub_df = pd.DataFrame()
        if not raw_df.empty:
            try:
                if len(tw_tickers) == 1:
                    sub_df = _clean_ohlcv(raw_df)
                elif sym in raw_df.columns.get_level_values(0):
                    sub_df = _clean_ohlcv(raw_df[sym])
            except Exception:
                sub_df = pd.DataFrame()

        resolved_name = name_lookup.get(base_code) or DEFAULT_STOCK_MAP.get(base_code) or sym
        if len(sub_df) >= 20:
            results[base_code] = {
                "code": base_code,
                "symbol": sym,
                "name": resolved_name,
                "df": add_indicators(sub_df),
                "info": {},
                "div_yield": None,
            }
        else:
            fallback = fetch_stock_data(c, name_hint=resolved_name)
            if fallback:
                results[base_code] = fallback

    return results


def predict_next_day(
    df: pd.DataFrame,
    symbol: str,
    dyn_weights: dict,
    macro_pulse: dict = None,
    stock_news_score: float = 0.0,
) -> dict:
    """
    依據 K 線形態、均線結構、KD、MACD、布林通道、量價關係，並結合當天國際盤與消息面，
    預測明日（T+1）走勢方向與預估價位，輸出 7 級明確標記：
    【🚀 漲停 / 🔥 大漲 / 📈 小漲 / ➖ 持平 / 📉 小跌 / ❄️ 大跌 / 🛑 跌停】
    """
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    open_p = float(latest["Open"])
    high_p = float(latest["High"])
    low_p = float(latest["Low"])
    close = float(latest["Close"])
    prev_close = float(prev["Close"])
    chg_1d = ((close - prev_close) / prev_close * 100) if prev_close > 0 else 0.0

    atr = float(latest["ATR14"]) if pd.notna(latest["ATR14"]) and latest["ATR14"] > 0 else close * 0.022
    atr_pct = (atr / close * 100) if close > 0 else 2.2
    atr_pct = max(0.8, min(6.5, atr_pct))

    ma5 = float(latest["MA5"]) if pd.notna(latest["MA5"]) else close
    ma20 = float(latest["MA20"]) if pd.notna(latest["MA20"]) else close
    ma60 = float(latest["MA60"]) if pd.notna(latest["MA60"]) else close
    bb_up = float(latest["BB_UP"]) if pd.notna(latest["BB_UP"]) else close + 2 * atr
    bb_low = float(latest["BB_LOW"]) if pd.notna(latest["BB_LOW"]) else max(0.01, close - 2 * atr)

    k, d = float(latest["K"]), float(latest["D"])
    pk, pd_val = float(prev["K"]), float(prev["D"])
    hist = float(latest["MACD_HIST"]) if pd.notna(latest["MACD_HIST"]) else 0.0
    prev_hist = float(prev["MACD_HIST"]) if pd.notna(prev["MACD_HIST"]) else 0.0
    rsi = float(latest["RSI14"])
    vol_ratio = float(latest["VolRatio"])
    bias20 = float(latest["Bias20"]) if pd.notna(latest["Bias20"]) else 0.0

    candle_range = max(high_p - low_p, close * 0.002)
    body = close - open_p
    upper_shadow = high_p - max(open_p, close)
    lower_shadow = min(open_p, close) - low_p
    close_pos = (close - low_p) / candle_range

    tech_signal = 0.0
    reasons = []

    if chg_1d >= 9.3 and close_pos >= 0.85:
        tech_signal += 58.0
        reasons.append("今日強勢漲停鎖死，隔日延續衝高氣勢極強")
    elif chg_1d <= -9.3 and close_pos <= 0.15:
        tech_signal -= 58.0
        reasons.append("今日恐慌跌停鎖死，隔日慣性低開風險極高")
    else:
        if body > 0 and close_pos >= 0.78 and vol_ratio >= 1.3:
            tech_signal += 22.0
            reasons.append("帶量實心紅K收高")
        elif body < 0 and close_pos <= 0.22 and vol_ratio >= 1.3:
            tech_signal -= 22.0
            reasons.append("帶量長黑收低")
        elif lower_shadow > abs(body) * 1.8 and lower_shadow / candle_range >= 0.45:
            tech_signal += 14.0
            reasons.append("K線長下影線低接買盤強")
        elif upper_shadow > abs(body) * 1.8 and upper_shadow / candle_range >= 0.45 and bias20 > 5:
            tech_signal -= 15.0
            reasons.append("高檔長上影線遇壓")
        elif abs(chg_1d) <= 0.4 and vol_ratio < 0.85:
            reasons.append("縮量十字星狹幅整理")

    if close > ma5 > ma20 > ma60:
        tech_signal += 16.0
        reasons.append("四線多頭排列")
    elif close > ma5 and close > ma20:
        tech_signal += 9.0
        reasons.append("站穩5日與月線")
    elif close < ma5 < ma20 < ma60:
        tech_signal -= 16.0
        reasons.append("空頭排列反壓")
    elif close < ma5 and close < ma20:
        tech_signal -= 9.0
        reasons.append("跌破5日與月線")

    if k > d and pk <= pd_val:
        tech_signal += 14.0
        reasons.append("KD黃金交叉")
    elif k < d and pk >= pd_val:
        tech_signal -= 14.0
        reasons.append("KD死亡交叉")
    elif k > d and k < 82:
        tech_signal += 6.0
    elif k < d and k > 20:
        tech_signal -= 6.0

    if hist > 0 and hist > prev_hist:
        tech_signal += 10.0
        reasons.append("MACD紅柱擴大")
    elif hist < 0 and hist < prev_hist:
        tech_signal -= 10.0
        reasons.append("MACD綠柱擴大")

    if close > bb_up and vol_ratio >= 1.5 and chg_1d > 2.5:
        tech_signal += 10.0
        reasons.append("帶量突破布林上軌")
    elif bias20 > 13:
        tech_signal -= 12.0
        reasons.append("正乖離過大防回檔")
    elif close <= bb_low and rsi < 32:
        tech_signal += 8.0
        reasons.append("觸及布林下軌超賣反彈")

    tech_signal = max(-100.0, min(100.0, tech_signal))

    macro_score = float((macro_pulse or {}).get("macro_score", 0.0))
    news_total = max(-100.0, min(100.0, macro_score * 0.65 + stock_news_score * 0.35))

    w_tech = dyn_weights.get("tech_weight", 0.60)
    w_global = dyn_weights.get("global_weight", 0.40)
    composite_signal = tech_signal * w_tech + news_total * w_global

    if chg_1d >= 9.3 and composite_signal >= 35:
        pred_chg_pct = 9.7
    elif chg_1d <= -9.3 and composite_signal <= -35:
        pred_chg_pct = -9.7
    else:
        raw_pct = (composite_signal / 42.0) * atr_pct * 1.15
        pred_chg_pct = round(max(-9.8, min(9.8, raw_pct)), 2)

    is_tw = symbol.endswith(".TW") or symbol.endswith(".TWO")
    if is_tw:
        pred_chg_pct = round(max(-10.0, min(10.0, pred_chg_pct)), 2)

    if pred_chg_pct >= 8.5:
        label = "🚀 漲停"
        short_tag = "漲停"
        color = "#d50000"
        symbol_shape = "star"
        direction = "up"
    elif pred_chg_pct >= 2.8:
        label = "🔥 大漲"
        short_tag = "大漲"
        color = "#ef5350"
        symbol_shape = "triangle-up"
        direction = "up"
    elif pred_chg_pct >= 0.6:
        label = "📈 小漲"
        short_tag = "小漲"
        color = "#ff7043"
        symbol_shape = "triangle-up"
        direction = "up"
    elif pred_chg_pct > -0.6:
        label = "➖ 持平"
        short_tag = "持平"
        color = "#ffa726"
        symbol_shape = "diamond"
        direction = "flat"
    elif pred_chg_pct > -2.8:
        label = "📉 小跌"
        short_tag = "小跌"
        color = "#26a69a"
        symbol_shape = "triangle-down"
        direction = "down"
    elif pred_chg_pct > -8.5:
        label = "❄️ 大跌"
        short_tag = "大跌"
        color = "#00897b"
        symbol_shape = "triangle-down"
        direction = "down"
    else:
        label = "🛑 跌停"
        short_tag = "跌停"
        color = "#004d40"
        symbol_shape = "x"
        direction = "down"

    pred_close = round(close * (1.0 + pred_chg_pct / 100.0), 2)
    pred_open = round(close * (1.0 + (pred_chg_pct * 0.35) / 100.0), 2)
    half_spread = max(atr * 0.45, abs(pred_close - pred_open) * 0.35, close * 0.004)
    pred_high = round(max(pred_open, pred_close) + half_spread, 2)
    pred_low = round(max(0.01, min(pred_open, pred_close) - half_spread), 2)

    if is_tw:
        limit_up_p = round(close * 1.10, 2)
        limit_dn_p = round(close * 0.90, 2)
        pred_close = min(limit_up_p, max(limit_dn_p, pred_close))
        pred_high = min(limit_up_p, max(pred_close, pred_high))
        pred_low = max(limit_dn_p, min(pred_close, pred_low))

    reason_summary = "、".join(reasons[:4]) if reasons else "均線與指標中性整理"

    return {
        "label": label,
        "short_tag": short_tag,
        "direction": direction,
        "color": color,
        "symbol_shape": symbol_shape,
        "pred_chg_pct": pred_chg_pct,
        "pred_open": pred_open,
        "pred_high": pred_high,
        "pred_low": pred_low,
        "pred_close": pred_close,
        "reason_summary": reason_summary,
    }


def calc_5d_probability(
    df: pd.DataFrame,
    macro_pulse: dict,
    dyn_weights: dict,
    stock_news_score: float = 0.0,
) -> dict:
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    close = float(latest["Close"])
    ma5 = float(latest["MA5"]) if pd.notna(latest["MA5"]) else close
    ma20 = float(latest["MA20"]) if pd.notna(latest["MA20"]) else close
    ma60 = float(latest["MA60"]) if pd.notna(latest["MA60"]) else close
    rsi = float(latest["RSI14"])
    k, d = float(latest["K"]), float(latest["D"])
    hist = float(latest["MACD_HIST"]) if pd.notna(latest["MACD_HIST"]) else 0.0
    prev_hist = float(prev["MACD_HIST"]) if pd.notna(prev["MACD_HIST"]) else 0.0
    vol_ratio = float(latest["VolRatio"])
    bias20 = float(latest["Bias20"]) if pd.notna(latest["Bias20"]) else 0.0

    fwd_5d = df["Close"].shift(-5) / df["Close"] - 1.0
    valid_mask = fwd_5d.notna() & df["MA20"].notna()
    hist_win_rate = 52.0
    sample_count = 0
    if valid_mask.sum() >= 30:
        sub = df[valid_mask].copy()
        sub_ret = fwd_5d[valid_mask]
        same_trend = (sub["Close"] > sub["MA20"]) if close > ma20 else (sub["Close"] <= sub["MA20"])
        similar_rsi = (sub["RSI14"] - rsi).abs() <= 15
        matched = sub_ret[same_trend & similar_rsi]
        if len(matched) < 12:
            matched = sub_ret[same_trend]
        if len(matched) >= 8:
            sample_count = len(matched)
            hist_win_rate = float((matched > 0).mean() * 100)

    tech_prob = 50.0
    tech_notes = []

    if close > ma5 > ma20 > ma60:
        tech_prob += 11.0
        tech_notes.append("均線四線多頭排列 (+11%)")
    elif close > ma20 and ma20 > ma60:
        tech_prob += 6.5
        tech_notes.append("站穩月線與季線 (+6.5%)")
    elif close < ma5 < ma20 < ma60:
        tech_prob -= 11.0
        tech_notes.append("均線空頭排列 (-11%)")
    elif close < ma20:
        tech_prob -= 6.0
        tech_notes.append("跌破月線支撐 (-6%)")

    if k > d and k < 75:
        tech_prob += 4.5
        tech_notes.append("KD 多方交叉向上 (+4.5%)")
    elif k < d and k > 70:
        tech_prob -= 5.0
        tech_notes.append("KD 高檔死亡交叉 (-5%)")

    if hist > 0 and hist > prev_hist:
        tech_prob += 4.5
        tech_notes.append("MACD 紅柱擴大 (+4.5%)")
    elif hist < 0 and hist < prev_hist:
        tech_prob -= 4.5
        tech_notes.append("MACD 綠柱擴大 (-4.5%)")

    chg_1d = (close - float(prev["Close"])) / float(prev["Close"]) * 100
    if chg_1d > 1.0 and vol_ratio >= 1.4:
        tech_prob += 5.5
        tech_notes.append(f"帶量上攻量比 {vol_ratio:.1f}x (+5.5%)")
    elif chg_1d < -1.5 and vol_ratio >= 1.4:
        tech_prob -= 5.5
        tech_notes.append(f"帶量下殺量比 {vol_ratio:.1f}x (-5.5%)")

    if bias20 > 12:
        tech_prob -= 6.5
        tech_notes.append(f"月線正乖離過大 {bias20:+.1f}% 易拉回 (-6.5%)")
    elif bias20 < -10:
        tech_prob += 3.5
        tech_notes.append(f"負乖離過深 {bias20:+.1f}% 具反彈契機 (+3.5%)")

    tech_combined_prob = tech_prob * 0.65 + hist_win_rate * 0.35
    tech_combined_prob = max(18.0, min(84.0, tech_combined_prob))

    macro_score = float(macro_pulse.get("macro_score", 0.0)) if macro_pulse else 0.0
    combined_news_score = macro_score * 0.65 + stock_news_score * 0.35
    global_prob = 50.0 + (combined_news_score / 100.0) * 28.0
    global_prob = max(20.0, min(80.0, global_prob))

    w_tech = dyn_weights["tech_weight"]
    w_global = dyn_weights["global_weight"]

    up_prob = round(tech_combined_prob * w_tech + global_prob * w_global, 1)
    up_prob = max(12.0, min(88.0, up_prob))
    down_prob = round(100.0 - up_prob, 1)

    daily_rets = df["Close"].pct_change().dropna().tail(30)
    sigma_5d = float(daily_rets.std() * math.sqrt(5) * 100) if len(daily_rets) >= 5 else 4.5
    sigma_5d = max(1.8, min(18.0, sigma_5d))

    z_shift = (up_prob - 50.0) / 35.0
    expected_5d_ret = round(z_shift * sigma_5d * 0.55, 2)
    strong_up_prob = round((1.0 - _normal_cdf((3.0 - expected_5d_ret) / sigma_5d)) * 100, 1)
    strong_down_prob = round(_normal_cdf((-3.0 - expected_5d_ret) / sigma_5d) * 100, 1)

    if up_prob >= 66:
        verdict = "🚀 偏多看漲（上升機率明顯佔優）"
    elif up_prob >= 56:
        verdict = "📈 溫和偏多（上升機率略高）"
    elif up_prob >= 45:
        verdict = "⚖️ 多空拉鋸（區間震盪機率高）"
    elif up_prob >= 35:
        verdict = "📉 溫和偏空（回檔風險略高）"
    else:
        verdict = "⚠️ 偏空警示（下跌風險顯著）"

    return {
        "up_prob": up_prob,
        "down_prob": down_prob,
        "verdict": verdict,
        "tech_prob": round(tech_combined_prob, 1),
        "hist_win_rate": round(hist_win_rate, 1),
        "sample_count": sample_count,
        "global_prob": round(global_prob, 1),
        "macro_score": round(macro_score, 1),
        "stock_news_score": round(stock_news_score, 1),
        "expected_5d_ret": expected_5d_ret,
        "sigma_5d": round(sigma_5d, 2),
        "strong_up_prob": strong_up_prob,
        "strong_down_prob": strong_down_prob,
        "tech_notes": tech_notes,
        "dyn_weights": dyn_weights,
    }


def calc_price_zones(df: pd.DataFrame) -> dict:
    latest = df.iloc[-1]
    close = float(latest["Close"])
    atr = float(latest["ATR14"]) if pd.notna(latest["ATR14"]) and latest["ATR14"] > 0 else close * 0.025

    ma5 = float(latest["MA5"]) if pd.notna(latest["MA5"]) else close
    ma10 = float(latest["MA10"]) if pd.notna(latest["MA10"]) else close
    ma20 = float(latest["MA20"]) if pd.notna(latest["MA20"]) else close
    ma60 = float(latest["MA60"]) if pd.notna(latest["MA60"]) else close * 0.96
    ma120 = float(latest["MA120"]) if pd.notna(latest["MA120"]) else ma60 * 0.96
    ma240 = float(latest["MA240"]) if pd.notna(latest["MA240"]) else ma120 * 0.95

    bb_up = float(latest["BB_UP"]) if pd.notna(latest["BB_UP"]) else close + 2 * atr
    bb_low = float(latest["BB_LOW"]) if pd.notna(latest["BB_LOW"]) else max(0.01, close - 2 * atr)

    recent_5 = df.tail(5)
    recent_20 = df.tail(20)
    recent_60 = df.tail(60)
    recent_250 = df.tail(min(len(df), 250))

    h5, l5 = float(recent_5["High"].max()), float(recent_5["Low"].min())
    h20, l20 = float(recent_20["High"].max()), float(recent_20["Low"].min())
    h60, l60 = float(recent_60["High"].max()), float(recent_60["Low"].min())
    h250, l250 = float(recent_250["High"].max()), float(recent_250["Low"].min())

    pivot = (h5 + l5 + close) / 3
    r1 = 2 * pivot - l5
    s1 = 2 * pivot - h5

    short_pred_low = max(0.01, round((max(0.01, close - 1.5 * atr) + max(0.01, s1)) / 2, 2))
    short_pred_high = round(((close + 1.7 * atr) + max(r1, bb_up)) / 2, 2)
    if short_pred_low >= close:
        short_pred_low = round(max(0.01, close - 1.2 * atr), 2)
    if short_pred_high <= close:
        short_pred_high = round(close + 1.5 * atr, 2)

    swing_pred_low = round(max(0.01, min(l20, bb_low, close - 2.4 * atr)), 2)
    swing_pred_high = round(max(h20, bb_up, close + 2.8 * atr), 2)

    bias20 = float(latest["Bias20"]) if pd.notna(latest["Bias20"]) else 0.0
    if close > ma20 and bias20 <= 8.0:
        entry_high = min(close, max(ma5, close - 0.15 * atr))
        entry_low = max(ma20 * 0.995, close - 0.9 * atr)
    elif close > ma20 and bias20 > 8.0:
        entry_high = min(close * 0.985, ma5)
        entry_low = min(entry_high * 0.98, max(ma10, ma20))
    else:
        entry_high = min(close, ma20)
        entry_low = max(0.01, min(entry_high * 0.98, max(bb_low, l20)))

    if entry_low > entry_high:
        entry_low, entry_high = entry_high * 0.98, entry_high
    entry_low = round(max(0.01, entry_low), 2)
    entry_high = round(max(entry_low, entry_high), 2)
    entry_mid = (entry_low + entry_high) / 2

    raw_stop = min(entry_low - 1.4 * atr, l20 * 0.99)
    min_stop = entry_mid * 0.915
    max_stop = entry_mid * 0.965
    stop_loss = round(max(0.01, min(max(raw_stop, min_stop), max_stop)), 2)

    risk = max(entry_mid - stop_loss, close * 0.02)

    tp1 = round(max(entry_mid + 1.8 * risk, bb_up, h20 * 0.995), 2)
    tp2 = round(max(tp1 + 1.2 * atr, entry_mid + 2.8 * risk, h60), 2)
    rr_ratio = round((tp1 - entry_mid) / risk, 2) if risk > 0 else 2.0

    fib_382 = h60 - (h60 - l60) * 0.382
    fib_618 = h60 - (h60 - l60) * 0.618

    long_entry_1 = round(min(close, max(ma60, fib_382 * 0.98)), 2)
    if long_entry_1 >= close * 0.995:
        long_entry_1 = round(min(close * 0.98, ma60 if ma60 < close else close * 0.96), 2)

    long_entry_2 = round(min(long_entry_1 * 0.94, max(0.01, min(ma120, ma240, fib_618))), 2)
    long_entry_2 = max(0.01, long_entry_2)

    long_exit = round(max(h250 * 1.03, ma240 * 1.22, close * 1.18), 2)

    pos_52w = ((close - l250) / (h250 - l250) * 100) if h250 > l250 else 50.0

    return {
        "close": round(close, 2),
        "atr": round(atr, 2),
        "short_pred_low": short_pred_low,
        "short_pred_high": short_pred_high,
        "swing_pred_low": swing_pred_low,
        "swing_pred_high": swing_pred_high,
        "short_entry_low": entry_low,
        "short_entry_high": entry_high,
        "stop_loss": stop_loss,
        "tp1": tp1,
        "tp2": tp2,
        "rr_ratio": rr_ratio,
        "long_entry_1": long_entry_1,
        "long_entry_2": long_entry_2,
        "long_exit": long_exit,
        "pos_52w": round(pos_52w, 1),
        "h250": round(h250, 2),
        "l250": round(l250, 2),
    }


def analyze_stock(
    data: dict,
    macro_pulse: dict = None,
    stock_news: list = None,
    stock_news_score: float = 0.0,
) -> dict:
    df = data["df"]
    info = data.get("info") or {}
    div_yield = data.get("div_yield")

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    close = float(latest["Close"])
    prev_close = float(prev["Close"])
    chg_pct = ((close - prev_close) / prev_close * 100) if prev_close > 0 else 0.0
    vol_lots = int(round(float(latest["Volume"]) / 1000))
    vol_ratio = float(latest["VolRatio"])
    zones = calc_price_zones(df)

    dyn_weights = classify_dynamic_weights(
        code=data["code"],
        name=data["name"],
        info=info,
        macro_pulse=macro_pulse or {},
        stock_news=stock_news or [],
    )
    prob_5d = calc_5d_probability(
        df,
        macro_pulse or {},
        dyn_weights=dyn_weights,
        stock_news_score=stock_news_score,
    )
    tomorrow_pred = predict_next_day(
        df,
        symbol=data["symbol"],
        dyn_weights=dyn_weights,
        macro_pulse=macro_pulse or {},
        stock_news_score=stock_news_score,
    )

    # ================= A. 短線評分（1～20 交易日動能 + 60 日趨勢） =================
    s_score = 50
    s_details = []

    def add_s(item, horizon, val, pts, note):
        nonlocal s_score
        s_score += pts
        sign = f"+{pts}" if pts > 0 else str(pts)
        s_details.append({
            "短線因子": item,
            "觀察週期": horizon,
            "目前數值": val,
            "加減分": sign,
            "規則判讀": note,
        })

    ma5, ma20, ma60 = latest["MA5"], latest["MA20"], latest["MA60"]
    if pd.notna(ma5) and pd.notna(ma20) and pd.notna(ma60):
        if close > ma5 > ma20 > ma60:
            add_s("均線趨勢模板", "5 / 20 / 60 日", "四線多頭排列", 16, "短中均線同步向上，順勢交易最佳結構")
        elif close > ma20 and ma20 > ma60:
            add_s("均線趨勢模板", "20 / 60 日", "站穩月線與季線", 10, "波段多方架構完整，拉回可找買點")
        elif close > ma5 and close > ma20:
            add_s("均線趨勢模板", "5 / 20 日", "站上週線與月線", 6, "短線轉強翻多")
        elif close < ma5 < ma20 < ma60:
            add_s("均線趨勢模板", "5 / 20 / 60 日", "空頭排列", -16, "上方均線層層反壓，短線切忌接刀")
        elif close < ma20:
            add_s("均線趨勢模板", "20 日（月線）", "跌破月線", -10, "跌破短線生命線，偏弱整理")
        else:
            add_s("均線趨勢模板", "5～60 日", "均線糾結", 0, "方向待表態，等帶量突破")

    if chg_pct >= 1.5 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", "當日 vs 5 日均量", f"量比 {vol_ratio:.2f}x / 漲 {chg_pct:+.1f}%", 12, "明顯放量收紅，短線資金點火表態")
    elif chg_pct > 0 and vol_ratio >= 1.2:
        add_s("量價攻擊訊號", "當日 vs 5 日均量", f"量比 {vol_ratio:.2f}x", 6, "溫和價漲量增，買盤承接良好")
    elif chg_pct <= -2.0 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", "當日 vs 5 日均量", f"量比 {vol_ratio:.2f}x / 跌 {chg_pct:+.1f}%", -10, "爆量長黑，短線籌碼鬆動警訊")
    elif chg_pct < 0 and vol_ratio < 0.75:
        add_s("量價攻擊訊號", "當日 vs 5 日均量", f"縮量回測 {vol_ratio:.2f}x", 3, "量縮拉回，賣壓不重屬健康洗盤")
    else:
        add_s("量價攻擊訊號", "當日 vs 5 日均量", f"量比 {vol_ratio:.2f}x", 0, "量能平穩")

    k, d = float(latest["K"]), float(latest["D"])
    pk, pd_val = float(prev["K"]), float(prev["D"])
    if k > d and pk <= pd_val and k < 65:
        add_s("KD(9,3,3) 動能", "近 9 交易日", f"K:{k:.1f} / D:{d:.1f}", 10, "中低檔黃金交叉，短線起漲高勝率訊號")
    elif k > d and k < 80:
        add_s("KD(9,3,3) 動能", "近 9 交易日", f"K:{k:.1f} / D:{d:.1f}", 5, "KD 維持多方開口向上")
    elif k < d and pk >= pd_val and k > 70:
        add_s("KD(9,3,3) 動能", "近 9 交易日", f"K:{k:.1f} / D:{d:.1f}", -9, "高檔死亡交叉，短線留意獲利回吐")
    elif k < d:
        add_s("KD(9,3,3) 動能", "近 9 交易日", f"K:{k:.1f} / D:{d:.1f}", -4, "KD 開口向下偏弱")
    else:
        add_s("KD(9,3,3) 動能", "近 9 交易日", f"K:{k:.1f} / D:{d:.1f}", 2, "高檔強勢鈍化，以 5 日線移動停利")

    hist, phist = latest["MACD_HIST"], prev["MACD_HIST"]
    if pd.notna(hist) and pd.notna(phist):
        if hist > 0 and phist <= 0:
            add_s("MACD 柱狀體", "12 / 26 日雙均線", f"{hist:+.2f}", 9, "MACD 由綠翻紅，波段轉強確認")
        elif hist > 0 and hist > phist:
            add_s("MACD 柱狀體", "12 / 26 日雙均線", f"{hist:+.2f}", 6, "紅柱持續擴大，上攻力道延續")
        elif hist < 0 and hist < phist:
            add_s("MACD 柱狀體", "12 / 26 日雙均線", f"{hist:+.2f}", -7, "綠柱擴大，空方動能增強")
        else:
            add_s("MACD 柱狀體", "12 / 26 日雙均線", f"{hist:+.2f}", 0, "動能收斂觀察中")

    bias20 = latest["Bias20"]
    if pd.notna(bias20):
        if bias20 > 12:
            add_s("月線乖離風控", "近 20 交易日", f"乖離 {bias20:+.1f}%", -12, "短線正乖離過大，追高極易套牢，務必等回檔")
        elif 0 <= bias20 <= 5.5:
            add_s("月線乖離風控", "近 20 交易日", f"乖離 {bias20:+.1f}%", 6, "緊貼月線起漲區，停損好設、風報比極佳")
        elif bias20 < -10:
            add_s("月線乖離風控", "近 20 交易日", f"乖離 {bias20:+.1f}%", 3, "負乖離過大有短線跌深反彈機會，僅宜輕倉")
        else:
            add_s("月線乖離風控", "近 20 交易日", f"乖離 {bias20:+.1f}%", 0, "位階處於正常波動帶")

    if zones["rr_ratio"] >= 2.2:
        add_s("期望風報比", "ATR 14 日波幅", f"1 : {zones['rr_ratio']}", 5, "潛在獲利空間明顯大於停損風險")

    short_score = int(max(0, min(100, round(s_score))))

    if short_score >= 78 and pd.notna(bias20) and bias20 <= 10:
        short_action = "🔥 強勢推薦（順勢介入）"
    elif short_score >= 68 and pd.notna(bias20) and bias20 > 10:
        short_action = "⚠️ 強勢過熱（等拉回再買）"
    elif short_score >= 65:
        short_action = "✅ 偏多操作（回測支撐買）"
    elif short_score >= 50:
        short_action = "⏸️ 區間觀望（等待放量）"
    else:
        short_action = "🛑 偏弱避開（嚴守停損）"

    # ================= B. 長線評分（融入巴菲特六大價值心法 + 60~250 日安全邊際） =================
    l_score = 48
    l_details = []
    buffett_pass_list = []

    def add_l(item, pillar, val, pts, note):
        nonlocal l_score
        l_score += pts
        sign = f"+{pts}" if pts > 0 else str(pts)
        l_details.append({
            "長線因子": item,
            "巴菲特心法／週期": pillar,
            "目前數值": val,
            "加減分": sign,
            "規則判讀": note,
        })

    roe = info.get("returnOnEquity")
    if roe is not None:
        roe_pct = roe * 100
        if roe_pct >= 15:
            add_l("股東權益報酬率 (ROE)", "賺錢效率（近4季）", f"{roe_pct:.1f}%", 10, "符合巴菲特 ≥15% 黃金標準，資本回報率極優")
            buffett_pass_list.append(f"高ROE({roe_pct:.1f}%)")
        elif roe_pct >= 10:
            add_l("股東權益報酬率 (ROE)", "賺錢效率（近4季）", f"{roe_pct:.1f}%", 5, "ROE 穩健達標")
        else:
            add_l("股東權益報酬率 (ROE)", "賺錢效率（近4季）", f"{roe_pct:.1f}%", -5, "資本回報效率偏弱")

    gm = info.get("grossMargins")
    om = info.get("operatingMargins")
    if gm is not None or om is not None:
        gm_pct = (gm * 100) if gm is not None else None
        om_pct = (om * 100) if om is not None else None
        margin_text = " / ".join(
            ([f"毛利 {gm_pct:.1f}%"] if gm_pct is not None else [])
            + ([f"營益 {om_pct:.1f}%"] if om_pct is not None else [])
        )
        if (gm_pct is not None and gm_pct >= 40) or (om_pct is not None and om_pct >= 20):
            add_l("護城河獲利能力", "經濟護城河（定價權）", margin_text, 9, "高毛利／高營益率，具備強大品牌或技術護城河")
            buffett_pass_list.append("寬廣護城河高毛利")
        elif (gm_pct is not None and gm_pct >= 25) or (om_pct is not None and om_pct >= 12):
            add_l("護城河獲利能力", "經濟護城河（定價權）", margin_text, 5, "獲利率穩健，具一定產業競爭力")
        elif om_pct is not None and om_pct < 5 and not dyn_weights.get("is_financial"):
            add_l("護城河獲利能力", "經濟護城河（定價權）", margin_text, -4, "營業利益率偏薄，價格競爭壓力較大")

    dte = info.get("debtToEquity")
    if dte is not None and not dyn_weights.get("is_financial"):
        dte_pct = dte if dte > 5 else dte * 100
        if dte_pct <= 50:
            add_l("負債權益比 (D/E)", "低負債財務安全", f"{dte_pct:.1f}%", 7, "低負債堡壘型體質，抗景氣寒冬能力極強")
            buffett_pass_list.append("低負債穩健體質")
        elif dte_pct <= 100:
            add_l("負債權益比 (D/E)", "低負債財務安全", f"{dte_pct:.1f}%", 3, "負債比例合理可控")
        elif dte_pct > 180:
            add_l("負債權益比 (D/E)", "低負債財務安全", f"{dte_pct:.1f}%", -6, "財務槓桿偏高，升息或景氣反轉時壓力較大")

    fcf = info.get("freeCashflow")
    mcap = info.get("marketCap")
    if fcf is not None:
        if fcf > 0:
            if mcap and mcap > 0:
                fcf_yield = fcf / mcap * 100
                if fcf_yield >= 4.5:
                    add_l("自由現金流 (FCF)", "現金含金量（近4季）", f"FCF殖利率 {fcf_yield:.1f}%", 8, "本業產生充沛可支配現金，配息與再投資底氣足")
                    buffett_pass_list.append("充沛自由現金流")
                else:
                    add_l("自由現金流 (FCF)", "現金含金量（近4季）", f"正現金流（{fcf_yield:.1f}%）", 4, "自由現金流為正，獲利具備實質現金支撐")
                    buffett_pass_list.append("正向自由現金流")
            else:
                add_l("自由現金流 (FCF)", "現金含金量（近4季）", "自由現金流為正", 4, "本業現金流入大於資本支出")
        else:
            add_l("自由現金流 (FCF)", "現金含金量（近4季）", "自由現金流為負", -5, "資本支出高或現金流出，需持續追蹤回收狀況")

    pe = info.get("trailingPE")
    if pe is not None and pe > 0:
        if pe <= 15:
            add_l("本益比 (PE)", "安全邊際估值（近4季）", f"{pe:.1f} 倍", 8, "估值低於市場均值，具備充足安全邊際")
            buffett_pass_list.append(f"合理估值(PE {pe:.1f})")
        elif pe <= 22:
            add_l("本益比 (PE)", "安全邊際估值（近4季）", f"{pe:.1f} 倍", 4, "估值處於合理區間")
        elif pe > 35:
            add_l("本益比 (PE)", "安全邊際估值（近4季）", f"{pe:.1f} 倍", -7, "估值偏貴，安全邊際不足")

    if div_yield is not None:
        if div_yield >= 6.0:
            add_l("現金殖利率", "股息保護（近12個月）", f"{div_yield:.2f}%", 14, "高息保護傘極強，適合長抱複利")
        elif div_yield >= 4.5:
            add_l("現金殖利率", "股息保護（近12個月）", f"{div_yield:.2f}%", 9, "配息穩健優於大盤均值")
        elif div_yield >= 3.0:
            add_l("現金殖利率", "股息保護（近12個月）", f"{div_yield:.2f}%", 4, "具備基本股息緩衝")
        else:
            add_l("現金殖利率", "股息保護（近12個月）", f"{div_yield:.2f}%", -2, "偏成長型低配息，重資本利得")

    pos_52w = zones["pos_52w"]
    if 15 <= pos_52w <= 45:
        add_l("52週價格位階", "安全邊際（近250日）", f"{pos_52w:.1f}%（低檔區）", 12, "處於近一年相對低基期，符合買低安全邊際")
        buffett_pass_list.append("低位階安全邊際")
    elif 45 < pos_52w <= 70:
        add_l("52週價格位階", "安全邊際（近250日）", f"{pos_52w:.1f}%（中段區）", 5, "處於合理成長區間，適合定期定額")
    elif pos_52w > 88:
        add_l("52週價格位階", "安全邊際（近250日）", f"{pos_52w:.1f}%（高檔區）", -9, "接近一年新高，長線不建議大筆追買")
    elif pos_52w < 15:
        add_l("52週價格位階", "安全邊際（近250日）", f"{pos_52w:.1f}%（破底區）", -3, "接近一年低點，確認基本面無虞後分批接")
    else:
        add_l("52週價格位階", "安全邊際（近250日）", f"{pos_52w:.1f}%（中高檔）", 0, "位階略偏高，建議逢回再加碼")

    ma240 = latest["MA240"]
    bias60 = latest["Bias60"]
    if pd.notna(ma240):
        bias240 = latest["Bias240"]
        if -5 <= bias240 <= 12:
            add_l("年線成本位階", "長期趨勢（240日年線）", f"乖離 {bias240:+.1f}%", 8, "股價貼近年線平均成本，長線布局勝率高")
        elif bias240 > 25:
            add_l("年線成本位階", "長期趨勢（240日年線）", f"乖離 {bias240:+.1f}%", -9, "大幅高於年線成本，長線獲利了結賣壓較重")
        elif bias240 < -15:
            add_l("年線成本位階", "長期趨勢（240日年線）", f"乖離 {bias240:+.1f}%", -4, "跌深遠離年線，適合左側分批觀察")
        else:
            add_l("年線成本位階", "長期趨勢（240日年線）", f"乖離 {bias240:+.1f}%", 3, "維持長線多頭軌道")
    elif pd.notna(bias60):
        if -8 <= bias60 <= 5:
            add_l("季線成本位階", "中期趨勢（60日季線）", f"乖離 {bias60:+.1f}%", 6, "貼近季線附近，適合分批布局")

    rsi = float(latest["RSI14"])
    if rsi <= 42:
        add_l("RSI(14) 逆向買點", "別人恐懼我貪婪（14日）", f"{rsi:.1f}", 7, "市場情緒偏冷，巴菲特式分批低接良機")
    elif rsi <= 60:
        add_l("RSI(14) 逆向買點", "情緒溫度（14日）", f"{rsi:.1f}", 3, "情緒平穩，按紀律定期定額")
    elif rsi >= 75:
        add_l("RSI(14) 逆向買點", "別人貪婪我恐懼（14日）", f"{rsi:.1f}", -7, "市場過熱，暫停單筆追價")

    ann_vol = float(df["Close"].pct_change().tail(60).std() * np.sqrt(252) * 100)
    if pd.notna(ann_vol):
        if ann_vol <= 22:
            add_l("年化波動穩健度", "長期持有體驗（60日）", f"{ann_vol:.1f}%", 6, "走勢抗震穩健，適合長期複利持有")
        elif ann_vol >= 45:
            add_l("年化波動穩健度", "長期持有體驗（60日）", f"{ann_vol:.1f}%", -5, "股性劇烈震盪，務必控管倉位")

    long_score = int(max(0, min(100, round(l_score))))

    if long_score >= 76:
        long_action = "💎 強烈推薦（符合巴菲特價值＆黃金低接區）"
    elif long_score >= 64:
        long_action = "🌱 推薦長抱（體質穩健，適合定期定額）"
    elif long_score >= 50:
        long_action = "⚖️ 中性持有（等待更佳安全邊際）"
    else:
        long_action = "⚠️ 暫緩長線（估值偏高或體質／位階偏弱）"

    total_score = int(round(short_score * 0.5 + long_score * 0.5))

    return {
        "code": data["code"],
        "symbol": data["symbol"],
        "name": data["name"],
        "date": df.index[-1].strftime("%Y-%m-%d"),
        "close": round(close, 2),
        "chg_pct": round(chg_pct, 2),
        "vol_lots": vol_lots,
        "vol_ratio": round(vol_ratio, 2),
        "div_yield": round(div_yield, 2) if div_yield is not None else None,
        "short_score": short_score,
        "short_action": short_action,
        "short_details": s_details,
        "long_score": long_score,
        "long_action": long_action,
        "long_details": l_details,
        "buffett_pass_list": buffett_pass_list,
        "total_score": total_score,
        "zones": zones,
        "prob_5d": prob_5d,
        "tomorrow_pred": tomorrow_pred,
        "dyn_weights": dyn_weights,
    }


def plot_prob_bar(up_prob: float, down_prob: float):
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=["5日漲跌機率"],
            x=[up_prob],
            name=f"上升率 {up_prob:.1f}%",
            orientation="h",
            marker_color="#ef5350",
            text=f"📈 上升率 {up_prob:.1f}%",
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(color="white", size=14),
        )
    )
    fig.add_trace(
        go.Bar(
            y=["5日漲跌機率"],
            x=[down_prob],
            name=f"下跌率 {down_prob:.1f}%",
            orientation="h",
            marker_color="#26a69a",
            text=f"📉 下跌率 {down_prob:.1f}%",
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(color="white", size=14),
        )
    )
    fig.update_layout(
        barmode="stack",
        height=95,
        margin=dict(l=5, r=5, t=10, b=10),
        xaxis=dict(range=[0, 100], showticklabels=False, showgrid=False),
        yaxis=dict(showticklabels=False),
        showlegend=False,
    )
    return fig


def plot_advanced_kline(df: pd.DataFrame, title: str, zones: dict, tomorrow_pred: dict = None):
    df_plot = df.tail(85).copy()
    dates = list(df_plot.index.strftime("%m/%d"))
    vol_colors = [
        "#ef5350" if c >= o else "#26a69a"
        for c, o in zip(df_plot["Close"], df_plot["Open"])
    ]

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.74, 0.26],
    )

    fig.add_trace(
        go.Candlestick(
            x=dates,
            open=df_plot["Open"],
            high=df_plot["High"],
            low=df_plot["Low"],
            close=df_plot["Close"],
            name="歷史K線",
            increasing_line_color="#ef5350",
            decreasing_line_color="#26a69a",
        ),
        row=1,
        col=1,
    )

    if df_plot["BB_UP"].notna().any():
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=df_plot["BB_UP"],
                mode="lines",
                name="布林上軌",
                line=dict(width=1, color="rgba(150,150,150,0.45)", dash="dot"),
            ),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=df_plot["BB_LOW"],
                mode="lines",
                name="布林下軌",
                line=dict(width=1, color="rgba(150,150,150,0.45)", dash="dot"),
            ),
            row=1,
            col=1,
        )

    for col, color, name in [
        ("MA5", "#ff9800", "MA5"),
        ("MA20", "#2196f3", "MA20"),
        ("MA60", "#9c27b0", "MA60"),
    ]:
        if df_plot[col].notna().any():
            fig.add_trace(
                go.Scatter(
                    x=dates,
                    y=df_plot[col],
                    mode="lines",
                    name=name,
                    line=dict(width=1.4, color=color),
                ),
                row=1,
                col=1,
            )

    y_min_all = float(df_plot["Low"].min())
    y_max_all = float(df_plot["High"].max())

    if tomorrow_pred:
        next_x = "明日預測"
        p_open = tomorrow_pred["pred_open"]
        p_high = tomorrow_pred["pred_high"]
        p_low = tomorrow_pred["pred_low"]
        p_close = tomorrow_pred["pred_close"]
        p_color = tomorrow_pred["color"]
        p_label = tomorrow_pred["label"]
        p_chg = tomorrow_pred["pred_chg_pct"]
        p_dir = tomorrow_pred["direction"]

        fig.add_trace(
            go.Candlestick(
                x=[next_x],
                open=[p_open],
                high=[p_high],
                low=[p_low],
                close=[p_close],
                name=f"明日預測({tomorrow_pred['short_tag']})",
                increasing=dict(
                    line=dict(color="#ef5350", width=2),
                    fillcolor="rgba(239, 83, 80, 0.35)",
                ),
                decreasing=dict(
                    line=dict(color="#26a69a", width=2),
                    fillcolor="rgba(38, 166, 154, 0.35)",
                ),
                showlegend=True,
            ),
            row=1,
            col=1,
        )

        if p_dir == "up":
            marker_y = p_high * 1.006
            ay_shift = -34
        elif p_dir == "down":
            marker_y = p_low * 0.994
            ay_shift = 34
        else:
            marker_y = p_close
            ay_shift = -32

        fig.add_trace(
            go.Scatter(
                x=[next_x],
                y=[marker_y],
                mode="markers",
                name=f"預測標記：{tomorrow_pred['short_tag']}",
                marker=dict(
                    symbol=tomorrow_pred["symbol_shape"],
                    size=15,
                    color=p_color,
                    line=dict(color="white", width=1.5),
                ),
                showlegend=False,
            ),
            row=1,
            col=1,
        )

        fig.add_annotation(
            x=next_x,
            y=marker_y,
            text=f"<b>{p_label} ({p_chg:+.1f}%)<br>預估 {p_close}</b>",
            showarrow=True,
            arrowhead=2,
            arrowsize=1.1,
            arrowwidth=1.6,
            arrowcolor=p_color,
            ax=-36,
            ay=ay_shift,
            bgcolor=p_color,
            bordercolor="white",
            borderwidth=1.2,
            borderpad=4,
            font=dict(color="white", size=11),
            row=1,
            col=1,
        )

        y_min_all = min(y_min_all, p_low * 0.985)
        y_max_all = max(y_max_all, p_high * 1.015)

    fig.add_hline(
        y=zones["tp1"],
        line_dash="dash",
        line_color="#ef5350",
        line_width=1.1,
        annotation_text=f"出手參考 {zones['tp1']}",
        annotation_position="top left",
        row=1,
        col=1,
    )
    fig.add_hline(
        y=zones["short_entry_high"],
        line_dash="dash",
        line_color="#ff9800",
        line_width=1.1,
        annotation_text=f"入手參考 {zones['short_entry_high']}",
        annotation_position="bottom left",
        row=1,
        col=1,
    )
    fig.add_hline(
        y=zones["stop_loss"],
        line_dash="dot",
        line_color="#26a69a",
        line_width=1.1,
        annotation_text=f"停損防守 {zones['stop_loss']}",
        annotation_position="bottom right",
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Bar(x=dates, y=df_plot["Volume"], name="成交量", marker_color=vol_colors, showlegend=False),
        row=2,
        col=1,
    )

    y_pad = (y_max_all - y_min_all) * 0.08
    fig.update_yaxes(range=[max(0.01, y_min_all - y_pad), y_max_all + y_pad], row=1, col=1)

    fig.update_layout(
        title=title,
        height=520,
        margin=dict(l=8, r=12, t=44, b=10),
        xaxis_rangeslider_visible=False,
        hovermode="x unified",
        dragmode=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    )
    fig.update_xaxes(type="category", nticks=6)
    return fig


# ================= 初始化自選股網址記憶狀態 =================
_init_watchlist_state()

# ================= 主畫面介面 =================
h1, h2 = st.columns([4, 1])
with h1:
    st.title("📈 台股巴菲特價值＆明日 K 線預測系統")
with h2:
    if st.button("🔄 更新即時資料", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

tab_daily, tab_single, tab_watch, tab_vol = st.tabs([
    "📅 每日台股全市場排行",
    "🎯 個股診斷＆明日K線標記",
    "⭐ 自選股短長線排行",
    "📊 全市場成交量＆資金排行",
])

with st.spinner("載入證交所每日行情與當天全球市場風向..."):
    daily_df, daily_date = fetch_daily_twse_full()
    macro_pulse = fetch_global_market_pulse()

# ----------------- Tab 1: 每日台股全市場排行 -----------------
with tab_daily:
    date_label = f"（資料日期：{daily_date}）" if daily_date else ""
    st.markdown(f"### 📅 每日台股全市場綜合排行 {date_label}")

    q_map = macro_pulse.get("quotes", {})
    if q_map:
        g_cols = st.columns(min(len(q_map), 6))
        for idx, (sym, q) in enumerate(list(q_map.items())[:6]):
            g_cols[idx].metric(q["name"], f"{q['price']}", f"{q['chg_pct']:+.2f}%")

    if daily_df.empty:
        st.warning("目前暫時無法連線證交所 OpenAPI（盤後資料更新或網路忙碌），請稍後點右上角「更新即時資料」。")
    else:
        min_lots = st.slider("過濾低量冷門股（今日最低成交張數）", min_value=0, max_value=5000, value=500, step=100)
        liquid_df = daily_df[daily_df["成交張數"] >= min_lots].copy()

        d_sub1, d_sub2, d_sub3, d_sub4 = st.tabs([
            "🏆 每日綜合強勢 Top 30",
            "🔥 每日短線動能 Top 30",
            "💎 每日長線價值 Top 30",
            "🚀 每日漲幅排行 Top 30",
        ])

        cols_daily = [
            "代號", "名稱", "收盤價", "漲跌幅(%)", "每日綜合分",
            "每日動能分", "每日價值分", "月均乖離(%)", "殖利率(%)", "本益比", "成交張數", "成交金額(億)"
        ]

        with d_sub1:
            top_comp = liquid_df.sort_values(["每日綜合分", "成交金額(億)"], ascending=False).head(30)
            st.dataframe(top_comp[cols_daily], use_container_width=True, hide_index=True)

        with d_sub2:
            top_mom = liquid_df.sort_values(["每日動能分", "漲跌幅(%)"], ascending=False).head(30)
            st.dataframe(top_mom[cols_daily], use_container_width=True, hide_index=True)

        with d_sub3:
            top_val_stock = liquid_df.sort_values(["每日價值分", "殖利率(%)"], ascending=False).head(30)
            st.dataframe(top_val_stock[cols_daily], use_container_width=True, hide_index=True)

        with d_sub4:
            top_gain = liquid_df.sort_values(["漲跌幅(%)", "成交金額(億)"], ascending=False).head(30)
            st.dataframe(top_gain[cols_daily], use_container_width=True, hide_index=True)

        st.divider()
        st.markdown("#### 🔍 針對「今日綜合強勢 Top 20」計算明日走勢標記、5日漲跌機率＆買賣價")
        if st.button("⚡ 一鍵深度計算今日 Top 20（含明日預測與動態比重）", type="primary", use_container_width=True):
            top20_df = liquid_df.sort_values(["每日綜合分", "成交金額(億)"], ascending=False).head(20)
            top20_codes = tuple(top20_df["代號"].tolist())
            name_pairs = tuple(zip(top20_df["代號"], top20_df["名稱"]))

            with st.spinner("正在抓取歷史 K 線與計算明日預測標記..."):
                batch_top20 = fetch_batch_scan(top20_codes, name_pairs)
                deep_rows = []
                for c in top20_codes:
                    d = batch_top20.get(c)
                    if not d:
                        continue
                    r = analyze_stock(d, macro_pulse=macro_pulse)
                    z = r["zones"]
                    p5 = r["prob_5d"]
                    tm = r["tomorrow_pred"]
                    dw = r["dyn_weights"]
                    deep_rows.append(
                        {
                            "代號": r["code"],
                            "名稱": r["name"],
                            "收盤價": r["close"],
                            "明日預測": f"{tm['label']} ({tm['pred_chg_pct']:+.1f}%)",
                            "明日預估價": tm["pred_close"],
                            "5日上升率(%)": p5["up_prob"],
                            "短線分": r["short_score"],
                            "推薦入手區": f"{z['short_entry_low']}~{z['short_entry_high']}",
                            "推薦出手價": z["tp1"],
                            "紀律停損價": z["stop_loss"],
                            "長線分": r["long_score"],
                            "K線:消息比重": dw["short_ratio"],
                        }
                    )
                if deep_rows:
                    st.session_state["daily_top20_deep"] = pd.DataFrame(deep_rows)

        if "daily_top20_deep" in st.session_state:
            st.dataframe(
                st.session_state["daily_top20_deep"].sort_values("5日上升率(%)", ascending=False),
                use_container_width=True,
                hide_index=True,
            )

# ----------------- Tab 2: 個股深度診斷與明日 K 線標記 -----------------
with tab_single:
    code_input = st.text_input(
        "輸入台股／ETF／美股代號（例如：2330、00878、0050、2603、2881、NVDA）",
        value="2330",
    )

    if code_input:
        name_hint = None
        clean_c = code_input.strip().upper().replace(".TW", "").replace(".TWO", "")
        if not daily_df.empty and clean_c in set(daily_df["代號"]):
            name_hint = daily_df.loc[daily_df["代號"] == clean_c, "名稱"].iloc[0]

        with st.spinner("正在整合 K 線指標、巴菲特基本面與當天全球消息..."):
            stock_data = fetch_stock_data(code_input, name_hint=name_hint)
            s_name = stock_data["name"] if stock_data else (name_hint or clean_c)
            stock_news, stock_news_score = fetch_stock_news(clean_c, s_name)

        if not stock_data:
            st.error(f"找不到代號「{code_input}」，請確認是否輸入正確（上櫃股可直接輸入 4 碼）。")
        else:
            res = analyze_stock(
                stock_data,
                macro_pulse=macro_pulse,
                stock_news=stock_news,
                stock_news_score=stock_news_score,
            )
            z = res["zones"]
            p5 = res["prob_5d"]
            tm = res["tomorrow_pred"]
            dw = res["dyn_weights"]

            title_c1, title_c2 = st.columns([4, 1])
            with title_c1:
                st.subheader(f"{res['name']}（{res['symbol']}） ｜ 資料日期：{res['date']}")
            with title_c2:
                already_in = res["code"] in st.session_state["watchlist_codes"]
                if already_in:
                    st.button("✅ 已在自選股", disabled=True, use_container_width=True, key="in_wl_btn")
                else:
                    st.button(
                        "⭐ 加入自選股",
                        use_container_width=True,
                        key="add_wl_from_single",
                        on_click=_cb_add_from_single,
                        args=(res["code"],),
                    )

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("最新收盤／成交價", f"{res['close']}", f"{res['chg_pct']:+.2f}%")
            c2.metric("🔮 明日預測標記", tm["label"], f"{tm['pred_chg_pct']:+.2f}%（預估 {tm['pred_close']}）")
            c3.metric("🔥 短線評分（1~20日）", f"{res['short_score']} / 100")
            c4.metric("💎 長線評分（巴菲特價值）", f"{res['long_score']} / 100")

            fig = plot_advanced_kline(
                stock_data["df"],
                f"{res['name']}（{res['symbol']}）K 線走勢與【明日預測：{tm['label']}】標記",
                z,
                tomorrow_pred=tm,
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.caption(f"🔮 **明日 K 線預測依據**：{tm['reason_summary']}（預估明日區間：{tm['pred_low']} ～ {tm['pred_high']}）")

            st.markdown("### 🎲 未來 5 個交易日上升率 vs 下跌率評估（自動動態比重）")
            st.caption(
                f"🤖 **自動判定族群**：`{dw['group_name']}` ｜ "
                f"**自動偵測時機**：{dw['timing_label']} ｜ "
                f"**套用比重（K線 ： 全球消息）**：**`{dw['ratio_text']}`**"
            )

            pb1, pb2, pb3, pb4 = st.columns(4)
            pb1.metric("📈 5日上升率", f"{p5['up_prob']:.1f}%", f"大漲(>3%)機率 {p5['strong_up_prob']:.1f}%")
            pb2.metric("📉 5日下跌率", f"{p5['down_prob']:.1f}%", f"急跌(<-3%)機率 {p5['strong_down_prob']:.1f}%", delta_color="inverse")
            pb3.metric(f"K線趨勢勝率（{int(dw['tech_weight']*100)}%）", f"{p5['tech_prob']:.1f}%", f"相似型態勝率 {p5['hist_win_rate']:.1f}%")
            pb4.metric(f"全球＆消息傾向（{int(dw['global_weight']*100)}%）", f"{p5['global_prob']:.1f}%", f"全球指數分 {p5['macro_score']:+.1f}")

            st.plotly_chart(plot_prob_bar(p5["up_prob"], p5["down_prob"]), use_container_width=True, config={"displayModeBar": False})
            st.warning(f"**5 日機率綜合研判：{p5['verdict']}** ｜ 預期 5 日波動區間：約 **{p5['expected_5d_ret'] - p5['sigma_5d']:+.1f}% ～ {p5['expected_5d_ret'] + p5['sigma_5d']:+.1f}%**")

            with st.expander("📰 查看評估採用的【當天全球財經消息】與【個股新聞】依據", expanded=False):
                n_col1, n_col2 = st.columns(2)
                with n_col1:
                    st.markdown("**🌍 當天全球股市與財經頭條**")
                    g_news = macro_pulse.get("global_news", [])
                    if g_news:
                        st.dataframe(
                            pd.DataFrame([{"情緒": x["tag"], "新聞標題": x["title"]} for x in g_news]),
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.caption("暫無全球新聞 RSS 資料，目前以費半／那指／台積電 ADR 即時報價為主。")
                with n_col2:
                    st.markdown(f"**🏢 {res['name']} 近期相關消息**")
                    if stock_news:
                        st.dataframe(
                            pd.DataFrame([{"情緒": x["tag"], "新聞標題": x["title"]} for x in stock_news]),
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.caption("近兩日無重大個股獨立新聞，消息面採中性權重。")

            rec1, rec2 = st.columns(2)
            with rec1:
                st.info(f"**短線操作推薦：{res['short_action']}**")
            with rec2:
                st.success(f"**長線操作推薦：{res['long_action']}**")

            if res["buffett_pass_list"]:
                st.caption("🏛️ **已通過的巴菲特價值心法指標**：" + " ｜ ".join(f"✅ {x}" for x in res["buffett_pass_list"]))

            st.markdown("### 💰 推薦入手價／出手價 ＆ 高低點區間預測")
            p_col1, p_col2 = st.columns(2)

            with p_col1:
                st.markdown("**⚡ 短線波段作戰計畫（1～4 週）**")
                short_plan_df = pd.DataFrame([
                    {"項目": "推薦入手價區間", "參考價位": f"{z['short_entry_low']} ～ {z['short_entry_high']}", "操作原則": "拉回支撐分批接，不追過熱長紅"},
                    {"項目": "第一出手價（減碼）", "參考價位": f"{z['tp1']}", "操作原則": "達短線壓力區可先獲利了結一半"},
                    {"項目": "第二出手價（目標）", "參考價位": f"{z['tp2']}", "操作原則": "波段延伸目標，或改用 5 日線移動停利"},
                    {"項目": "紀律停損防守價", "參考價位": f"{z['stop_loss']}", "操作原則": f"跌破務必執行風控（預估風報比 1:{z['rr_ratio']}）"},
                ])
                st.dataframe(short_plan_df, use_container_width=True, hide_index=True)

            with p_col2:
                st.markdown("**🛡️ 長線巴菲特安全邊際與區間預估**")
                long_plan_df = pd.DataFrame([
                    {"項目": "預估短線區間（5日）", "參考價位": f"低 {z['short_pred_low']} ～ 高 {z['short_pred_high']}", "模型依據": f"ATR({z['atr']}) + 樞紐點模型"},
                    {"項目": "預估波段區間（20日）", "參考價位": f"低 {z['swing_pred_low']} ～ 高 {z['swing_pred_high']}", "模型依據": "布林通道 + 20日高低位階"},
                    {"項目": "長線分批入手價", "參考價位": f"首批 {z['long_entry_1']} ／ 甜甜價 {z['long_entry_2']}", "模型依據": "季線／年線與斐波那契安全邊際"},
                    {"項目": "長線獲利出手區", "參考價位": f"{z['long_exit']} 以上", "模型依據": f"年線過熱區（目前52週位階 {z['pos_52w']}%）"},
                ])
                st.dataframe(long_plan_df, use_container_width=True, hide_index=True)

            d_tab1, d_tab2 = st.tabs(["📋 短線加減分明細", "🏛️ 長線巴菲特價值加減分明細"])
            with d_tab1:
                st.dataframe(pd.DataFrame(res["short_details"]), use_container_width=True, hide_index=True)
            with d_tab2:
                st.dataframe(pd.DataFrame(res["long_details"]), use_container_width=True, hide_index=True)

# ----------------- Tab 3: 自選股短長線排行（網址記憶版） -----------------
with tab_watch:
    src_badge = "🔗 已從專屬記憶網址載入" if st.session_state.get("wl_from_url") else "📋 目前為預設清單"
    st.markdown(f"### ⭐ 我的自選股清單（共 **{len(st.session_state['watchlist_codes'])}** 檔 ｜ {src_badge}）")

    if st.session_state.get("wl_notice"):
        st.success(st.session_state.pop("wl_notice"))

    # 1. 快速加入
    add_c1, add_c2 = st.columns([3, 1])
    with add_c1:
        st.text_input(
            "輸入股票代號快速加入（可一次輸入多檔，用空白或逗號隔開）",
            placeholder="例如：2409 2383 006208",
            key="quick_add_input",
        )
    with add_c2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button("➕ 加入並記憶", use_container_width=True, on_click=_cb_quick_add)

    # 2. 快速移除（手機免手動刪逗號）
    rem_c1, rem_c2 = st.columns([3, 1])
    with rem_c1:
        st.multiselect(
            "點選想移除的自選股代號",
            options=st.session_state["watchlist_codes"],
            key="quick_remove_select",
            placeholder="需要刪除股票時點這裡選取...",
        )
    with rem_c2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button("🗑️ 移除選取", use_container_width=True, on_click=_cb_quick_remove)

    # 3. 完整文字編輯框
    st.text_area(
        "完整自選股清單（也可直接編輯文字，改完請點下方按鈕儲存並掃描）",
        key="watchlist_editor",
        height=82,
    )

    btn_c1, btn_c2 = st.columns([3, 1])
    with btn_c1:
        st.button(
            "💾 儲存清單並掃描排行（含明日預測標記）",
            type="primary",
            use_container_width=True,
            on_click=_cb_save_and_scan,
        )
    with btn_c2:
        st.button("↩️ 恢復預設 28 檔", use_container_width=True, on_click=_cb_reset_default)

    st.info(
        "📌 **手機永久記憶步驟**：每次增減股票後，系統會自動把你的清單寫入目前網址列（後方出現 `?wl=...`）。\n"
        "增減完成後，只要點手機瀏覽器右上角 **「⋮」→「加到主畫面」**（或加入書籤），之後都從那個**新圖示**開啟，自選股就會永久記住不會再消失！"
    )

    if st.session_state.pop("trigger_watch_scan", False):
        codes = tuple(st.session_state["watchlist_codes"])
        name_pairs = ()
        if not daily_df.empty:
            sub_names = daily_df[daily_df["代號"].isin(codes)]
            name_pairs = tuple(zip(sub_names["代號"], sub_names["名稱"]))

        with st.spinner(f"正在掃描 {len(codes)} 檔自選股並計算明日 K 線預測..."):
            batch_data = fetch_batch_scan(codes, name_pairs)
            rows = []
            for code, d in batch_data.items():
                r = analyze_stock(d, macro_pulse=macro_pulse)
                z = r["zones"]
                p5 = r["prob_5d"]
                tm = r["tomorrow_pred"]
                dw = r["dyn_weights"]
                rows.append(
                    {
                        "代號": r["code"],
                        "名稱": r["name"],
                        "最新價": r["close"],
                        "漲跌(%)": r["chg_pct"],
                        "明日預測": f"{tm['label']} ({tm['pred_chg_pct']:+.1f}%)",
                        "明日預估價": tm["pred_close"],
                        "5日上升率(%)": p5["up_prob"],
                        "5日下跌率(%)": p5["down_prob"],
                        "短線分": r["short_score"],
                        "短線建議": r["short_action"],
                        "長線分": r["long_score"],
                        "長線建議": r["long_action"],
                        "總分": r["total_score"],
                        "推薦入手": f"{z['short_entry_low']}~{z['short_entry_high']}",
                        "推薦出手": z["tp1"],
                        "紀律停損": z["stop_loss"],
                        "長線甜甜價": z["long_entry_2"],
                        "K線:消息比重": dw["short_ratio"],
                        "量比": r["vol_ratio"],
                        "成交張數": r["vol_lots"],
                    }
                )

        if rows:
            st.session_state["df_rank"] = pd.DataFrame(rows)
        else:
            st.warning("未抓到有效資料，請稍後再試或檢查代號。")

    if "df_rank" in st.session_state:
        df_rank = st.session_state["df_rank"]
        r_tab1, r_tab2, r_tab3, r_tab4 = st.tabs([
            "🔮 明日預測＆5日上升率",
            "🔥 短線推薦排行",
            "💎 長線價值排行",
            "🏆 綜合總分排行",
        ])

        with r_tab1:
            cols_p = ["代號", "名稱", "最新價", "明日預測", "明日預估價", "5日上升率(%)", "5日下跌率(%)", "推薦入手", "推薦出手", "紀律停損"]
            st.dataframe(
                df_rank.sort_values("5日上升率(%)", ascending=False)[cols_p],
                use_container_width=True,
                hide_index=True,
            )

        with r_tab2:
            cols_s = ["代號", "名稱", "最新價", "明日預測", "短線分", "5日上升率(%)", "短線建議", "推薦入手", "推薦出手", "紀律停損"]
            st.dataframe(
                df_rank.sort_values(["短線分", "5日上升率(%)"], ascending=False)[cols_s],
                use_container_width=True,
                hide_index=True,
            )

        with r_tab3:
            cols_l = ["代號", "名稱", "最新價", "漲跌(%)", "長線分", "長線建議", "長線甜甜價", "推薦出手"]
            st.dataframe(
                df_rank.sort_values(["長線分", "總分"], ascending=False)[cols_l],
                use_container_width=True,
                hide_index=True,
            )

        with r_tab4:
            cols_all = ["代號", "名稱", "總分", "短線分", "長線分", "明日預測", "5日上升率(%)", "最新價", "漲跌(%)"]
            st.dataframe(
                df_rank.sort_values("總分", ascending=False)[cols_all],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.caption("👆 點擊上方「💾 儲存清單並掃描排行」，即可產生自選股的明日預測標記、5 日上升率與短長線排行榜。")

# ----------------- Tab 4: 全市場成交量＆資金排行 -----------------
with tab_vol:
    st.markdown("### 📊 台灣上市全市場交易量與大資金流向排行")
    v_tab1, v_tab2, v_tab3 = st.tabs([
        "🔥 全市場成交張數 Top 20",
        "💵 全市場成交金額（資金流向）Top 20",
        "⚡ 自選池爆量倍數（量比）排行",
    ])

    cols_vol = ["代號", "名稱", "收盤價", "漲跌幅(%)", "成交張數", "成交金額(億)", "每日動能分", "每日價值分"]

    with v_tab1:
        if not daily_df.empty:
            st.dataframe(
                daily_df.sort_values("成交張數", ascending=False).head(20)[cols_vol],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.warning("目前暫時無法連線證交所 OpenAPI。")

    with v_tab2:
        if not daily_df.empty:
            st.caption("成交金額代表大資金與機構法人真正集中的主流焦點股")
            st.dataframe(
                daily_df.sort_values("成交金額(億)", ascending=False).head(20)[cols_vol],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.warning("目前暫時無法連線證交所 OpenAPI。")

    with v_tab3:
        if "df_rank" in st.session_state:
            cols_v = ["代號", "名稱", "最新價", "明日預測", "量比", "成交張數", "5日上升率(%)"]
            st.dataframe(
                st.session_state["df_rank"].sort_values("量比", ascending=False)[cols_v],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("請先到「⭐ 自選股短長線排行」按一次掃描，即可查看自選股爆量倍數排行。")

st.caption("⚠️ 免責聲明：本系統所有評分、巴菲特價值指標、明日 K 線預測標記與進出價位均由公開歷史價格、技術指標與新聞關鍵字模型推算，僅供量化研究與紀律輔助參考，投資前請務必獨立評估並嚴格控管風險。")
