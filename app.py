import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="台股全方位量化評分與價位預測系統",
    page_icon="📈",
    layout="wide",
)

# 內建台股主流權值、AI、航運、金融與熱門高股息 ETF 監控池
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


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]
    v = df["Volume"]

    # 多週期均線
    df["MA5"] = c.rolling(5).mean()
    df["MA10"] = c.rolling(10).mean()
    df["MA20"] = c.rolling(20).mean()
    df["MA60"] = c.rolling(60).mean()
    df["MA120"] = c.rolling(120).mean()
    df["MA240"] = c.rolling(240).mean()

    # 成交量均線與量比
    df["VolMA5"] = v.rolling(5).mean()
    df["VolMA20"] = v.rolling(20).mean()
    df["VolRatio"] = (v / df["VolMA5"].replace(0, np.nan)).fillna(1.0)

    # 布林通道 (20, 2)
    bb_std = c.rolling(20).std()
    df["BB_MID"] = df["MA20"]
    df["BB_UP"] = df["MA20"] + 2 * bb_std
    df["BB_LOW"] = df["MA20"] - 2 * bb_std

    # ATR(14) 真實波幅（用於高低點區間預測與紀律停損）
    prev_c = c.shift(1)
    tr = pd.concat(
        [(h - l), (h - prev_c).abs(), (l - prev_c).abs()],
        axis=1,
    ).max(axis=1)
    df["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=5, adjust=False).mean()

    # RSI(14)
    delta = c.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI14"] = (100 - (100 / (1 + rs))).fillna(50)

    # KD(9, 3, 3)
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

    # MACD(12, 26, 9)
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["DIF"] = ema12 - ema26
    df["DEA"] = df["DIF"].ewm(span=9, adjust=False).mean()
    df["MACD_HIST"] = df["DIF"] - df["DEA"]

    # 乖離率
    df["Bias20"] = (c - df["MA20"]) / df["MA20"] * 100
    df["Bias60"] = (c - df["MA60"]) / df["MA60"] * 100
    df["Bias240"] = (c - df["MA240"]) / df["MA240"] * 100
    return df


@st.cache_data(ttl=120, show_spinner=False)
def fetch_stock_data(raw_code: str):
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

                # 近一年現金殖利率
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

                cn_name = DEFAULT_STOCK_MAP.get(base_code)
                api_name = info.get("shortName") or info.get("longName") or symbol
                display_name = f"{cn_name}" if cn_name else api_name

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
def fetch_twse_market_data():
    """直接向台灣證交所 OpenAPI 抓取最新全市場上市成交量與成交金額排行"""
    url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return pd.DataFrame()
        rows = resp.json()
        parsed = []
        for r in rows:
            code = str(r.get("Code", "")).strip()
            # 過濾權證，僅保留 4 碼上市股與 00 開頭 ETF
            if not ((len(code) == 4 and code.isdigit()) or code.startswith("00")):
                continue
            try:
                vol_shares = float(str(r.get("TradeVolume", "0")).replace(",", "") or 0)
                val_ntd = float(str(r.get("TradeValue", "0")).replace(",", "") or 0)
                close = float(str(r.get("ClosingPrice", "0")).replace(",", "") or 0)
                change_str = str(r.get("Change", "0")).replace(",", "").replace("X", "")
                change = float(change_str) if change_str not in ("", "--") else 0.0
                if close <= 0 or vol_shares <= 0:
                    continue
                prev = close - change
                chg_pct = (change / prev * 100) if prev > 0 else 0.0
                parsed.append(
                    {
                        "代號": code,
                        "名稱": str(r.get("Name", "")).strip(),
                        "收盤價": round(close, 2),
                        "漲跌幅(%)": round(chg_pct, 2),
                        "成交張數": int(round(vol_shares / 1000)),
                        "成交金額(億)": round(val_ntd / 1e8, 2),
                    }
                )
            except Exception:
                continue
        return pd.DataFrame(parsed)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=180, show_spinner=False)
def fetch_batch_scan(codes_tuple: tuple):
    """批次快速下載多檔行情，加速排行榜掃描"""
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

        if len(sub_df) >= 20:
            results[base_code] = {
                "code": base_code,
                "symbol": sym,
                "name": DEFAULT_STOCK_MAP.get(base_code, sym),
                "df": add_indicators(sub_df),
                "info": {},
                "div_yield": None,
            }
        else:
            # 可能是上櫃 (.TWO)，單獨補抓一次
            fallback = fetch_stock_data(c)
            if fallback:
                results[base_code] = fallback

    return results


def calc_price_zones(df: pd.DataFrame) -> dict:
    """
    綜合 ATR(14) 波動率、樞紐點(Pivot)、布林通道、均線與斐波那契位階，
    推算短線／波段預估高低點，以及推薦入手價、出手價與紀律停損價。
    """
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

    # 樞紐點 Pivot Points (以近 5 日波段計算)
    pivot = (h5 + l5 + close) / 3
    r1 = 2 * pivot - l5
    s1 = 2 * pivot - h5

    # === 1. 低點與高點區間預測 ===
    # 未來 5 日短線區間：結合 ATR 通道與樞紐點
    short_pred_low = max(0.01, round((max(0.01, close - 1.5 * atr) + max(0.01, s1)) / 2, 2))
    short_pred_high = round(((close + 1.7 * atr) + max(r1, bb_up)) / 2, 2)
    if short_pred_low >= close:
        short_pred_low = round(max(0.01, close - 1.2 * atr), 2)
    if short_pred_high <= close:
        short_pred_high = round(close + 1.5 * atr, 2)

    # 未來 20 日波段區間：結合 ATR、布林與近月高低位
    swing_pred_low = round(max(0.01, min(l20, bb_low, close - 2.4 * atr)), 2)
    swing_pred_high = round(max(h20, bb_up, close + 2.8 * atr), 2)

    # === 2. 短線推薦入手價、停損價、出手價 ===
    bias20 = float(latest["Bias20"]) if pd.notna(latest["Bias20"]) else 0.0
    if close > ma20 and bias20 <= 8.0:
        # 多頭健康：回測 MA5～MA20 區間接
        entry_high = min(close, max(ma5, close - 0.15 * atr))
        entry_low = max(ma20 * 0.995, close - 0.9 * atr)
    elif close > ma20 and bias20 > 8.0:
        # 短線過熱：不追高，拉回 MA10～MA5 再看
        entry_high = min(close * 0.985, ma5)
        entry_low = min(entry_high * 0.98, max(ma10, ma20))
    else:
        # 偏弱整理：等回測下緣支撐或站回月線再動作
        entry_high = min(close, ma20)
        entry_low = max(0.01, min(entry_high * 0.98, max(bb_low, l20)))

    if entry_low > entry_high:
        entry_low, entry_high = entry_high * 0.98, entry_high
    entry_low = round(max(0.01, entry_low), 2)
    entry_high = round(max(entry_low, entry_high), 2)
    entry_mid = (entry_low + entry_high) / 2

    # 紀律停損價：控制單筆風險約在 3.5%～8.5%（或 1.5x ATR）
    raw_stop = min(entry_low - 1.4 * atr, l20 * 0.99)
    min_stop = entry_mid * 0.915  # 最多不超過 8.5% 停損
    max_stop = entry_mid * 0.965  # 至少預留 3.5% 洗盤空間
    stop_loss = round(max(0.01, min(max(raw_stop, min_stop), max_stop)), 2)

    risk = max(entry_mid - stop_loss, close * 0.02)

    # 分批出手價：兼顧壓力區與至少 1.8～2.8 倍風報比
    tp1 = round(max(entry_mid + 1.8 * risk, bb_up, h20 * 0.995), 2)
    tp2 = round(max(tp1 + 1.2 * atr, entry_mid + 2.8 * risk, h60), 2)
    rr_ratio = round((tp1 - entry_mid) / risk, 2) if risk > 0 else 2.0

    # === 3. 長線推薦入手價與出手價 ===
    # 斐波那契 60 日回撤與季線／年線支撐
    fib_382 = h60 - (h60 - l60) * 0.382
    fib_618 = h60 - (h60 - l60) * 0.618

    long_entry_1 = round(min(close, max(ma60, fib_382 * 0.98)), 2)
    if long_entry_1 >= close * 0.995:
        long_entry_1 = round(min(close * 0.98, ma60 if ma60 < close else close * 0.96), 2)

    long_entry_2 = round(min(long_entry_1 * 0.94, max(0.01, min(ma120, ma240, fib_618))), 2)
    long_entry_2 = max(0.01, long_entry_2)

    long_exit = round(max(h250 * 1.03, ma240 * 1.22, close * 1.18), 2)

    # 52 週位階百分比 (0% = 近一年最低點, 100% = 近一年最高點)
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


def analyze_stock(data: dict) -> dict:
    """同時計算【短線評分 + 推薦】、【長線評分 + 推薦】與【高低點／進出價位】"""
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

    # ================= A. 短線高勝率規則評分 =================
    s_score = 50
    s_details = []

    def add_s(item, val, pts, note):
        nonlocal s_score
        s_score += pts
        sign = f"+{pts}" if pts > 0 else str(pts)
        s_details.append({"短線因子": item, "目前數值": val, "加減分": sign, "規則判讀": note})

    # 1. 趨勢模板：均線多頭排列
    ma5, ma20, ma60 = latest["MA5"], latest["MA20"], latest["MA60"]
    if pd.notna(ma5) and pd.notna(ma20) and pd.notna(ma60):
        if close > ma5 > ma20 > ma60:
            add_s("均線趨勢模板", "四線多頭排列", 16, "符合順勢交易核心：短中長均線同步向上")
        elif close > ma20 and ma20 > ma60:
            add_s("均線趨勢模板", "站穩月線與季線", 10, "中期多方架構完整，拉回可找買點")
        elif close > ma5 and close > ma20:
            add_s("均線趨勢模板", "站上5日與20日線", 6, "短線轉強翻多")
        elif close < ma5 < ma20 < ma60:
            add_s("均線趨勢模板", "空頭排列", -16, "上方均線層層反壓，短線切忌接刀")
        elif close < ma20:
            add_s("均線趨勢模板", "跌破月線", -10, "跌破生命線，短線偏弱整理")
        else:
            add_s("均線趨勢模板", "均線糾結", 0, "方向待表態，等帶量突破")

    # 2. 量價表態法則（O'Neil 帶量上攻）
    if chg_pct >= 1.5 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", f"量比 {vol_ratio:.2f}x / 漲 {chg_pct:+.1f}%", 12, "明顯放量收紅，主力資金點火表態")
    elif chg_pct > 0 and vol_ratio >= 1.2:
        add_s("量價攻擊訊號", f"量比 {vol_ratio:.2f}x", 6, "溫和價漲量增，買盤承接良好")
    elif chg_pct <= -2.0 and vol_ratio >= 1.5:
        add_s("量價攻擊訊號", f"量比 {vol_ratio:.2f}x / 跌 {chg_pct:+.1f}%", -10, "爆量長黑，籌碼鬆動警訊")
    elif chg_pct < 0 and vol_ratio < 0.75:
        add_s("量價攻擊訊號", f"縮量回測 {vol_ratio:.2f}x", 3, "量縮拉回，賣壓不重屬健康洗盤")
    else:
        add_s("量價攻擊訊號", f"量比 {vol_ratio:.2f}x", 0, "量能平穩")

    # 3. KD 轉折法則
    k, d = float(latest["K"]), float(latest["D"])
    pk, pd_val = float(prev["K"]), float(prev["D"])
    if k > d and pk <= pd_val and k < 65:
        add_s("KD(9,3,3) 動能", f"K:{k:.1f} / D:{d:.1f}", 10, "中低檔黃金交叉，短線起漲高勝率訊號")
    elif k > d and k < 80:
        add_s("KD(9,3,3) 動能", f"K:{k:.1f} / D:{d:.1f}", 5, "KD 維持多方開口向上")
    elif k < d and pk >= pd_val and k > 70:
        add_s("KD(9,3,3) 動能", f"K:{k:.1f} / D:{d:.1f}", -9, "高檔死亡交叉，短線留意獲利回吐")
    elif k < d:
        add_s("KD(9,3,3) 動能", f"K:{k:.1f} / D:{d:.1f}", -4, "KD 開口向下偏弱")
    else:
        add_s("KD(9,3,3) 動能", f"K:{k:.1f} / D:{d:.1f}", 2, "高檔強勢鈍化，以 5 日線移動停利")

    # 4. MACD 動能柱
    hist, phist = latest["MACD_HIST"], prev["MACD_HIST"]
    if pd.notna(hist) and pd.notna(phist):
        if hist > 0 and phist <= 0:
            add_s("MACD 柱狀體", f"{hist:+.2f}", 9, "MACD 由綠翻紅，波段轉強確認")
        elif hist > 0 and hist > phist:
            add_s("MACD 柱狀體", f"{hist:+.2f}", 6, "紅柱持續擴大，上攻力道延續")
        elif hist < 0 and hist < phist:
            add_s("MACD 柱狀體", f"{hist:+.2f}", -7, "綠柱擴大，空方動能增強")
        else:
            add_s("MACD 柱狀體", f"{hist:+.2f}", 0, "動能收斂觀察中")

    # 5. 布林通道與乖離率風控（嚴禁追高法則）
    bias20 = latest["Bias20"]
    if pd.notna(bias20):
        if bias20 > 12:
            add_s("乖離與過熱風控", f"月線乖離 {bias20:+.1f}%", -12, "短線正乖離過大，追高極易套牢，務必等回檔")
        elif 0 <= bias20 <= 5.5:
            add_s("乖離與過熱風控", f"月線乖離 {bias20:+.1f}%", 6, "緊貼月線起漲區，停損好設、風報比極佳")
        elif bias20 < -10:
            add_s("乖離與過熱風控", f"月線乖離 {bias20:+.1f}%", 3, "負乖離過大有短線跌深反彈機會，但僅宜輕倉")
        else:
            add_s("乖離與過熱風控", f"月線乖離 {bias20:+.1f}%", 0, "位階處於正常波動帶")

    # 6. 風報比加分
    if zones["rr_ratio"] >= 2.2:
        add_s("期望風報比", f"1 : {zones['rr_ratio']}", 5, "潛在獲利空間明顯大於停損風險")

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

    # ================= B. 長線高勝率存股／波段評分 =================
    l_score = 50
    l_details = []

    def add_l(item, val, pts, note):
        nonlocal l_score
        l_score += pts
        sign = f"+{pts}" if pts > 0 else str(pts)
        l_details.append({"長線因子": item, "目前數值": val, "加減分": sign, "規則判讀": note})

    # 1. 52 週高低位階（長線買低不買高安全邊際）
    pos_52w = zones["pos_52w"]
    if 15 <= pos_52w <= 45:
        add_l("52週價格位階", f"{pos_52w:.1f}%（低檔區）", 14, "處於近一年相對低基期，長線安全邊際高")
    elif 45 < pos_52w <= 70:
        add_l("52週價格位階", f"{pos_52w:.1f}%（中段區）", 6, "處於合理成長區間，適合定期定額")
    elif pos_52w > 88:
        add_l("52週價格位階", f"{pos_52w:.1f}%（高檔區）", -10, "接近一年新高，長線不建議大筆追買")
    elif pos_52w < 15:
        add_l("52週價格位階", f"{pos_52w:.1f}%（破底區）", -4, "接近一年低點，須確認基本面未衰退再分批接")
    else:
        add_l("52週價格位階", f"{pos_52w:.1f}%（中高檔）", 0, "位階略偏高，建議逢回再加碼")

    # 2. 年線／季線長線結構
    ma240 = latest["MA240"]
    bias60 = latest["Bias60"]
    if pd.notna(ma240):
        bias240 = latest["Bias240"]
        if -5 <= bias240 <= 12:
            add_l("年線(240日)位階", f"乖離 {bias240:+.1f}%", 10, "股價貼近年線成本區，長線布局勝率高")
        elif bias240 > 25:
            add_l("年線(240日)位階", f"乖離 {bias240:+.1f}%", -10, "大幅高於年線成本，長線獲利了結賣壓較重")
        elif bias240 < -15:
            add_l("年線(240日)位階", f"乖離 {bias240:+.1f}%", -5, "跌深遠離年線，適合慢慢左側分批觀察")
        else:
            add_l("年線(240日)位階", f"乖離 {bias240:+.1f}%", 4, "維持長線多頭軌
