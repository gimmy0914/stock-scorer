import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import math
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="台股全方位量化篩選＆法人資金分析系統",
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

# 10 大台股主流族群代表成分股（供「法人資金流向」分析）
SECTOR_GROUPS = {
    "AI 伺服器": ["2382", "3231", "6669", "2317", "2356", "2376", "2357", "3706"],
    "PCB 載板": ["3037", "2368", "2383", "6274", "8046", "3189", "4958", "2313"],
    "散熱模組": ["3017", "3324", "3653", "2421", "6230", "3483", "3013"],
    "電源供應": ["2308", "2301", "6412", "3078", "2385", "6121"],
    "半導體設備": ["3131", "3583", "6187", "3413", "6640", "5536", "6139", "2404"],
    "IC 設計": ["2454", "3034", "2379", "3661", "3443", "5274", "3529", "4961", "6415"],
    "記憶體": ["2408", "2344", "2337", "8299", "3260", "4967"],
    "航運": ["2603", "2609", "2615", "2618", "2610", "2606", "2637"],
    "金融": ["2881", "2882", "2891", "2884", "2886", "2885", "2883", "2892", "5880"],
    "重電綠能": ["1519", "1513", "1514", "1503", "1504", "1609", "1605"],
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

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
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

    if "finmind_token" not in st.session_state:
        st.session_state["finmind_token"] = ""


def _sync_watchlist(new_codes: list, notice: str = ""):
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
    s = str(val).replace(",", "").replace("X", "").replace("+", "").replace("%", "").strip()
    if s in ("", "--", "-", "N/A", "null", "None", "nan"):
        return default
    try:
        v = float(s)
        return default if (math.isnan(v) or math.isinf(v)) else v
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


def _find_col_idx(fields: list, include_words: list, exclude_words: list = None):
    exclude_words = exclude_words or []
    for i, f in enumerate(fields):
        f_str = str(f)
        if all(w in f_str for w in include_words) and not any(ex in f_str for ex in exclude_words):
            return i
    return None


# ==============================================================================
#  模組一：全市場上市＋上櫃近 10 日三大法人買賣超＆最新月營收（供嚴選篩選＆族群資金流向）
# ==============================================================================

def _fetch_twse_t86_day(dt: datetime) -> pd.DataFrame:
    """抓取指定日期的上市（TWSE）三大法人買賣超（單位：張）"""
    ymd = dt.strftime("%Y%m%d")
    url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALLBUT0999&response=json"
    try:
        resp = requests.get(url, timeout=8, headers=HTTP_HEADERS)
        if resp.status_code != 200:
            return pd.DataFrame()
        js = resp.json()
        if js.get("stat") != "OK" or not js.get("data"):
            return pd.DataFrame()

        fields = js.get("fields", [])
        idx_code = _find_col_idx(fields, ["證券代號"])
        idx_name = _find_col_idx(fields, ["證券名稱"])
        idx_f1 = _find_col_idx(fields, ["外陸資買賣超"], ["自營商"])
        idx_f2 = _find_col_idx(fields, ["外資自營商買賣超"])
        idx_it = _find_col_idx(fields, ["投信買賣超"])
        idx_dl = _find_col_idx(fields, ["自營商買賣超"], ["自行", "避險", "外資"])
        idx_tot = _find_col_idx(fields, ["三大法人買賣超"])

        if idx_code is None:
            idx_code, idx_name = 0, 1
        if idx_f1 is None:
            idx_f1 = 4
        if idx_it is None:
            idx_it = 10

        rows = []
        date_str = dt.strftime("%Y-%m-%d")
        for r in js["data"]:
            code = str(r[idx_code]).strip()
            if not (len(code) == 4 and code.isdigit()):
                continue
            f1 = _to_float(r[idx_f1], 0.0) if idx_f1 is not None and idx_f1 < len(r) else 0.0
            f2 = _to_float(r[idx_f2], 0.0) if idx_f2 is not None and idx_f2 < len(r) else 0.0
            it = _to_float(r[idx_it], 0.0) if idx_it is not None and idx_it < len(r) else 0.0
            dl = _to_float(r[idx_dl], 0.0) if idx_dl is not None and idx_dl < len(r) else 0.0
            tot = _to_float(r[idx_tot], f1 + f2 + it + dl) if idx_tot is not None and idx_tot < len(r) else (f1 + f2 + it + dl)

            rows.append({
                "date": date_str,
                "code": code,
                "name": str(r[idx_name]).strip() if idx_name is not None and idx_name < len(r) else code,
                "market": "上市",
                "foreign_lots": (f1 + f2) / 1000.0,
                "trust_lots": it / 1000.0,
                "dealer_lots": dl / 1000.0,
                "total_lots": tot / 1000.0,
            })
        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()


def _fetch_tpex_insti_day(dt: datetime) -> pd.DataFrame:
    """抓取指定日期的上櫃（TPEX）三大法人買賣超（支援新版與舊版介面，單位：張）"""
    date_str = dt.strftime("%Y-%m-%d")
    roc_y = dt.year - 1911
    d_west = dt.strftime("%Y/%m/%d")
    d_roc = f"{roc_y}/{dt.strftime('%m/%d')}"

    # 優先使用 TPEX 新版 JSON 接口
    url_new = f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={d_west}&response=json"
    fields, data_rows = [], []
    try:
        resp = requests.get(url_new, timeout=8, headers=HTTP_HEADERS)
        if resp.status_code == 200:
            js = resp.json()
            tables = js.get("tables") or []
            if tables and tables[0].get("data"):
                fields = tables[0].get("fields", [])
                data_rows = tables[0].get("data", [])
    except Exception:
        pass

    # 備援：TPEX 舊版 JSON 接口
    if not data_rows:
        url_old = f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={d_roc}"
        try:
            resp = requests.get(url_old, timeout=8, headers=HTTP_HEADERS)
            if resp.status_code == 200:
                js = resp.json()
                data_rows = js.get("aaData") or []
        except Exception:
            pass

    if not data_rows:
        return pd.DataFrame()

    idx_code = _find_col_idx(fields, ["代號"]) if fields else 0
    idx_name = _find_col_idx(fields, ["名稱"]) if fields else 1
    idx_f = _find_col_idx(fields, ["外資及陸資", "買賣超"], ["不含", "自營商"]) if fields else None
    if idx_f is None and fields:
        idx_f = _find_col_idx(fields, ["外資", "買賣超"], ["自營商"])
    idx_it = _find_col_idx(fields, ["投信", "買賣超"]) if fields else None
    idx_dl = _find_col_idx(fields, ["自營商", "買賣超"], ["自行", "避險", "外資"]) if fields else None
    idx_tot = _find_col_idx(fields, ["三大法人", "買賣超"]) if fields else None

    # 舊版無 fields 時的標準欄位順序
    if idx_code is None:
        idx_code, idx_name = 0, 1
    if idx_f is None:
        idx_f = 10 if len(data_rows[0]) > 20 else 4
    if idx_it is None:
        idx_it = 13 if len(data_rows[0]) > 20 else 7
    if idx_dl is None:
        idx_dl = 22 if len(data_rows[0]) > 23 else (14 if len(data_rows[0]) > 15 else None)
    if idx_tot is None:
        idx_tot = len(data_rows[0]) - 1

    rows = []
    for r in data_rows:
        if len(r) <= max(idx_code, idx_f, idx_it):
            continue
        code = str(r[idx_code]).strip()
        if not (len(code) == 4 and code.isdigit()):
            continue
        f_net = _to_float(r[idx_f], 0.0)
        it_net = _to_float(r[idx_it], 0.0)
        dl_net = _to_float(r[idx_dl], 0.0) if idx_dl is not None and idx_dl < len(r) else 0.0
        tot_net = _to_float(r[idx_tot], f_net + it_net + dl_net) if idx_tot is not None and idx_tot < len(r) else (f_net + it_net + dl_net)

        rows.append({
            "date": date_str,
            "code": code,
            "name": str(r[idx_name]).strip() if idx_name is not None and idx_name < len(r) else code,
            "market": "上櫃",
            "foreign_lots": f_net / 1000.0,
            "trust_lots": it_net / 1000.0,
            "dealer_lots": dl_net / 1000.0,
            "total_lots": tot_net / 1000.0,
        })
    return pd.DataFrame(rows)


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_recent_10d_institutional(target_days: int = 10):
    """
    往前自動尋找最近 10 個有效交易日，抓取上市（TWSE）＋上櫃（TPEX）全市場每日三大法人買賣超，
    回傳：(逐日明細 DataFrame, 有效交易日日期清單)。
    """
    frames = []
    found_dates = []
    cur = datetime.now()
    checked = 0

    while len(found_dates) < target_days and checked < 26:
        if cur.weekday() < 5:  # 跳過六日
            df_twse = _fetch_twse_t86_day(cur)
            if not df_twse.empty:
                found_dates.append(cur.strftime("%Y-%m-%d"))
                frames.append(df_twse)
                df_tpex = _fetch_tpex_insti_day(cur)
                if not df_tpex.empty:
                    frames.append(df_tpex)
                time.sleep(0.12)
        cur -= timedelta(days=1)
        checked += 1

    if not frames:
        return pd.DataFrame(), []

    full_df = pd.concat(frames, ignore_index=True)
    found_dates.sort()  # 由舊到新排列
    return full_df, found_dates


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_all_monthly_revenue_snapshot() -> pd.DataFrame:
    """抓取上市（TWSE）＋上櫃（TPEX）全市場最新一期月營收 OpenAPI"""
    endpoints = [
        ("上市", "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"),
        ("上櫃", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"),
    ]
    rows = []
    for mkt, url in endpoints:
        try:
            resp = requests.get(url, timeout=10, headers=HTTP_HEADERS)
            if resp.status_code != 200:
                continue
            for r in resp.json():
                code = str(r.get("公司代號", "")).strip()
                if not (len(code) == 4 and code.isdigit()):
                    continue
                yoy = _to_float(r.get("營業收入-去年同月增減(%)"))
                cum_yoy = _to_float(r.get("累計營業收入-前期比較增減(%)"))
                rev_k = _to_float(r.get("營業收入-當月營收"))
                rows.append({
                    "code": code,
                    "name": str(r.get("公司名稱", "")).strip(),
                    "market": mkt,
                    "rev_ym": str(r.get("資料年月", "")).strip(),
                    "latest_rev_yi": round(rev_k / 1e5, 2) if rev_k is not None else None,
                    "latest_yoy": round(yoy, 2) if yoy is not None else None,
                    "cum_yoy": round(cum_yoy, 2) if cum_yoy is not None else None,
                })
        except Exception:
            continue
    return pd.DataFrame(rows)


# ==============================================================================
#  模組二：FinMind REST + yfinance 雙源 8 季財報、3 個月營收與本益比河流圖
# ==============================================================================

def _finmind_query(dataset: str, data_id: str, start_date: str, token: str = "") -> pd.DataFrame:
    url = "https://api.finmindtrade.com/api/v4/data"
    params = {
        "dataset": dataset,
        "data_id": data_id,
        "start_date": start_date,
    }
    if token and token.strip():
        params["token"] = token.strip()
    try:
        resp = requests.get(url, params=params, timeout=8, headers=HTTP_HEADERS)
        if resp.status_code != 200:
            return pd.DataFrame()
        js = resp.json()
        if js.get("status") == 200 and js.get("data"):
            return pd.DataFrame(js["data"])
    except Exception:
        pass
    return pd.DataFrame()


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_3m_revenue_yoy(code: str, token: str = "", snapshot_yoy: float = None) -> dict:
    """
    透過 FinMind TaiwanStockMonthRevenue 計算最近 3 個月真實月營收年增率 (%)。
    若 FinMind 無資料或限流，回傳最新一期 OpenAPI 快照並標註資料狀態。
    """
    start_dt = (datetime.now() - timedelta(days=560)).strftime("%Y-%m-%d")
    df_rev = _finmind_query("TaiwanStockMonthRevenue", code, start_dt, token=token)

    if not df_rev.empty and "revenue" in df_rev.columns and "revenue_year" in df_rev.columns and "revenue_month" in df_rev.columns:
        df_rev = df_rev.copy()
        df_rev["ym_key"] = df_rev["revenue_year"].astype(int) * 100 + df_rev["revenue_month"].astype(int)
        df_rev = df_rev.sort_values("ym_key").drop_duplicates(subset=["ym_key"], keep="last")
        rev_lookup = dict(zip(df_rev["ym_key"], df_rev["revenue"].astype(float)))

        recent_3 = df_rev.tail(3)
        yoy_list = []
        month_labels = []
        for _, row in recent_3.iterrows():
            y = int(row["revenue_year"])
            m = int(row["revenue_month"])
            cur_val = float(row["revenue"])
            prev_val = rev_lookup.get((y - 1) * 100 + m)
            if prev_val and prev_val > 0:
                yoy_val = round((cur_val - prev_val) / prev_val * 100.0, 2)
                yoy_list.append(yoy_val)
                month_labels.append(f"{y}/{m:02d}")

        if len(yoy_list) == 3:
            return {
                "yoy_3m": yoy_list,
                "months": month_labels,
                "min_yoy": min(yoy_list),
                "source": "FinMind 近3月實測",
            }

    if snapshot_yoy is not None:
        return {
            "yoy_3m": [snapshot_yoy],
            "months": ["最新月"],
            "min_yoy": snapshot_yoy,
            "source": "證交所/櫃買最新月快照",
        }
    return {"yoy_3m": [], "months": [], "min_yoy": None, "source": "無資料"}


def _pick_row_series(df: pd.DataFrame, candidates: list) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    idx_lower = {str(k).lower(): k for k in df.index}
    for cand in candidates:
        c_low = cand.lower()
        if c_low in idx_lower:
            return df.loc[idx_lower[c_low]]
    for cand in candidates:
        c_low = cand.lower()
        for k_low, orig_k in idx_lower.items():
            if c_low in k_low:
                return df.loc[orig_k]
    return pd.Series(dtype=float)


def _date_to_quarter_label(dt_val) -> str:
    ts = pd.to_datetime(dt_val)
    q = (ts.month - 1) // 3 + 1
    return f"{ts.year}Q{q}"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_quarterly_fundamentals_8q(code: str, symbol: str, token: str = "") -> dict:
    """
    整合 FinMind（補齊近 8 季損益、資產負債）與 yfinance（單季自由現金流與全面備援），
    產出近 8 季標準化財報表：營收(億)、毛利率(%)、營益率(%)、EPS、負債比(%)、自由現金流(億)。
    """
    start_dt = (datetime.now() - timedelta(days=1100)).strftime("%Y-%m-%d")
    q_records = {}  # key = quarter label e.g. "2026Q3"

    # --- 1. FinMind 損益表（通常涵蓋 8~12 季，最適合畫 8 季趨勢與本益比河流圖） ---
    fm_inc = _finmind_query("TaiwanStockFinancialStatements", code, start_dt, token=token)
    if not fm_inc.empty and {"date", "type", "value"}.issubset(fm_inc.columns):
        piv = fm_inc.pivot_table(index="date", columns="type", values="value", aggfunc="last").sort_index()
        for dt_str, row in piv.tail(10).iterrows():
            qlbl = _date_to_quarter_label(dt_str)
            rev = _to_float(row.get("Revenue"))
            gp = _to_float(row.get("GrossProfit"))
            op = _to_float(row.get("OperatingIncome"))
            eps = _to_float(row.get("EPS"))
            rec = q_records.setdefault(qlbl, {"quarter": qlbl, "date": str(dt_str)})
            if rev and rev > 0:
                rec["revenue_yi"] = round(rev / 1e8, 2)
                if gp is not None:
                    rec["gross_margin"] = round(gp / rev * 100.0, 2)
                if op is not None:
                    rec["op_margin"] = round(op / rev * 100.0, 2)
            if eps is not None:
                rec["eps"] = round(eps, 2)

    # --- 2. FinMind 資產負債表（補齊負債比） ---
    fm_bs = _finmind_query("TaiwanStockBalanceSheet", code, start_dt, token=token)
    if not fm_bs.empty and {"date", "type", "value"}.issubset(fm_bs.columns):
        piv_bs = fm_bs.pivot_table(index="date", columns="type", values="value", aggfunc="last").sort_index()
        for dt_str, row in piv_bs.tail(8).iterrows():
            qlbl = _date_to_quarter_label(dt_str)
            assets = _to_float(row.get("TotalAssets"))
            liab = _to_float(row.get("Liabilities"))
            if liab is None:
                liab = _to_float(row.get("TotalLiabilities"))
            if assets and assets > 0 and liab is not None:
                rec = q_records.setdefault(qlbl, {"quarter": qlbl, "date": str(dt_str)})
                rec["debt_ratio"] = round(liab / assets * 100.0, 2)

    # --- 3. yfinance 單季損益／資產負債／現金流量表（補齊單季 FCF 並作為完整備援） ---
    try:
        tk = yf.Ticker(symbol)
        q_inc = tk.quarterly_income_stmt
        q_bs = tk.quarterly_balance_sheet
        q_cf = tk.quarterly_cashflow

        if q_inc is not None and not q_inc.empty:
            s_rev = _pick_row_series(q_inc, ["Total Revenue", "Operating Revenue"])
            s_gp = _pick_row_series(q_inc, ["Gross Profit"])
            s_op = _pick_row_series(q_inc, ["Operating Income", "EBIT"])
            s_eps = _pick_row_series(q_inc, ["Diluted EPS", "Basic EPS"])

            for col_dt in q_inc.columns:
                qlbl = _date_to_quarter_label(col_dt)
                rec = q_records.setdefault(qlbl, {"quarter": qlbl, "date": pd.to_datetime(col_dt).strftime("%Y-%m-%d")})
                rev = _to_float(s_rev.get(col_dt)) if not s_rev.empty else None
                gp = _to_float(s_gp.get(col_dt)) if not s_gp.empty else None
                op = _to_float(s_op.get(col_dt)) if not s_op.empty else None
                eps = _to_float(s_eps.get(col_dt)) if not s_eps.empty else None

                if rec.get("revenue_yi") is None and rev and rev > 0:
                    rec["revenue_yi"] = round(rev / 1e8, 2)
                if rec.get("gross_margin") is None and rev and rev > 0 and gp is not None:
                    rec["gross_margin"] = round(gp / rev * 100.0, 2)
                if rec.get("op_margin") is None and rev and rev > 0 and op is not None:
                    rec["op_margin"] = round(op / rev * 100.0, 2)
                if rec.get("eps") is None and eps is not None:
                    rec["eps"] = round(eps, 2)

        if q_bs is not None and not q_bs.empty:
            s_assets = _pick_row_series(q_bs, ["Total Assets"])
            s_liab = _pick_row_series(q_bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
            for col_dt in q_bs.columns:
                qlbl = _date_to_quarter_label(col_dt)
                assets = _to_float(s_assets.get(col_dt)) if not s_assets.empty else None
                liab = _to_float(s_liab.get(col_dt)) if not s_liab.empty else None
                if assets and assets > 0 and liab is not None:
                    rec = q_records.setdefault(qlbl, {"quarter": qlbl, "date": pd.to_datetime(col_dt).strftime("%Y-%m-%d")})
                    if rec.get("debt_ratio") is None:
                        rec["debt_ratio"] = round(liab / assets * 100.0, 2)

        if q_cf is not None and not q_cf.empty:
            s_fcf = _pick_row_series(q_cf, ["Free Cash Flow"])
            s_ocf = _pick_row_series(q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
            s_capex = _pick_row_series(q_cf, ["Capital Expenditure", "Purchase Of PPE"])
            for col_dt in q_cf.columns:
                qlbl = _date_to_quarter_label(col_dt)
                fcf = _to_float(s_fcf.get(col_dt)) if not s_fcf.empty else None
                if fcf is None:
                    ocf = _to_float(s_ocf.get(col_dt)) if not s_ocf.empty else None
                    capex = _to_float(s_capex.get(col_dt)) if not s_capex.empty else None
                    if ocf is not None and capex is not None:
                        fcf = ocf + capex if capex < 0 else (ocf - capex)
                if fcf is not None:
                    rec = q_records.setdefault(qlbl, {"quarter": qlbl, "date": pd.to_datetime(col_dt).strftime("%Y-%m-%d")})
                    rec["fcf_yi"] = round(fcf / 1e8, 2)
    except Exception:
        pass

    if not q_records:
        return {"df_q": pd.DataFrame(), "summary_notes": ["暫無可用季度財報資料"], "ttm_fcf_yi": None, "latest_debt_ratio": None}

    df_q = pd.DataFrame(list(q_records.values()))
    df_q = df_q.sort_values("quarter").tail(8).reset_index(drop=True)

    # 計算近四季自由現金流總和與最新負債比
    fcf_series = df_q["fcf_yi"].dropna() if "fcf_yi" in df_q.columns else pd.Series(dtype=float)
    ttm_fcf_yi = round(float(fcf_series.tail(4).sum()), 2) if len(fcf_series) >= 1 else None
    debt_series = df_q["debt_ratio"].dropna() if "debt_ratio" in df_q.columns else pd.Series(dtype=float)
    latest_debt_ratio = round(float(debt_series.iloc[-1]), 2) if len(debt_series) >= 1 else None

    # 檢核毛利率連兩季改善 & 營益率未惡化
    gm_series = df_q["gross_margin"].dropna() if "gross_margin" in df_q.columns else pd.Series(dtype=float)
    gm_improve_2q = None
    if len(gm_series) >= 3:
        gm_improve_2q = bool(gm_series.iloc[-1] > gm_series.iloc[-2] > gm_series.iloc[-3])

    om_series = df_q["op_margin"].dropna() if "op_margin" in df_q.columns else pd.Series(dtype=float)
    om_not_worse = None
    if len(om_series) >= 2:
        om_not_worse = bool(om_series.iloc[-1] >= om_series.iloc[-2] - 0.05)

    # 自動生成 AI 風格財報重點摘要（完全基於真實數字，無編造）
    notes = []
    if "gross_margin" in df_q.columns and df_q["gross_margin"].notna().sum() >= 2:
        gm_valid = df_q.dropna(subset=["gross_margin"])
        gm_diff = gm_valid["gross_margin"].diff()
        worst_idx = gm_diff.idxmin()
        best_idx = gm_diff.idxmax()
        if pd.notna(gm_diff.loc[worst_idx]) and gm_diff.loc[worst_idx] < -0.5:
            notes.append(f"⚠️ 毛利率下滑最明顯落在 **{gm_valid.loc[worst_idx, 'quarter']}**（單季變動 {gm_diff.loc[worst_idx]:+.2f}%，降至 {gm_valid.loc[worst_idx, 'gross_margin']:.2f}%）。")
        if pd.notna(gm_diff.loc[best_idx]) and gm_diff.loc[best_idx] > 0.5:
            notes.append(f"📈 毛利率彈升最強落在 **{gm_valid.loc[best_idx, 'quarter']}**（單季提升 {gm_diff.loc[best_idx]:+.2f}%，達 {gm_valid.loc[best_idx, 'gross_margin']:.2f}%）。")
        if gm_improve_2q is True:
            notes.append(f"✅ 最新毛利率連續兩季改善（{gm_series.iloc[-3]:.1f}% → {gm_series.iloc[-2]:.1f}% → **{gm_series.iloc[-1]:.1f}%**）。")

    if "op_margin" in df_q.columns and df_q["op_margin"].notna().sum() >= 2:
        om_valid = df_q.dropna(subset=["op_margin"])
        last_om = om_valid["op_margin"].iloc[-1]
        prev_om = om_valid["op_margin"].iloc[-2]
        if last_om >= prev_om:
            notes.append(f"✅ 最新季（{om_valid['quarter'].iloc[-1]}）營業利益率 **{last_om:.2f}%**，較前季 {prev_om:.2f}% 維持改善／未惡化。")
        else:
            notes.append(f"⚠️ 最新季（{om_valid['quarter'].iloc[-1]}）營業利益率降至 **{last_om:.2f}%**（前季 {prev_om:.2f}%），須留意費用率或本業獲利壓縮。")

    if "fcf_yi" in df_q.columns and df_q["fcf_yi"].notna().any():
        neg_fcf_q = df_q[df_q["fcf_yi"] < 0]["quarter"].tolist()
        if neg_fcf_q:
            notes.append(f"💸 自由現金流曾於 **{'、'.join(neg_fcf_q)}** 轉負（通常為資本支出擴張或營運現金流波動）；近四季合計 **{ttm_fcf_yi:+.2f} 億元**。")
        else:
            notes.append(f"💰 紀錄季度內自由現金流全數為正，近四季合計 **{ttm_fcf_yi:+.2f} 億元**，現金含金量充沛。")

    if "eps" in df_q.columns and df_q["eps"].notna().sum() >= 2:
        eps_valid = df_q.dropna(subset=["eps"])
        min_eps_row = eps_valid.loc[eps_valid["eps"].idxmin()]
        max_eps_row = eps_valid.loc[eps_valid["eps"].idxmax()]
        notes.append(f"📊 期間 EPS 最高為 **{max_eps_row['quarter']}（{max_eps_row['eps']:.2f} 元）**，最低為 **{min_eps_row['quarter']}（{min_eps_row['eps']:.2f} 元）**。")

    if latest_debt_ratio is not None:
        dr_tag = "低負債穩健體質（<50%）" if latest_debt_ratio < 50 else "負債比高於 50%，留意財務槓桿"
        notes.append(f"🏦 最新資產負債比為 **{latest_debt_ratio:.1f}%**（{dr_tag}）。")

    return {
        "df_q": df_q,
        "gm_improve_2q": gm_improve_2q,
        "om_not_worse": om_not_worse,
        "ttm_fcf_yi": ttm_fcf_yi,
        "latest_debt_ratio": latest_debt_ratio,
        "summary_notes": notes,
    }


def plot_8q_financial_charts(df_q: pd.DataFrame, title_prefix: str):
    """畫出近 8 季營收／EPS 與毛利率／營益率／自由現金流雙聯圖"""
    quarters = df_q["quarter"].tolist()

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        subplot_titles=("季度營收（億元）與單季 EPS（元）", "毛利率／營業利益率（%）與自由現金流（億元）"),
        specs=[[{"secondary_y": True}], [{"secondary_y": True}]],
    )

    if "revenue_yi" in df_q.columns and df_q["revenue_yi"].notna().any():
        fig.add_trace(
            go.Bar(x=quarters, y=df_q["revenue_yi"], name="季度營收(億)", marker_color="rgba(33,150,243,0.72)"),
            row=1, col=1, secondary_y=False,
        )
    if "eps" in df_q.columns and df_q["eps"].notna().any():
        fig.add_trace(
            go.Scatter(x=quarters, y=df_q["eps"], mode="lines+markers+text", name="單季 EPS(元)",
                       text=[f"{v:.2f}" if pd.notna(v) else "" for v in df_q["eps"]],
                       textposition="top center", line=dict(color="#ef5350", width=2.5)),
            row=1, col=1, secondary_y=True,
        )

    if "fcf_yi" in df_q.columns and df_q["fcf_yi"].notna().any():
        fcf_colors = ["rgba(76,175,80,0.55)" if (pd.notna(v) and v >= 0) else "rgba(244,67,54,0.55)" for v in df_q["fcf_yi"]]
        fig.add_trace(
            go.Bar(x=quarters, y=df_q["fcf_yi"], name="自由現金流(億)", marker_color=fcf_colors),
            row=2, col=1, secondary_y=True,
        )
    if "gross_margin" in df_q.columns and df_q["gross_margin"].notna().any():
        fig.add_trace(
            go.Scatter(x=quarters, y=df_q["gross_margin"], mode="lines+markers", name="毛利率(%)",
                       line=dict(color="#ff9800", width=2.4)),
            row=2, col=1, secondary_y=False,
        )
    if "op_margin" in df_q.columns and df_q["op_margin"].notna().any():
        fig.add_trace(
            go.Scatter(x=quarters, y=df_q["op_margin"], mode="lines+markers", name="營業利益率(%)",
                       line=dict(color="#9c27b0", width=2.4)),
            row=2, col=1, secondary_y=False,
        )

    fig.update_layout(
        title=f"{title_prefix} 近 {len(df_q)} 季財務品質趨勢圖",
        height=540,
        margin=dict(l=10, r=10, t=55, b=10),
        hovermode="x unified",
        dragmode=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="right", x=1),
    )
    return fig


def plot_pe_river_chart(df_price: pd.DataFrame, df_q: pd.DataFrame, info: dict, title_prefix: str):
    """
    繪製本益比河流圖（PE River Chart）：
    優先使用近 8 季滾動 4 季 TTM EPS 對齊歷史股價；若季度不足 4 季則以現行 TTM EPS 推算區間。
    """
    price_s = df_price["Close"].dropna().tail(300)
    if price_s.empty:
        return None, "歷史股價不足，無法繪製本益比河流圖。"

    ttm_eps_series = None
    if not df_q.empty and "eps" in df_q.columns and df_q["eps"].notna().sum() >= 4 and "date" in df_q.columns:
        q_eps = df_q.dropna(subset=["eps"]).copy()
        q_eps["dt"] = pd.to_datetime(q_eps["date"], errors="coerce")
        q_eps = q_eps.dropna(subset=["dt"]).sort_values("dt")
        q_eps["ttm_eps"] = q_eps["eps"].rolling(4).sum()
        q_valid = q_eps.dropna(subset=["ttm_eps"])
        if not q_valid.empty and (q_valid["ttm_eps"] > 0).any():
            ttm_eps_series = q_valid.set_index("dt")["ttm_eps"].reindex(price_s.index, method="ffill").bfill()

    if ttm_eps_series is None or (ttm_eps_series <= 0).all():
        fallback_eps = _to_float((info or {}).get("trailingEps"))
        if fallback_eps is None or fallback_eps <= 0:
            pe_now = _to_float((info or {}).get("trailingPE"))
            if pe_now and pe_now > 0:
                fallback_eps = float(price_s.iloc[-1]) / pe_now
        if fallback_eps and fallback_eps > 0:
            ttm_eps_series = pd.Series(fallback_eps, index=price_s.index)
        else:
            return None, "此標的為 ETF 或近四季 EPS 為負／無資料，不適用本益比河流圖。"

    valid_mask = ttm_eps_series > 0
    price_s = price_s[valid_mask]
    ttm_eps_series = ttm_eps_series[valid_mask]
    if len(price_s) < 20:
        return None, "正向獲利期間不足，暫無法繪製本益比河流圖。"

    pe_hist = (price_s / ttm_eps_series).replace([np.inf, -np.inf], np.nan).dropna()
    pe_clean = pe_hist[(pe_hist > 2) & (pe_hist < 150)]
    if len(pe_clean) < 15:
        return None, "歷史本益比數值異常或過高，暫不適用河流圖。"

    # 依歷史分位數動態切出 5 條河流倍數
    pcts = np.percentile(pe_clean, [10, 30, 50, 70, 90])
    mults = sorted(list(dict.fromkeys([round(float(x), 1) for x in pcts])))
    if len(mults) < 5:
        med = round(float(np.median(pe_clean)), 1)
        mults = [round(med * f, 1) for f in [0.7, 0.85, 1.0, 1.15, 1.3]]

    dates = price_s.index.strftime("%Y-%m-%d")
    band_colors = [
        ("rgba(38, 166, 154, 0.22)", "#26a69a"),
        ("rgba(102, 187, 106, 0.22)", "#66bb6a"),
        ("rgba(255, 202, 40, 0.22)", "#ffca28"),
        ("rgba(255, 138, 101, 0.22)", "#ff8a65"),
        ("rgba(239, 83, 80, 0.22)", "#ef5350"),
    ]

    fig = go.Figure()
    for i, m in enumerate(mults):
        fill_mode = "tonexty" if i > 0 else None
        fill_col, line_col = band_colors[i % len(band_colors)]
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=(ttm_eps_series * m).round(2),
                mode="lines",
                name=f"{m}x PE",
                line=dict(width=1.1, color=line_col),
                fill=fill_mode,
                fillcolor=fill_col if fill_mode else None,
            )
        )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=price_s.round(2),
            mode="lines",
            name="實際股價",
            line=dict(color="#ffffff", width=2.4),
        )
    )

    cur_pe = round(float(price_s.iloc[-1] / ttm_eps_series.iloc[-1]), 1)
    if cur_pe <= mults[1]:
        zone_txt = "🟢 便宜低估區（安全邊際佳）"
    elif cur_pe <= mults[2]:
        zone_txt = "🟡 合理偏低區"
    elif cur_pe <= mults[3]:
        zone_txt = "🟠 合理偏高區"
    else:
        zone_txt = "🔴 高估昂貴區（追價須謹慎）"

    fig.update_layout(
        title=f"{title_prefix} 本益比河流圖（目前約 {cur_pe}x ｜ {zone_txt}）",
        height=410,
        margin=dict(l=10, r=10, t=46, b=10),
        hovermode="x unified",
        dragmode=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(nticks=6)
    summary = f"目前滾動本益比約 **{cur_pe} 倍**（歷史河流區間 {mults[0]}x ～ {mults[-1]}x），位處 **{zone_txt}**。"
    return fig, summary


# ==============================================================================
#  模組三：10 大族群法人資金流向分析（加速流入 / 流入放緩 / 加速流出）
# ==============================================================================

def compute_sector_fund_flows(insti_df: pd.DataFrame, valid_dates: list, daily_price_df: pd.DataFrame) -> pd.DataFrame:
    if insti_df.empty or len(valid_dates) < 2:
        return pd.DataFrame()

    price_map = {}
    if daily_price_df is not None and not daily_price_df.empty:
        price_map = dict(zip(daily_price_df["代號"], daily_price_df["收盤價"]))

    mid = len(valid_dates) // 2
    prev_dates = set(valid_dates[:mid])
    recent_dates = set(valid_dates[mid:])

    rows = []
    for sector_name, members in SECTOR_GROUPS.items():
        sub = insti_df[insti_df["code"].isin(members)].copy()
        if sub.empty:
            continue

        # 估算每日法人買賣超金額（張數 * 1000 * 最新收盤價 / 1e8 = 億元；若無收盤價用 100 元近似）
        sub["est_price"] = sub["code"].map(lambda c: price_map.get(c, 100.0))
        sub["foreign_yi"] = sub["foreign_lots"] * 1000.0 * sub["est_price"] / 1e8
        sub["trust_yi"] = sub["trust_lots"] * 1000.0 * sub["est_price"] / 1e8
        sub["total_yi"] = sub["total_lots"] * 1000.0 * sub["est_price"] / 1e8

        prev_sub = sub[sub["date"].isin(prev_dates)]
        rec_sub = sub[sub["date"].isin(recent_dates)]

        tot_10d_lots = float(sub["total_lots"].sum())
        f_10d_lots = float(sub["foreign_lots"].sum())
        t_10d_lots = float(sub["trust_lots"].sum())

        prev_5d_yi = float(prev_sub["total_yi"].sum())
        rec_5d_yi = float(rec_sub["total_yi"].sum())
        tot_10d_yi = prev_5d_yi + rec_5d_yi

        # 分類邏輯：資金加速流入 / 流入放緩 / 加速流出
        if rec_5d_yi > 0 and rec_5d_yi >= prev_5d_yi * 1.05:
            flow_cat = "🔥 資金加速流入"
        elif rec_5d_yi > 0 or (tot_10d_yi > 0 and rec_5d_yi > -abs(prev_5d_yi) * 0.5):
            flow_cat = "🌤️ 流入放緩／整理"
        else:
            flow_cat = "❄️ 資金加速流出"

        # 找出該族群近 10 日三大法人買超最多的前 2 檔代表股
        by_stock = sub.groupby(["code", "name"])["total_lots"].sum().sort_values(ascending=False)
        top_leaders = [f"{nm}({cd})" for (cd, nm), v in list(by_stock.items())[:2] if v > 0]
        leader_txt = "、".join(top_leaders) if top_leaders else "法人普遍調節"

        rows.append({
            "資金狀態": flow_cat,
            "產業族群": sector_name,
            "近10日法人淨額(億)": round(tot_10d_yi, 1),
            "近5日淨額(億)": round(rec_5d_yi, 1),
            "前5日淨額(億)": round(prev_5d_yi, 1),
            "外資10日(張)": int(round(f_10d_lots)),
            "投信10日(張)": int(round(t_10d_lots)),
            "三大法人10日(張)": int(round(tot_10d_lots)),
            "法人買超焦點股": leader_txt,
        })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("近5日淨額(億)", ascending=False)


# ==============================================================================
#  原有核心功能：動態比重、技術指標、明日 K 線預測、5 日漲跌率、巴菲特長線評分
# ==============================================================================

def classify_dynamic_weights(
    code: str,
    name: str,
    info: dict,
    macro_pulse: dict,
    stock_news: list = None,
) -> dict:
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
    tr = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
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
        resp = requests.get(url, timeout=6, headers=HTTP_HEADERS)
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
                        quotes[sym] = {"name": label, "price": round(last_p, 2), "chg_pct": round(chg, 2)}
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
    day_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    avg_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_AVG_ALL"
    val_url = "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"

    try:
        r_day = requests.get(day_url, timeout=10, headers=HTTP_HEADERS)
        if r_day.status_code != 200:
            return pd.DataFrame(), ""
        day_rows = r_day.json()
    except Exception:
        return pd.DataFrame(), ""

    avg_map = {}
    try:
        r_avg = requests.get(avg_url, timeout=8, headers=HTTP_HEADERS)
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
        r_val = requests.get(val_url, timeout=8, headers=HTTP_HEADERS)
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
        pe, dy, pb = v_info.get("pe"), v_info.get("dy"), v_info.get("pb")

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

        parsed.append({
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
        })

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
            df = _clean_ohlcv(ticker.history(period="2y", auto_adjust=False))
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
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    open_p, high_p, low_p, close = float(latest["Open"]), float(latest["High"]), float(latest["Low"]), float(latest["Close"])
    prev_close = float(prev["Close"])
    chg_1d = ((close - prev_close) / prev_close * 100) if prev_close > 0 else 0.0

    atr = float(latest["ATR14"]) if pd.notna(latest["ATR14"]) and latest["ATR14"] > 0 else close * 0.022
    atr_pct = max(0.8, min(6.5, (atr / close * 100) if close > 0 else 2.2))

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
        reasons.append("今日強勢漲停鎖死")
    elif chg_1d <= -9.3 and close_pos <= 0.15:
        tech_signal -= 58.0
        reasons.append("今日恐慌跌停鎖死")
    else:
        if body > 0 and close_pos >= 0.78 and vol_ratio >= 1.3:
            tech_signal += 22.0
            reasons.append("帶量實心紅K收高")
        elif body < 0 and close_pos <= 0.22 and vol_ratio >= 1.3:
            tech_signal -= 22.0
            reasons.append("帶量長黑收低")
        elif lower_shadow > abs(body) * 1.8 and lower_shadow / candle_range >= 0.45:
            tech_signal += 14.0
            reasons.append("K線長下影線承接強")
        elif upper_shadow > abs(body) * 1.8 and upper_shadow / candle_range >= 0.45 and bias20 > 5:
            tech_signal -= 15.0
            reasons.append("高檔長上影線遇壓")
        elif abs(chg_1d) <= 0.4 and vol_ratio < 0.85:
            reasons.append("縮量十字星整理")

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
        reasons.append("布林下軌超賣反彈")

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
        pred_chg_pct = round(max(-9.8, min(9.8, (composite_signal / 42.0) * atr_pct * 1.15)), 2)

    is_tw = symbol.endswith(".TW") or symbol.endswith(".TWO")
    if is_tw:
        pred_chg_pct = round(max(-10.0, min(10.0, pred_chg_pct)), 2)

    if pred_chg_pct >= 8.5:
        label, short_tag, color, symbol_shape, direction = "🚀 漲停", "漲停", "#d50000", "star", "up"
    elif pred_chg_pct >= 2.8:
        label, short_tag, color, symbol_shape, direction = "🔥 大漲", "大漲", "#ef5350", "triangle-up", "up"
    elif pred_chg_pct >= 0.6:
        label, short_tag, color, symbol_shape, direction = "📈 小漲", "小漲", "#ff7043", "triangle-up", "up"
    elif pred_chg_pct > -0.6:
        label, short_tag, color, symbol_shape, direction = "➖ 持平", "持平", "#ffa726", "diamond", "flat"
    elif pred_chg_pct > -2.8:
        label, short_tag, color, symbol_shape, direction = "📉 小跌", "小跌", "#26a69a", "triangle-down", "down"
    elif pred_chg_pct > -8.5:
        label, short_tag, color, symbol_shape, direction = "❄️ 大跌", "大跌", "#00897b", "triangle-down", "down"
    else:
        label, short_tag, color, symbol_shape, direction = "🛑 跌停", "跌停", "#004d40", "x", "down"

    pred_close = round(close * (1.0 + pred_chg_pct / 100.0), 2)
    pred_open = round(close * (1.0 + (pred_chg_pct * 0.35) / 100.0), 2)
    half_spread = max(atr * 0.45, abs(pred_close - pred_open) * 0.35, close * 0.004)
    pred_high = round(max(pred_open, pred_close) + half_spread, 2)
    pred_low = round(max(0.01, min(pred_open, pred_close) - half_spread), 2)

    if is_tw:
        limit_up_p, limit_dn_p = round(close * 1.10, 2), round(close * 0.90, 2)
        pred_close = min(limit_up_p, max(limit_dn_p, pred_close))
        pred_high = min(limit_up_p, max(pred_close, pred_high))
        pred_low = max(limit_dn_p, min(pred_close, pred_low))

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
        "reason_summary": "、".join(reasons[:4]) if reasons else "均線與指標中性整理",
    }


def calc_5d_probability(df: pd.DataFrame, macro_pulse: dict, dyn_weights: dict, stock_news_score: float = 0.0) -> dict:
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
    hist_win_rate, sample_count = 52.0, 0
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
        tech_notes.append("四線多頭排列 (+11%)")
    elif close > ma20 and ma20 > ma60:
        tech_prob += 6.5
        tech_notes.append("站穩月季線 (+6.5%)")
    elif close < ma5 < ma20 < ma60:
        tech_prob -= 11.0
        tech_notes.append("空頭排列 (-11%)")
    elif close < ma20:
        tech_prob -= 6.0
        tech_notes.append("跌破月線 (-6%)")

    if k > d and k < 75:
        tech_prob += 4.5
    elif k < d and k > 70:
        tech_prob -= 5.0

    if hist > 0 and hist > prev_hist:
        tech_prob += 4.5
    elif hist < 0 and hist < prev_hist:
        tech_prob -= 4.5

    chg_1d = (close - float(prev["Close"])) / float(prev["Close"]) * 100
    if chg_1d > 1.0 and vol_ratio >= 1.4:
        tech_prob += 5.5
    elif chg_1d < -1.5 and vol_ratio >= 1.4:
        tech_prob -= 5.5

    if bias20 > 12:
        tech_prob -= 6.5
    elif bias20 < -10:
        tech_prob += 3.5

    tech_combined_prob = max(18.0, min(84.0, tech_prob * 0.65 + hist_win_rate * 0.35))
    macro_score = float(macro_pulse.get("macro_score", 0.0)) if macro_pulse else 0.0
    combined_news_score = macro_score * 0.65 + stock_news_score * 0.35
    global_prob = max(20.0, min(80.0, 50.0 + (combined_news_score / 100.0) * 28.0))

    up_prob = max(12.0, min(88.0, round(tech_combined_prob * dyn_weights["tech_weight"] + global_prob * dyn_weights["global_weight"], 1)))
    down_prob = round(100.0 - up_prob, 1)

    daily_rets = df["Close"].pct_change().dropna().tail(30)
    sigma_5d = max(1.8, min(18.0, float(daily_rets.std() * math.sqrt(5) * 100) if len(daily_rets) >= 5 else 4.5))
    expected_5d_ret = round(((up_prob - 50.0) / 35.0) * sigma_5d * 0.55, 2)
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
        "up_prob": up_prob, "down_prob": down_prob, "verdict": verdict,
        "tech_prob": round(tech_combined_prob, 1), "hist_win_rate": round(hist_win_rate, 1),
        "sample_count": sample_count, "global_prob": round(global_prob, 1),
        "macro_score": round(macro_score, 1), "stock_news_score": round(stock_news_score, 1),
        "expected_5d_ret": expected_5d_ret, "sigma_5d": round(sigma_5d, 2),
        "strong_up_prob": strong_up_prob, "strong_down_prob": strong_down_prob,
        "tech_notes": tech_notes, "dyn_weights": dyn_weights,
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

    h5, l5 = float(df.tail(5)["High"].max()), float(df.tail(5)["Low"].min())
    h20, l20 = float(df.tail(20)["High"].max()), float(df.tail(20)["Low"].min())
    h60, l60 = float(df.tail(60)["High"].max()), float(df.tail(60)["Low"].min())
    h250, l250 = float(df.tail(min(len(df), 250))["High"].max()), float(df.tail(min(len(df), 250))["Low"].min())

    pivot = (h5 + l5 + close) / 3
    r1, s1 = 2 * pivot - l5, 2 * pivot - h5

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
        entry_high, entry_low = min(close, max(ma5, close - 0.15 * atr)), max(ma20 * 0.995, close - 0.9 * atr)
    elif close > ma20 and bias20 > 8.0:
        entry_high = min(close * 0.985, ma5)
        entry_low = min(entry_high * 0.98, max(ma10, ma20))
    else:
        entry_high = min(close, ma20)
        entry_low = max(0.01, min(entry_high * 0.98, max(bb_low, l20)))

    if entry_low > entry_high:
        entry_low, entry_high = entry_high * 0.98, entry_high
    entry_low, entry_high = round(max(0.01, entry_low), 2), round(max(entry_low, entry_high), 2)
    entry_mid = (entry_low + entry_high) / 2

    stop_loss = round(max(0.01, min(max(min(entry_low - 1.4 * atr, l20 * 0.99), entry_mid * 0.915), entry_mid * 0.965)), 2)
    risk = max(entry_mid - stop_loss, close * 0.02)
    tp1 = round(max(entry_mid + 1.8 * risk, bb_up, h20 * 0.995), 2)
    tp2 = round(max(tp1 + 1.2 * atr, entry_mid + 2.8 * risk, h60), 2)
    rr_ratio = round((tp1 - entry_mid) / risk, 2) if risk > 0 else 2.0

    fib_382, fib_618 = h60 - (h60 - l60) * 0.382, h60 - (h60 - l60) * 0.618
    long_entry_1 = round(min(close, max(ma60, fib_382 * 0.98)), 2)
    if long_entry_1 >= close * 0.995:
        long_entry_1 = round(min(close * 0.98, ma60 if ma60 < close else close * 0.96), 2)
    long_entry_2 = max(0.01, round(min(long_entry_1 * 0.94, max(0.01, min(ma120, ma240, fib_618))), 2))
    long_exit = round(max(h250 * 1.03, ma240 * 1.22, close * 1.18), 2)
    pos_52w = ((close - l250) / (h250 - l250) * 100) if h250 > l250 else 50.0

    return {
        "close": round(close, 2), "atr": round(atr, 2),
        "short_pred_low": short_pred_low, "short_pred_high": short_pred_high,
        "swing_pred_low": swing_pred_low, "swing_pred_high": swing_pred_high,
        "short_entry_low": entry_low, "short_entry_high": entry_high,
        "stop_loss": stop_loss, "tp1": tp1, "tp2": tp2, "rr_ratio": rr_ratio,
        "long_entry_1": long_entry_1, "long_entry_2": long_entry_2, "long_exit": long_exit,
        "pos_52w": round(pos_52w, 1), "h250": round(h250, 2), "l250": round(l250, 2),
    }


def analyze_stock(data: dict, macro_pulse: dict = None, stock_news: list = None, stock_news_score: float = 0.0) -> dict:
    df = data["df"]
    info = data.get("info") or {}
    div_yield = data.get("div_yield")

    latest, prev = df.iloc[-1], df.iloc[-2]
    close, prev_close = float(latest["Close"]), float(prev["Close"])
    chg_pct = ((close - prev_close) / prev_close * 100) if prev_close > 0 else 0.0
    vol_lots = int(round(float(latest["Volume"]) / 1000))
    vol_ratio = float(latest["VolRatio"])
    zones = calc_price_zones(df)

    dyn_weights = classify_dynamic_weights(data["code"], data["name"], info, macro_pulse or {}, stock_news or [])
    prob_5d = calc_5d_probability(df, macro_pulse or {}, dyn_weights, stock_news_score)
    tomorrow_pred = predict_next_day(df, data["symbol"], dyn_weights, macro_pulse or {}, stock_news_score)

    # 短線評分
    s_score, s_details = 50, []

    def add_s(item, horizon, val, pts, note):
        nonlocal s_score
        s_score += pts
        s_details.append({"短線因子": item, "觀察週期": horizon, "目前數值": val, "加減分": f"+{pts}" if pts > 0 else str(pts), "規則判讀": note})

    ma5, ma20, ma60 = latest["MA5"], latest["MA20"], latest["MA60"]
    if pd.notna(ma5) and pd.notna(ma20) and pd.notna(ma60):
        if close > ma5 > ma20 > ma60:
            add_s("均線趨勢模板", "5/20/60日", "四線多頭排列", 16, "短中均線同步向上")
        elif close > ma20 and ma20 > ma60:
            add_s("均線趨勢模板", "20/60日", "站穩月線與季線", 10, "中期多方架構完整")
        elif close > ma5 and close > ma20:
            add_s("均線趨勢模板", "5/20日", "站上週線與月線", 6, "短線轉強翻多")
        elif close < ma5 < ma20 < ma60:
            add_s("均線趨勢模板", "5/20/60日", "空頭排列", -16, "上方均線層層反壓")
        elif close < ma20:
            add_s("均線趨勢模板", "20日", "跌破月線", -10, "跌破短線生命線")

    if chg_pct >= 1.5 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", "當日 vs 5日均量", f"量比 {vol_ratio:.2f}x", 12, "放量收紅資金表態")
    elif chg_pct > 0 and vol_ratio >= 1.2:
        add_s("量價攻擊訊號", "當日 vs 5日均量", f"量比 {vol_ratio:.2f}x", 6, "溫和價漲量增")
    elif chg_pct <= -2.0 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", "當日 vs 5日均量", f"量比 {vol_ratio:.2f}x", -10, "爆量長黑籌碼鬆動")
    elif chg_pct < 0 and vol_ratio < 0.75:
        add_s("量價攻擊訊號", "當日 vs 5日均量", f"縮量 {vol_ratio:.2f}x", 3, "量縮健康洗盤")

    k, d, pk, pd_val = float(latest["K"]), float(latest["D"]), float(prev["K"]), float(prev["D"])
    if k > d and pk <= pd_val and k < 65:
        add_s("KD(9,3,3)", "近9日", f"K:{k:.1f}/D:{d:.1f}", 10, "中低檔黃金交叉")
    elif k > d and k < 80:
        add_s("KD(9,3,3)", "近9日", f"K:{k:.1f}/D:{d:.1f}", 5, "KD多方開口")
    elif k < d and pk >= pd_val and k > 70:
        add_s("KD(9,3,3)", "近9日", f"K:{k:.1f}/D:{d:.1f}", -9, "高檔死亡交叉")
    elif k < d:
        add_s("KD(9,3,3)", "近9日", f"K:{k:.1f}/D:{d:.1f}", -4, "KD偏弱整理")

    hist, phist = latest["MACD_HIST"], prev["MACD_HIST"]
    if pd.notna(hist) and pd.notna(phist):
        if hist > 0 and phist <= 0:
            add_s("MACD 柱狀體", "12/26日", f"{hist:+.2f}", 9, "由綠翻紅轉強")
        elif hist > 0 and hist > phist:
            add_s("MACD 柱狀體", "12/26日", f"{hist:+.2f}", 6, "紅柱擴大")
        elif hist < 0 and hist < phist:
            add_s("MACD 柱狀體", "12/26日", f"{hist:+.2f}", -7, "綠柱擴大")

    bias20 = latest["Bias20"]
    if pd.notna(bias20):
        if bias20 > 12:
            add_s("月線乖離風控", "20日", f"{bias20:+.1f}%", -12, "正乖離過大勿追高")
        elif 0 <= bias20 <= 5.5:
            add_s("月線乖離風控", "20日", f"{bias20:+.1f}%", 6, "緊貼月線起漲區")
        elif bias20 < -10:
            add_s("月線乖離風控", "20日", f"{bias20:+.1f}%", 3, "負乖離過大反彈契機")

    if zones["rr_ratio"] >= 2.2:
        add_s("期望風報比", "ATR 14日", f"1:{zones['rr_ratio']}", 5, "風險報酬比佳")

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

    # 長線評分（巴菲特六大價值心法）
    l_score, l_details, buffett_pass_list = 48, [], []

    def add_l(item, pillar, val, pts, note):
        nonlocal l_score
        l_score += pts
        l_details.append({"長線因子": item, "巴菲特心法／週期": pillar, "目前數值": val, "加減分": f"+{pts}" if pts > 0 else str(pts), "規則判讀": note})

    roe = info.get("returnOnEquity")
    if roe is not None:
        roe_pct = roe * 100
        if roe_pct >= 15:
            add_l("股東權益報酬率 (ROE)", "賺錢效率", f"{roe_pct:.1f}%", 10, "符合巴菲特 ≥15% 黃金標準")
            buffett_pass_list.append(f"高ROE({roe_pct:.1f}%)")
        elif roe_pct >= 10:
            add_l("股東權益報酬率 (ROE)", "賺錢效率", f"{roe_pct:.1f}%", 5, "ROE 穩健達標")
        else:
            add_l("股東權益報酬率 (ROE)", "賺錢效率", f"{roe_pct:.1f}%", -5, "資本回報效率偏弱")

    gm, om = info.get("grossMargins"), info.get("operatingMargins")
    if gm is not None or om is not None:
        gm_pct = (gm * 100) if gm is not None else None
        om_pct = (om * 100) if om is not None else None
        margin_text = " / ".join(([f"毛利 {gm_pct:.1f}%"] if gm_pct is not None else []) + ([f"營益 {om_pct:.1f}%"] if om_pct is not None else []))
        if (gm_pct is not None and gm_pct >= 40) or (om_pct is not None and om_pct >= 20):
            add_l("護城河獲利能力", "經濟護城河", margin_text, 9, "高毛利／高營益率具定價權")
            buffett_pass_list.append("寬廣護城河高毛利")
        elif (gm_pct is not None and gm_pct >= 25) or (om_pct is not None and om_pct >= 12):
            add_l("護城河獲利能力", "經濟護城河", margin_text, 5, "獲利率穩健")
        elif om_pct is not None and om_pct < 5 and not dyn_weights.get("is_financial"):
            add_l("護城河獲利能力", "經濟護城河", margin_text, -4, "營益率偏薄")

    dte = info.get("debtToEquity")
    if dte is not None and not dyn_weights.get("is_financial"):
        dte_pct = dte if dte > 5 else dte * 100
        if dte_pct <= 50:
            add_l("負債權益比 (D/E)", "低負債安全", f"{dte_pct:.1f}%", 7, "低負債堡壘型體質")
            buffett_pass_list.append("低負債穩健體質")
        elif dte_pct <= 100:
            add_l("負債權益比 (D/E)", "低負債安全", f"{dte_pct:.1f}%", 3, "負債比例合理")
        elif dte_pct > 180:
            add_l("負債權益比 (D/E)", "低負債安全", f"{dte_pct:.1f}%", -6, "財務槓桿偏高")

    fcf, mcap = info.get("freeCashflow"), info.get("marketCap")
    if fcf is not None:
        if fcf > 0:
            fcf_yield = (fcf / mcap * 100) if (mcap and mcap > 0) else None
            if fcf_yield is not None and fcf_yield >= 4.5:
                add_l("自由現金流 (FCF)", "現金含金量", f"FCF殖利率 {fcf_yield:.1f}%", 8, "本業現金流充沛")
                buffett_pass_list.append("充沛自由現金流")
            else:
                add_l("自由現金流 (FCF)", "現金含金量", "自由現金流為正", 4, "獲利具現金支撐")
                buffett_pass_list.append("正向自由現金流")
        else:
            add_l("自由現金流 (FCF)", "現金含金量", "自由現金流為負", -5, "現金流出需追蹤")

    pe = info.get("trailingPE")
    if pe is not None and pe > 0:
        if pe <= 15:
            add_l("本益比 (PE)", "安全邊際估值", f"{pe:.1f} 倍", 8, "估值具安全邊際")
            buffett_pass_list.append(f"合理估值(PE {pe:.1f})")
        elif pe <= 22:
            add_l("本益比 (PE)", "安全邊際估值", f"{pe:.1f} 倍", 4, "估值合理")
        elif pe > 35:
            add_l("本益比 (PE)", "安全邊際估值", f"{pe:.1f} 倍", -7, "估值偏貴")

    if div_yield is not None:
        if div_yield >= 6.0:
            add_l("現金殖利率", "股息保護", f"{div_yield:.2f}%", 14, "高息保護傘強")
        elif div_yield >= 4.5:
            add_l("現金殖利率", "股息保護", f"{div_yield:.2f}%", 9, "配息穩健")
        elif div_yield >= 3.0:
            add_l("現金殖利率", "股息保護", f"{div_yield:.2f}%", 4, "具基本股息緩衝")

    pos_52w = zones["pos_52w"]
    if 15 <= pos_52w <= 45:
        add_l("52週價格位階", "安全邊際(250日)", f"{pos_52w:.1f}%（低檔）", 12, "近一年相對低基期")
        buffett_pass_list.append("低位階安全邊際")
    elif 45 < pos_52w <= 70:
        add_l("52週價格位階", "安全邊際(250日)", f"{pos_52w:.1f}%（中段）", 5, "合理成長區間")
    elif pos_52w > 88:
        add_l("52週價格位階", "安全邊際(250日)", f"{pos_52w:.1f}%（高檔）", -9, "接近一年新高勿追")

    ma240 = latest["MA240"]
    if pd.notna(ma240):
        bias240 = latest["Bias240"]
        if -5 <= bias240 <= 12:
            add_l("年線成本位階", "240日年線", f"{bias240:+.1f}%", 8, "貼近年線成本區")
        elif bias240 > 25:
            add_l("年線成本位階", "240日年線", f"{bias240:+.1f}%", -9, "遠高於年線成本")

    rsi = float(latest["RSI14"])
    if rsi <= 42:
        add_l("RSI(14) 逆向買點", "別人恐懼我貪婪", f"{rsi:.1f}", 7, "情緒偏冷分批低接")
    elif rsi >= 75:
        add_l("RSI(14) 逆向買點", "別人貪婪我恐懼", f"{rsi:.1f}", -7, "市場過熱暫緩追價")

    ann_vol = float(df["Close"].pct_change().tail(60).std() * np.sqrt(252) * 100)
    if pd.notna(ann_vol):
        if ann_vol <= 22:
            add_l("年化波動穩健度", "60日波動", f"{ann_vol:.1f}%", 6, "抗震穩健適合長抱")
        elif ann_vol >= 45:
            add_l("年化波動穩健度", "60日波動", f"{ann_vol:.1f}%", -5, "劇烈波動須控倉位")

    long_score = int(max(0, min(100, round(l_score))))
    if long_score >= 76:
        long_action = "💎 強烈推薦（巴菲特價值＆黃金低接區）"
    elif long_score >= 64:
        long_action = "🌱 推薦長抱（體質穩健，適合定期定額）"
    elif long_score >= 50:
        long_action = "⚖️ 中性持有（等待更佳安全邊際）"
    else:
        long_action = "⚠️ 暫緩長線（估值偏高或體質／位階偏弱）"

    return {
        "code": data["code"], "symbol": data["symbol"], "name": data["name"],
        "date": df.index[-1].strftime("%Y-%m-%d"), "close": round(close, 2),
        "chg_pct": round(chg_pct, 2), "vol_lots": vol_lots, "vol_ratio": round(vol_ratio, 2),
        "div_yield": round(div_yield, 2) if div_yield is not None else None,
        "short_score": short_score, "short_action": short_action, "short_details": s_details,
        "long_score": long_score, "long_action": long_action, "long_details": l_details,
        "buffett_pass_list": buffett_pass_list,
        "total_score": int(round(short_score * 0.5 + long_score * 0.5)),
        "zones": zones, "prob_5d": prob_5d, "tomorrow_pred": tomorrow_pred, "dyn_weights": dyn_weights,
    }


def plot_prob_bar(up_prob: float, down_prob: float):
    fig = go.Figure()
    fig.add_trace(go.Bar(y=["5日"], x=[up_prob], orientation="h", marker_color="#ef5350",
                         text=f"📈 上升率 {up_prob:.1f}%", textposition="inside", insidetextanchor="middle",
                         textfont=dict(color="white", size=14)))
    fig.add_trace(go.Bar(y=["5日"], x=[down_prob], orientation="h", marker_color="#26a69a",
                         text=f"📉 下跌率 {down_prob:.1f}%", textposition="inside", insidetextanchor="middle",
                         textfont=dict(color="white", size=14)))
    fig.update_layout(barmode="stack", height=95, margin=dict(l=5, r=5, t=10, b=10),
                      xaxis=dict(range=[0, 100], showticklabels=False, showgrid=False),
                      yaxis=dict(showticklabels=False), showlegend=False)
    return fig


def plot_advanced_kline(df: pd.DataFrame, title: str, zones: dict, tomorrow_pred: dict = None):
    df_plot = df.tail(85).copy()
    dates = list(df_plot.index.strftime("%m/%d"))
    vol_colors = ["#ef5350" if c >= o else "#26a69a" for c, o in zip(df_plot["Close"], df_plot["Open"])]

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.74, 0.26])
    fig.add_trace(go.Candlestick(x=dates, open=df_plot["Open"], high=df_plot["High"], low=df_plot["Low"], close=df_plot["Close"],
                                 name="歷史K線", increasing_line_color="#ef5350", decreasing_line_color="#26a69a"), row=1, col=1)

    if df_plot["BB_UP"].notna().any():
        fig.add_trace(go.Scatter(x=dates, y=df_plot["BB_UP"], mode="lines", name="布林上軌",
                                 line=dict(width=1, color="rgba(150,150,150,0.45)", dash="dot")), row=1, col=1)
        fig.add_trace(go.Scatter(x=dates, y=df_plot["BB_LOW"], mode="lines", name="布林下軌",
                                 line=dict(width=1, color="rgba(150,150,150,0.45)", dash="dot")), row=1, col=1)

    for col, color, name in [("MA5", "#ff9800", "MA5"), ("MA20", "#2196f3", "MA20"), ("MA60", "#9c27b0", "MA60")]:
        if df_plot[col].notna().any():
            fig.add_trace(go.Scatter(x=dates, y=df_plot[col], mode="lines", name=name, line=dict(width=1.4, color=color)), row=1, col=1)

    y_min_all, y_max_all = float(df_plot["Low"].min()), float(df_plot["High"].max())

    if tomorrow_pred:
        next_x = "明日預測"
        p_open, p_high, p_low, p_close = tomorrow_pred["pred_open"], tomorrow_pred["pred_high"], tomorrow_pred["pred_low"], tomorrow_pred["pred_close"]
        p_color, p_label, p_chg, p_dir = tomorrow_pred["color"], tomorrow_pred["label"], tomorrow_pred["pred_chg_pct"], tomorrow_pred["direction"]

        fig.add_trace(go.Candlestick(
            x=[next_x], open=[p_open], high=[p_high], low=[p_low], close=[p_close],
            name=f"明日預測({tomorrow_pred['short_tag']})",
            increasing=dict(line=dict(color="#ef5350", width=2), fillcolor="rgba(239, 83, 80, 0.35)"),
            decreasing=dict(line=dict(color="#26a69a", width=2), fillcolor="rgba(38, 166, 154, 0.35)"),
        ), row=1, col=1)

        marker_y = p_high * 1.006 if p_dir == "up" else (p_low * 0.994 if p_dir == "down" else p_close)
        ay_shift = -34 if p_dir != "down" else 34

        fig.add_trace(go.Scatter(
            x=[next_x], y=[marker_y], mode="markers", showlegend=False,
            marker=dict(symbol=tomorrow_pred["symbol_shape"], size=15, color=p_color, line=dict(color="white", width=1.5)),
        ), row=1, col=1)

        fig.add_annotation(
            x=next_x, y=marker_y, text=f"<b>{p_label} ({p_chg:+.1f}%)<br>預估 {p_close}</b>",
            showarrow=True, arrowhead=2, arrowsize=1.1, arrowwidth=1.6, arrowcolor=p_color,
            ax=-36, ay=ay_shift, bgcolor=p_color, bordercolor="white", borderwidth=1.2, borderpad=4,
            font=dict(color="white", size=11), row=1, col=1,
        )
        y_min_all, y_max_all = min(y_min_all, p_low * 0.985), max(y_max_all, p_high * 1.015)

    fig.add_hline(y=zones["tp1"], line_dash="dash", line_color="#ef5350", line_width=1.1, annotation_text=f"出手參考 {zones['tp1']}", annotation_position="top left", row=1, col=1)
    fig.add_hline(y=zones["short_entry_high"], line_dash="dash", line_color="#ff9800", line_width=1.1, annotation_text=f"入手參考 {zones['short_entry_high']}", annotation_position="bottom left", row=1, col=1)
    fig.add_hline(y=zones["stop_loss"], line_dash="dot", line_color="#26a69a", line_width=1.1, annotation_text=f"停損防守 {zones['stop_loss']}", annotation_position="bottom right", row=1, col=1)

    fig.add_trace(go.Bar(x=dates, y=df_plot["Volume"], name="成交量", marker_color=vol_colors, showlegend=False), row=2, col=1)
    y_pad = (y_max_all - y_min_all) * 0.08
    fig.update_yaxes(range=[max(0.01, y_min_all - y_pad), y_max_all + y_pad], row=1, col=1)
    fig.update_layout(title=title, height=520, margin=dict(l=8, r=12, t=44, b=10), xaxis_rangeslider_visible=False,
                      hovermode="x unified", dragmode=False, legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1))
    fig.update_xaxes(type="category", nticks=6)
    return fig


# ================= 初始化狀態 =================
_init_watchlist_state()

# 側邊欄選填設定（FinMind 免費 Token，可提高 API 次數上限）
with st.sidebar:
    st.markdown("### ⚙️ 進階資料源設定（選填）")
    st.text_input(
        "FinMind 免費 API Token",
        type="password",
        key="finmind_token",
        help="不填也可正常使用（每小時 300 次）；免費註冊 FinMind 取得 Token 後填入可提升至每小時 600 次，8 季財報與近 3 月營收更穩更快。",
    )
    st.caption("💡 篩選與財報數據全數直連證交所、櫃買中心、FinMind 與 Yahoo Finance 原始資料，免除 AI 幻覺算錯風險。")

# ================= 主畫面標題 =================
h1, h2 = st.columns([4, 1])
with h1:
    st.title("📈 台股全方位量化篩選＆法人資金系統")
with h2:
    if st.button("🔄 更新即時資料", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

tab_screen, tab_sector, tab_single, tab_daily, tab_watch, tab_vol = st.tabs([
    "🏆 每日嚴選7條件篩選",
    "💰 10大族群資金流向",
    "🎯 個股診斷＆8季河流圖",
    "📅 每日台股全市場排行",
    "⭐ 自選股短長線排行",
    "📊 全市場成交量＆資金排行",
])

with st.spinner("載入證交所每日行情與當天全球市場風向..."):
    daily_df, daily_date = fetch_daily_twse_full()
    macro_pulse = fetch_global_market_pulse()

# ==============================================================================
#  Tab 1: 每日嚴選 7 條件篩選（上市＋上櫃雙階段漏斗精準篩選）
# ==============================================================================
with tab_screen:
    st.markdown("### 🏆 台股上市櫃「基本面 × 籌碼面」每日 7 條件嚴選篩選器")
    st.caption(
        "預設完全套用你的 7 大嚴選條件：**① 近3個月月營收年增率 > 20%**｜**② 毛利率連續兩季改善**｜**③ 營業利益率未惡化**｜"
        "**④ 外資近10日買超**｜**⑤ 投信近10日同步買超**｜**⑥ 負債比 < 50%**｜**⑦ 近四季自由現金流為正**。"
    )

    with st.expander("⚙️ 自訂篩選門檻（預設即為你的 7 條件）", expanded=False):
        s_c1, s_c2, s_c3 = st.columns(3)
        min_rev_yoy = s_c1.number_input("近 3 個月營收年增率最低門檻 (%)", value=20.0, step=5.0)
        max_debt_ratio = s_c2.number_input("最高負債比上限 (%)", value=50.0, step=5.0)
        max_deep_check = s_c3.slider("階段二財報深查上限（檔數）", min_value=15, max_value=60, value=35, step=5)

    if st.button("🚀 執行今日全市場上市櫃 7 條件嚴選篩選", type="primary", use_container_width=True):
        with st.spinner("階段 1/2：正在抓取全市場上市＋上櫃近 10 日三大法人買賣超與最新月營收..."):
            insti_df, valid_dates = fetch_recent_10d_institutional(target_days=10)
            rev_snap = fetch_all_monthly_revenue_snapshot()

        if insti_df.empty or rev_snap.empty:
            st.error("暫時無法取得證交所／櫃買中心近 10 日法人或月營收資料，請稍後再試。")
        else:
            st.session_state["insti_cache_df"] = insti_df
            st.session_state["insti_cache_dates"] = valid_dates

            # 彙總全市場近 10 日外資與投信買賣超
            agg_insti = (
                insti_df.groupby(["code", "name", "market"], as_index=False)[["foreign_lots", "trust_lots", "total_lots"]]
                .sum()
            )
            # 初篩條件：外資近 10 日買超 > 0 且 投信近 10 日買超 > 0
            dual_buy = agg_insti[(agg_insti["foreign_lots"] > 0) & (agg_insti["trust_lots"] > 0)].copy()

            merged = dual_buy.merge(
                rev_snap[["code", "latest_yoy", "cum_yoy", "rev_ym"]],
                on="code",
                how="inner",
            )
            # 交集最新月營收 YoY > 門檻
            stage1_pass = merged[merged["latest_yoy"].notna() & (merged["latest_yoy"] >= min_rev_yoy)].copy()
            stage1_pass = stage1_pass.sort_values(["trust_lots", "foreign_lots"], ascending=False)

            st.info(
                f"📊 階段 1 初篩完成（法人統計期間：{valid_dates[0]} ～ {valid_dates[-1]}）："
                f"全市場「外資＋投信近 10 日同步買超」共 **{len(dual_buy)}** 檔，"
                f"疊加「最新月營收 YoY ≥ {min_rev_yoy:.0f}%」後剩 **{len(stage1_pass)}** 檔進入階段 2 財報精算。"
            )

            candidates = stage1_pass.head(max_deep_check)
            token_now = st.session_state.get("finmind_token", "")
            deep_results = []
            prog = st.progress(0.0, text="階段 2/2：正在逐檔驗證近 3 月營收、毛利率、營益率、負債比與自由現金流...")

            total_cand = max(len(candidates), 1)
            for idx, (_, row) in enumerate(candidates.iterrows()):
                code = row["code"]
                mkt = row["market"]
                sym = f"{code}.TW" if mkt == "上市" else f"{code}.TWO"

                rev3 = fetch_3m_revenue_yoy(code, token=token_now, snapshot_yoy=row["latest_yoy"])
                fund = fetch_quarterly_fundamentals_8q(code, sym, token=token_now)

                # 檢核 7 大條件
                c1_rev3 = (rev3["min_yoy"] is not None) and (rev3["min_yoy"] >= min_rev_yoy)
                c2_gm = fund["gm_improve_2q"] is True
                c3_om = fund["om_not_worse"] is True
                c4_foreign = float(row["foreign_lots"]) > 0
                c5_trust = float(row["trust_lots"]) > 0
                c6_debt = (fund["latest_debt_ratio"] is not None) and (fund["latest_debt_ratio"] < max_debt_ratio)
                c7_fcf = (fund["ttm_fcf_yi"] is not None) and (fund["ttm_fcf_yi"] > 0)

                passed_cnt = sum([c1_rev3, c2_gm, c3_om, c4_foreign, c5_trust, c6_debt, c7_fcf])

                df_q = fund["df_q"]
                gm_txt = "無資料"
                om_txt = "無資料"
                if not df_q.empty and "gross_margin" in df_q.columns and df_q["gross_margin"].notna().sum() >= 3:
                    gs = df_q["gross_margin"].dropna().tail(3).tolist()
                    gm_txt = f"{gs[0]:.1f}%→{gs[1]:.1f}%→{gs[2]:.1f}%"
                elif not df_q.empty and "gross_margin" in df_q.columns and df_q["gross_margin"].notna().any():
                    gm_txt = f"{df_q['gross_margin'].dropna().iloc[-1]:.1f}%"

                if not df_q.empty and "op_margin" in df_q.columns and df_q["op_margin"].notna().sum() >= 2:
                    os_ = df_q["op_margin"].dropna().tail(2).tolist()
                    om_txt = f"{os_[0]:.1f}%→{os_[1]:.1f}%"

                rev3_txt = " / ".join(f"{x:+.0f}%" for x in rev3["yoy_3m"]) if rev3["yoy_3m"] else "無資料"

                deep_results.append({
                    "代號": code,
                    "名稱": row["name"],
                    "市場": mkt,
                    "符合條件數": passed_cnt,
                    "全達標": "🏆 7/7" if passed_cnt == 7 else f"{passed_cnt}/7",
                    "近3月營收YoY": rev3_txt,
                    "①營收>20%": "✅" if c1_rev3 else "❌",
                    "毛利率近3季": gm_txt,
                    "②毛利連2升": "✅" if c2_gm else "❌",
                    "營益率近2季": om_txt,
                    "③營益未惡化": "✅" if c3_om else "❌",
                    "④外資10日(張)": int(round(row["foreign_lots"])),
                    "⑤投信10日(張)": int(round(row["trust_lots"])),
                    "負債比(%)": fund["latest_debt_ratio"],
                    "⑥負債<50%": "✅" if c6_debt else "❌",
                    "近4季FCF(億)": fund["ttm_fcf_yi"],
                    "⑦FCF>0": "✅" if c7_fcf else "❌",
                })
                prog.progress((idx + 1) / total_cand, text=f"階段 2/2：已檢核 {idx + 1}/{total_cand} 檔（{code} {row['name']}）")

            prog.empty()
            st.session_state["screener_7_df"] = pd.DataFrame(deep_results)
            st.session_state["screener_7_period"] = f"{valid_dates[0]} ～ {valid_dates[-1]}"

    if "screener_7_df" in st.session_state:
        res7 = st.session_state["screener_7_df"]
        period_txt = st.session_state.get("screener_7_period", "")
        if res7.empty:
            st.warning("目前盤勢下沒有任何個股同時通過「外資＋投信近 10 日同步買超且最新月營收 YoY ≥ 門檻」，建議稍微放寬上方營收門檻重試。")
        else:
            perfect_df = res7[res7["符合條件數"] == 7].sort_values(["⑤投信10日(張)", "④外資10日(張)"], ascending=False)
            near_df = res7.sort_values(["符合條件數", "⑤投信10日(張)", "④外資10日(張)"], ascending=False)

            st.markdown(f"#### 🏆 7 項條件【全數達標】嚴選名單（共 **{len(perfect_df)}** 檔 ｜ 籌碼期間：{period_txt}）")
            if not perfect_df.empty:
                show_cols = [
                    "代號", "名稱", "市場", "近3月營收YoY", "毛利率近3季", "營益率近2季",
                    "④外資10日(張)", "⑤投信10日(張)", "負債比(%)", "近4季FCF(億)"
                ]
                st.dataframe(perfect_df[show_cols], use_container_width=True, hide_index=True)
            else:
                st.info("今日暫無「7 項條件 100% 同時滿分」的個股（屬於極嚴苛標準的正常現象），請參考下方「達標 5～6 項」的優質潛力清單：")

            st.markdown("#### 📋 全部初篩候選股逐項檢核明細（方便自行抽查核對數字）")
            detail_cols = [
                "全達標", "代號", "名稱", "市場",
                "①營收>20%", "近3月營收YoY",
                "②毛利連2升", "毛利率近3季",
                "③營益未惡化", "營益率近2季",
                "④外資10日(張)", "⑤投信10日(張)",
                "⑥負債<50%", "負債比(%)",
                "⑦FCF>0", "近4季FCF(億)",
            ]
            st.dataframe(near_df[detail_cols], use_container_width=True, hide_index=True)
    else:
        st.info("👆 點擊上方「🚀 執行今日全市場上市櫃 7 條件嚴選篩選」按鈕，系統會自動串接證交所、櫃買中心與財報原始資料，產出可逐項核對的嚴選表格。")

# ==============================================================================
#  Tab 2: 10 大族群法人資金流向（資金加速流入 / 流入放緩 / 加速流出）
# ==============================================================================
with tab_sector:
    st.markdown("### 💰 台股 10 大主流族群法人資金流向儀表板")
    st.caption(
        "自動比對 **AI 伺服器、PCB、散熱、電源、半導體設備、IC 設計、記憶體、航運、金融、重電** 十大族群，"
        "比較「前 5 日 vs 近 5 日」外資與投信真實買賣超力道，歸類為**「資金加速流入」、「流入放緩」、「加速流出」**。"
    )

    if st.button("🚀 掃描 10 大族群近 10 日法人資金流向", type="primary", use_container_width=True):
        if "insti_cache_df" in st.session_state and not st.session_state["insti_cache_df"].empty:
            insti_df = st.session_state["insti_cache_df"]
            valid_dates = st.session_state["insti_cache_dates"]
        else:
            with st.spinner("正在抓取近 10 個交易日上市＋上櫃三大法人買賣超資料..."):
                insti_df, valid_dates = fetch_recent_10d_institutional(target_days=10)
                st.session_state["insti_cache_df"] = insti_df
                st.session_state["insti_cache_dates"] = valid_dates

        if insti_df.empty:
            st.error("暫時無法取得近 10 日三大法人資料，請稍後再試。")
        else:
            sec_df = compute_sector_fund_flows(insti_df, valid_dates, daily_df)
            st.session_state["sector_flow_df"] = sec_df
            st.session_state["sector_flow_period"] = f"{valid_dates[0]} ～ {valid_dates[-1]}"

    if "sector_flow_df" in st.session_state and not st.session_state["sector_flow_df"].empty:
        sec_df = st.session_state["sector_flow_df"]
        st.caption(f"📅 法人買賣超統計區間：{st.session_state.get('sector_flow_period', '')}（依成分股最新收盤價估算法人淨買賣超金額）")

        # 三大分類卡片摘要
        acc_in = sec_df[sec_df["資金狀態"].str.contains("加速流入")]["產業族群"].tolist()
        slow_in = sec_df[sec_df["資金狀態"].str.contains("放緩")]["產業族群"].tolist()
        acc_out = sec_df[sec_df["資金狀態"].str.contains("加速流出")]["產業族群"].tolist()

        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            st.error(f"**🔥 資金加速流入**\n\n{'、'.join(acc_in) if acc_in else '目前無明顯加速流入族群'}")
        with sc2:
            st.warning(f"**🌤️ 流入放緩／整理**\n\n{'、'.join(slow_in) if slow_in else '目前無'}")
        with sc3:
            st.success(f"**❄️ 資金加速流出**\n\n{'、'.join(acc_out) if acc_out else '目前無明顯加速流出族群'}")

        # 視覺化長條圖：前5日 vs 近5日法人淨額比較
        fig_sec = go.Figure()
        fig_sec.add_trace(go.Bar(
            name="前 5 日法人淨額(億)",
            x=sec_df["產業族群"],
            y=sec_df["前5日淨額(億)"],
            marker_color="rgba(144, 164, 174, 0.7)",
        ))
        fig_sec.add_trace(go.Bar(
            name="近 5 日法人淨額(億)",
            x=sec_df["產業族群"],
            y=sec_df["近5日淨額(億)"],
            marker_color=["#ef5350" if v >= 0 else "#26a69a" for v in sec_df["近5日淨額(億)"]],
        ))
        fig_sec.update_layout(
            barmode="group",
            title="10 大族群：前 5 日 vs 近 5 日法人資金變化（億元）",
            height=380,
            margin=dict(l=10, r=10, t=45, b=10),
            dragmode=False,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_sec, use_container_width=True, config={"displayModeBar": False})

        st.dataframe(sec_df, use_container_width=True, hide_index=True)
        st.caption("⚠️ 提醒：法人買賣超屬於籌碼動向參考，並非無腦跟單訊號；外資與投信隨時可能反手調節，請搭配基本面與技術面紀律操作。")
    else:
        st.info("👆 點擊上方按鈕，一眼看懂近期法人大資金正在灌入或撤出哪幾個產業族群。")

# ==============================================================================
#  Tab 3: 個股深度診斷 ＋ 明日 K 線標記 ＋ 近 8 季財報與本益比河流圖
# ==============================================================================
with tab_single:
    code_input = st.text_input(
        "輸入台股／ETF／美股代號（例如：2330、00878、2382、3017、2603、NVDA）",
        value="2330",
    )

    if code_input:
        name_hint = None
        clean_c = code_input.strip().upper().replace(".TW", "").replace(".TWO", "")
        if not daily_df.empty and clean_c in set(daily_df["代號"]):
            name_hint = daily_df.loc[daily_df["代號"] == clean_c, "名稱"].iloc[0]

        with st.spinner("正在整合 K 線指標、巴菲特基本面、近 8 季財報與當天全球消息..."):
            stock_data = fetch_stock_data(code_input, name_hint=name_hint)
            s_name = stock_data["name"] if stock_data else (name_hint or clean_c)
            stock_news, stock_news_score = fetch_stock_news(clean_c, s_name)

        if not stock_data:
            st.error(f"找不到代號「{code_input}」，請確認是否輸入正確（上櫃股可直接輸入 4 碼）。")
        else:
            res = analyze_stock(stock_data, macro_pulse=macro_pulse, stock_news=stock_news, stock_news_score=stock_news_score)
            z, p5, tm, dw = res["zones"], res["prob_5d"], res["tomorrow_pred"], res["dyn_weights"]

            title_c1, title_c2 = st.columns([4, 1])
            with title_c1:
                st.subheader(f"{res['name']}（{res['symbol']}） ｜ 資料日期：{res['date']}")
            with title_c2:
                if res["code"] in st.session_state["watchlist_codes"]:
                    st.button("✅ 已在自選股", disabled=True, use_container_width=True, key="in_wl_btn")
                else:
                    st.button("⭐ 加入自選股", use_container_width=True, key="add_wl_from_single",
                              on_click=_cb_add_from_single, args=(res["code"],))

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("最新收盤／成交價", f"{res['close']}", f"{res['chg_pct']:+.2f}%")
            c2.metric("🔮 明日預測標記", tm["label"], f"{tm['pred_chg_pct']:+.2f}%（預估 {tm['pred_close']}）")
            c3.metric("🔥 短線評分（1~20日）", f"{res['short_score']} / 100")
            c4.metric("💎 長線評分（巴菲特價值）", f"{res['long_score']} / 100")

            in_tab1, in_tab2, in_tab3 = st.tabs([
                "📈 K線預測與進出計畫",
                "📊 近 8 季財報＆本益比河流圖",
                "📋 短長線加減分明細",
            ])

            with in_tab1:
                fig = plot_advanced_kline(
                    stock_data["df"],
                    f"{res['name']}（{res['symbol']}）K 線走勢與【明日預測：{tm['label']}】標記",
                    z, tomorrow_pred=tm,
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                st.caption(f"🔮 **明日 K 線預測依據**：{tm['reason_summary']}（預估明日區間：{tm['pred_low']} ～ {tm['pred_high']}）")

                st.markdown("#### 🎲 未來 5 個交易日上升率 vs 下跌率評估（自動動態比重）")
                st.caption(
                    f"🤖 **自動判定族群**：`{dw['group_name']}` ｜ **自動偵測時機**：{dw['timing_label']} ｜ "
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
                            st.dataframe(pd.DataFrame([{"情緒": x["tag"], "新聞標題": x["title"]} for x in g_news]), use_container_width=True, hide_index=True)
                    with n_col2:
                        st.markdown(f"**🏢 {res['name']} 近期相關消息**")
                        if stock_news:
                            st.dataframe(pd.DataFrame([{"情緒": x["tag"], "新聞標題": x["title"]} for x in stock_news]), use_container_width=True, hide_index=True)
                        else:
                            st.caption("近兩日無重大個股獨立新聞。")

                rec1, rec2 = st.columns(2)
                with rec1:
                    st.info(f"**短線操作推薦：{res['short_action']}**")
                with rec2:
                    st.success(f"**長線操作推薦：{res['long_action']}**")
                if res["buffett_pass_list"]:
                    st.caption("🏛️ **已通過的巴菲特價值心法指標**：" + " ｜ ".join(f"✅ {x}" for x in res["buffett_pass_list"]))

                p_col1, p_col2 = st.columns(2)
                with p_col1:
                    st.markdown("**⚡ 短線波段作戰計畫（1～4 週）**")
                    st.dataframe(pd.DataFrame([
                        {"項目": "推薦入手價區間", "參考價位": f"{z['short_entry_low']} ～ {z['short_entry_high']}", "操作原則": "拉回支撐分批接，不追過熱長紅"},
                        {"項目": "第一出手價（減碼）", "參考價位": f"{z['tp1']}", "操作原則": "達短線壓力區可先獲利了結一半"},
                        {"項目": "第二出手價（目標）", "參考價位": f"{z['tp2']}", "操作原則": "波段延伸目標，或改用 5 日線移動停利"},
                        {"項目": "紀律停損防守價", "參考價位": f"{z['stop_loss']}", "操作原則": f"跌破務必執行風控（風報比 1:{z['rr_ratio']}）"},
                    ]), use_container_width=True, hide_index=True)
                with p_col2:
                    st.markdown("**🛡️ 長線巴菲特安全邊際與區間預估**")
                    st.dataframe(pd.DataFrame([
                        {"項目": "預估短線區間（5日）", "參考價位": f"低 {z['short_pred_low']} ～ 高 {z['short_pred_high']}", "模型依據": f"ATR({z['atr']}) + 樞紐點模型"},
                        {"項目": "預估波段區間（20日）", "參考價位": f"低 {z['swing_pred_low']} ～ 高 {z['swing_pred_high']}", "模型依據": "布林通道 + 20日高低位階"},
                        {"項目": "長線分批入手價", "參考價位": f"首批 {z['long_entry_1']} ／ 甜甜價 {z['long_entry_2']}", "模型依據": "季線／年線與斐波那契安全邊際"},
                        {"項目": "長線獲利出手區", "參考價位": f"{z['long_exit']} 以上", "模型依據": f"年線過熱區（52週位階 {z['pos_52w']}%）"},
                    ]), use_container_width=True, hide_index=True)

            with in_tab2:
                st.markdown(f"#### 📊 {res['name']}（{res['code']}）近 8 季財報趨勢圖、摘要與本益比河流圖")
                with st.spinner("正在抓取近 8 季財報數據與計算本益比河流圖..."):
                    fund_8q = fetch_quarterly_fundamentals_8q(res["code"], res["symbol"], token=st.session_state.get("finmind_token", ""))

                df_q = fund_8q["df_q"]
                if not df_q.empty:
                    # 1. 財報自動重點摘要
                    st.markdown("**📝 財報關鍵變化自動摘要（直連原始財報計算）**")
                    for note in fund_8q["summary_notes"]:
                        st.markdown(f"- {note}")

                    # 2. 近 8 季營收／毛利率／營益率／EPS／自由現金流趨勢圖
                    fig_8q = plot_8q_financial_charts(df_q, f"{res['name']}（{res['code']}）")
                    st.plotly_chart(fig_8q, use_container_width=True, config={"displayModeBar": False})

                    # 3. 本益比河流圖
                    fig_pe, pe_summary = plot_pe_river_chart(stock_data["df"], df_q, stock_data.get("info") or {}, f"{res['name']}（{res['code']}）")
                    if fig_pe is not None:
                        st.plotly_chart(fig_pe, use_container_width=True, config={"displayModeBar": False})
                        st.info(f"🌊 **本益比河流圖判讀**：{pe_summary}")
                    else:
                        st.caption(f"ℹ️ {pe_summary}")

                    # 4. 原始季度數據表格（方便使用者抽查驗證）
                    st.markdown("**🔍 近 8 季原始財報明細表（供抽查核對）**")
                    rename_map = {
                        "quarter": "季度",
                        "revenue_yi": "營收(億)",
                        "gross_margin": "毛利率(%)",
                        "op_margin": "營益率(%)",
                        "eps": "單季EPS(元)",
                        "fcf_yi": "自由現金流(億)",
                        "debt_ratio": "負債比(%)",
                    }
                    show_q_cols = [c for c in rename_map.keys() if c in df_q.columns]
                    st.dataframe(df_q[show_q_cols].rename(columns=rename_map).iloc[::-1], use_container_width=True, hide_index=True)
                else:
                    st.warning("此標的（如 ETF 或新上市股）暫無完整季度財報資料可繪製 8 季趨勢圖。")

            with in_tab3:
                d_tab1, d_tab2 = st.tabs(["📋 短線加減分明細", "🏛️ 長線巴菲特價值加減分明細"])
                with d_tab1:
                    st.dataframe(pd.DataFrame(res["short_details"]), use_container_width=True, hide_index=True)
                with d_tab2:
                    st.dataframe(pd.DataFrame(res["long_details"]), use_container_width=True, hide_index=True)

# ==============================================================================
#  Tab 4: 每日台股全市場排行
# ==============================================================================
with tab_daily:
    date_label = f"（資料日期：{daily_date}）" if daily_date else ""
    st.markdown(f"### 📅 每日台股全市場綜合排行 {date_label}")

    q_map = macro_pulse.get("quotes", {})
    if q_map:
        g_cols = st.columns(min(len(q_map), 6))
        for idx, (sym, q) in enumerate(list(q_map.items())[:6]):
            g_cols[idx].metric(q["name"], f"{q['price']}", f"{q['chg_pct']:+.2f}%")

    if daily_df.empty:
        st.warning("目前暫時無法連線證交所 OpenAPI，請稍後點右上角「更新即時資料」。")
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
            st.dataframe(liquid_df.sort_values(["每日綜合分", "成交金額(億)"], ascending=False).head(30)[cols_daily], use_container_width=True, hide_index=True)
        with d_sub2:
            st.dataframe(liquid_df.sort_values(["每日動能分", "漲跌幅(%)"], ascending=False).head(30)[cols_daily], use_container_width=True, hide_index=True)
        with d_sub3:
            st.dataframe(liquid_df.sort_values(["每日價值分", "殖利率(%)"], ascending=False).head(30)[cols_daily], use_container_width=True, hide_index=True)
        with d_sub4:
            st.dataframe(liquid_df.sort_values(["漲跌幅(%)", "成交金額(億)"], ascending=False).head(30)[cols_daily], use_container_width=True, hide_index=True)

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
                    z, p5, tm, dw = r["zones"], r["prob_5d"], r["tomorrow_pred"], r["dyn_weights"]
                    deep_rows.append({
                        "代號": r["code"], "名稱": r["name"], "收盤價": r["close"],
                        "明日預測": f"{tm['label']} ({tm['pred_chg_pct']:+.1f}%)", "明日預估價": tm["pred_close"],
                        "5日上升率(%)": p5["up_prob"], "短線分": r["short_score"],
                        "推薦入手區": f"{z['short_entry_low']}~{z['short_entry_high']}", "推薦出手價": z["tp1"],
                        "紀律停損價": z["stop_loss"], "長線分": r["long_score"], "K線:消息比重": dw["short_ratio"],
                    })
                if deep_rows:
                    st.session_state["daily_top20_deep"] = pd.DataFrame(deep_rows)

        if "daily_top20_deep" in st.session_state:
            st.dataframe(st.session_state["daily_top20_deep"].sort_values("5日上升率(%)", ascending=False), use_container_width=True, hide_index=True)

# ==============================================================================
#  Tab 5: 自選股短長線排行（網址記憶版）
# ==============================================================================
with tab_watch:
    src_badge = "🔗 已從專屬記憶網址載入" if st.session_state.get("wl_from_url") else "📋 目前為預設清單"
    st.markdown(f"### ⭐ 我的自選股清單（共 **{len(st.session_state['watchlist_codes'])}** 檔 ｜ {src_badge}）")

    if st.session_state.get("wl_notice"):
        st.success(st.session_state.pop("wl_notice"))

    add_c1, add_c2 = st.columns([3, 1])
    with add_c1:
        st.text_input("輸入股票代號快速加入（用空白或逗號隔開）", placeholder="例如：2409 2383 006208", key="quick_add_input")
    with add_c2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button("➕ 加入並記憶", use_container_width=True, on_click=_cb_quick_add)

    rem_c1, rem_c2 = st.columns([3, 1])
    with rem_c1:
        st.multiselect("點選想移除的自選股代號", options=st.session_state["watchlist_codes"], key="quick_remove_select", placeholder="需要刪除股票時點這裡選取...")
    with rem_c2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button("🗑️ 移除選取", use_container_width=True, on_click=_cb_quick_remove)

    st.text_area("完整自選股清單（也可直接編輯文字，改完請點下方按鈕儲存並掃描）", key="watchlist_editor", height=82)

    btn_c1, btn_c2 = st.columns([3, 1])
    with btn_c1:
        st.button("💾 儲存清單並掃描排行（含明日預測標記）", type="primary", use_container_width=True, on_click=_cb_save_and_scan)
    with btn_c2:
        st.button("↩️ 恢復預設 28 檔", use_container_width=True, on_click=_cb_reset_default)

    st.info("📌 **手機永久記憶**：每次增減自選股後，系統會自動把清單寫入目前網址（`?wl=...`），把新網址重新「加到主畫面」或書籤即可永久保留。")

    if st.session_state.pop("trigger_watch_scan", False):
        codes = tuple(st.session_state["watchlist_codes"])
        name_pairs = tuple(zip(daily_df[daily_df["代號"].isin(codes)]["代號"], daily_df[daily_df["代號"].isin(codes)]["名稱"])) if not daily_df.empty else ()
        with st.spinner(f"正在掃描 {len(codes)} 檔自選股並計算明日 K 線預測..."):
            batch_data = fetch_batch_scan(codes, name_pairs)
            rows = []
            for code, d in batch_data.items():
                r = analyze_stock(d, macro_pulse=macro_pulse)
                z, p5, tm, dw = r["zones"], r["prob_5d"], r["tomorrow_pred"], r["dyn_weights"]
                rows.append({
                    "代號": r["code"], "名稱": r["name"], "最新價": r["close"], "漲跌(%)": r["chg_pct"],
                    "明日預測": f"{tm['label']} ({tm['pred_chg_pct']:+.1f}%)", "明日預估價": tm["pred_close"],
                    "5日上升率(%)": p5["up_prob"], "5日下跌率(%)": p5["down_prob"],
                    "短線分": r["short_score"], "短線建議": r["short_action"],
                    "長線分": r["long_score"], "長線建議": r["long_action"], "總分": r["total_score"],
                    "推薦入手": f"{z['short_entry_low']}~{z['short_entry_high']}", "推薦出手": z["tp1"],
                    "紀律停損": z["stop_loss"], "長線甜甜價": z["long_entry_2"],
                    "K線:消息比重": dw["short_ratio"], "量比": r["vol_ratio"], "成交張數": r["vol_lots"],
                })
        if rows:
            st.session_state["df_rank"] = pd.DataFrame(rows)
        else:
            st.warning("未抓到有效資料，請稍後再試或檢查代號。")

    if "df_rank" in st.session_state:
        df_rank = st.session_state["df_rank"]
        r_tab1, r_tab2, r_tab3, r_tab4 = st.tabs(["🔮 明日預測＆5日上升率", "🔥 短線推薦排行", "💎 長線價值排行", "🏆 綜合總分排行"])
        with r_tab1:
            st.dataframe(df_rank.sort_values("5日上升率(%)", ascending=False)[["代號", "名稱", "最新價", "明日預測", "明日預估價", "5日上升率(%)", "5日下跌率(%)", "推薦入手", "推薦出手", "紀律停損"]], use_container_width=True, hide_index=True)
        with r_tab2:
            st.dataframe(df_rank.sort_values(["短線分", "5日上升率(%)"], ascending=False)[["代號", "名稱", "最新價", "明日預測", "短線分", "5日上升率(%)", "短線建議", "推薦入手", "推薦出手", "紀律停損"]], use_container_width=True, hide_index=True)
        with r_tab3:
            st.dataframe(df_rank.sort_values(["長線分", "總分"], ascending=False)[["代號", "名稱", "最新價", "漲跌(%)", "長線分", "長線建議", "長線甜甜價", "推薦出手"]], use_container_width=True, hide_index=True)
        with r_tab4:
            st.dataframe(df_rank.sort_values("總分", ascending=False)[["代號", "名稱", "總分", "短線分", "長線分", "明日預測", "5日上升率(%)", "最新價", "漲跌(%)"]], use_container_width=True, hide_index=True)

# ==============================================================================
#  Tab 6: 全市場成交量＆資金排行
# ==============================================================================
with tab_vol:
    st.markdown("### 📊 台灣上市全市場交易量與大資金流向排行")
    v_tab1, v_tab2, v_tab3 = st.tabs(["🔥 全市場成交張數 Top 20", "💵 全市場成交金額（資金流向）Top 20", "⚡ 自選池爆量倍數（量比）排行"])
    cols_vol = ["代號", "名稱", "收盤價", "漲跌幅(%)", "成交張數", "成交金額(億)", "每日動能分", "每日價值分"]
    with v_tab1:
        if not daily_df.empty:
            st.dataframe(daily_df.sort_values("成交張數", ascending=False).head(20)[cols_vol], use_container_width=True, hide_index=True)
    with v_tab2:
        if not daily_df.empty:
            st.dataframe(daily_df.sort_values("成交金額(億)", ascending=False).head(20)[cols_vol], use_container_width=True, hide_index=True)
    with v_tab3:
        if "df_rank" in st.session_state:
            st.dataframe(st.session_state["df_rank"].sort_values("量比", ascending=False)[["代號", "名稱", "最新價", "明日預測", "量比", "成交張數", "5日上升率(%)"]], use_container_width=True, hide_index=True)
        else:
            st.info("請先到「⭐ 自選股短長線排行」按一次掃描，即可查看自選股爆量倍數排行。")

st.caption("⚠️ 免責聲明：本系統所有篩選條件、8 季財報圖表、本益比河流圖、法人資金流向與價位預估均由公開歷史行情與財報資料運算而得，僅供量化研究與輔助參考，投資前請務必抽查核對並獨立評估風險。")
