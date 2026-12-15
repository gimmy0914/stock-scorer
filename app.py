import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="台股多因子分析評分系統",
    page_icon="📈",
    layout="wide",
)


def _clean_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    cols = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    df = df[cols].dropna(subset=["Close"]).copy()
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df


@st.cache_data(ttl=60, show_spinner=False)
def fetch_stock_data(raw_code: str):
    code = raw_code.strip().upper()
    if not code:
        return None

    if code.endswith(".TW") or code.endswith(".TWO") or code.isalpha():
        candidates = [code]
    else:
        candidates = [f"{code}.TW", f"{code}.TWO"]

    for symbol in candidates:
        try:
            ticker = yf.Ticker(symbol)
            df = _clean_ohlcv(ticker.history(period="1y", auto_adjust=False))
            if len(df) >= 20:
                try:
                    info = ticker.info or {}
                except Exception:
                    info = {}

                # 計算近一年現金殖利率（避免資料源百分比倍率不一致）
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

                return {
                    "symbol": symbol,
                    "name": info.get("shortName") or info.get("longName") or symbol,
                    "df": add_indicators(df),
                    "info": info,
                    "div_yield": div_yield,
                }
        except Exception:
            continue
    return None


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["MA5"] = df["Close"].rolling(5).mean()
    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA60"] = df["Close"].rolling(60).mean()
    df["VolMA5"] = df["Volume"].rolling(5).mean()

    # RSI(14)
    delta = df["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI14"] = (100 - (100 / (1 + rs))).fillna(50)

    # KD(9, 3, 3)
    low_9 = df["Low"].rolling(9, min_periods=1).min()
    high_9 = df["High"].rolling(9, min_periods=1).max()
    rsv = ((df["Close"] - low_9) / (high_9 - low_9).replace(0, np.nan) * 100).fillna(50)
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
    ema12 = df["Close"].ewm(span=12, adjust=False).mean()
    ema26 = df["Close"].ewm(span=26, adjust=False).mean()
    df["DIF"] = ema12 - ema26
    df["DEA"] = df["DIF"].ewm(span=9, adjust=False).mean()
    df["MACD_HIST"] = df["DIF"] - df["DEA"]

    # 乖離率
    df["Bias20"] = (df["Close"] - df["MA20"]) / df["MA20"] * 100
    df["Bias60"] = (df["Close"] - df["MA60"]) / df["MA60"] * 100
    return df


def score_stock(data: dict, mode: str):
    df = data["df"]
    info = data["info"]
    div_yield = data["div_yield"]

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    close = float(latest["Close"])
    prev_close = float(prev["Close"])
    chg_pct = ((close - prev_close) / prev_close * 100) if prev_close > 0 else 0.0

    pe = info.get("trailingPE")
    roe = info.get("returnOnEquity")
    roe_pct = (roe * 100) if roe is not None else None

    score = 50
    details = []

    def add_rule(item: str, value: str, pts: int, note: str):
        nonlocal score
        score += pts
        sign = f"+{pts}" if pts > 0 else str(pts)
        details.append({"評估項目": item, "目前數值": value, "加減分": sign, "判讀說明": note})

    if mode == "波段動能模式":
        # 1. 均線結構
        ma5, ma20, ma60 = latest["MA5"], latest["MA20"], latest["MA60"]
        if pd.notna(ma5) and pd.notna(ma20) and pd.notna(ma60):
            if close > ma5 > ma20 > ma60:
                add_rule("均線排列", f"站上三均線", 15, "標準多頭排列，短中長趨勢一致向上")
            elif close > ma20 and ma20 > ma60:
                add_rule("均線排列", "站上月線與季線", 8, "中期架構偏多")
            elif close < ma5 < ma20 < ma60:
                add_rule("均線排列", "跌破三均線", -15, "空頭排列，上方層層反壓")
            elif close < ma20:
                add_rule("均線排列", "位於月線之下", -10, "短線轉弱，宜先觀察止跌")
            else:
                add_rule("均線排列", "均線糾結", 0, "方向尚未明朗")

        # 2. MACD 動能
        hist, prev_hist = latest["MACD_HIST"], prev["MACD_HIST"]
        if pd.notna(hist) and pd.notna(prev_hist):
            if hist > 0 and hist > prev_hist:
                add_rule("MACD 動能", f"柱狀體 {hist:.2f}", 10, "多頭紅柱擴大，上攻動能增強")
            elif hist > 0:
                add_rule("MACD 動能", f"柱狀體 {hist:.2f}", 5, "維持多方區間，但動能略收斂")
            elif hist < 0 and hist < prev_hist:
                add_rule("MACD 動能", f"柱狀體 {hist:.2f}", -8, "空頭綠柱擴大，賣壓偏重")
            else:
                add_rule("MACD 動能", f"柱狀體 {hist:.2f}", -2, "空方收斂，留意轉折")

        # 3. KD 指標
        k, d = latest["K"], latest["D"]
        prev_k, prev_d = prev["K"], prev["D"]
        if k > d and prev_k <= prev_d and k < 60:
            add_rule("KD(9,3,3)", f"K:{k:.1f} / D:{d:.1f}", 10, "中低檔黃金交叉，短線轉強訊號")
        elif k > d and k < 80:
            add_rule("KD(9,3,3)", f"K:{k:.1f} / D:{d:.1f}", 5, "KD 維持多方開口")
        elif k < d and k > 75:
            add_rule("KD(9,3,3)", f"K:{k:.1f} / D:{d:.1f}", -8, "高檔死亡交叉，短線留意回檔")
        elif k < d:
            add_rule("KD(9,3,3)", f"K:{k:.1f} / D:{d:.1f}", -4, "KD 偏弱整理")
        else:
            add_rule("KD(9,3,3)", f"K:{k:.1f} / D:{d:.1f}", 0, "高檔鈍化觀察中")

        # 4. RSI 強弱
        rsi = latest["RSI14"]
        if 55 <= rsi <= 75:
            add_rule("RSI(14)", f"{rsi:.1f}", 6, "強勢健康區間，未過度超買")
        elif rsi > 80:
            add_rule("RSI(14)", f"{rsi:.1f}", -8, "短線過熱，追高風險大")
        elif rsi < 35:
            add_rule("RSI(14)", f"{rsi:.1f}", -5, "弱勢超賣，等待築底訊號")
        else:
            add_rule("RSI(14)", f"{rsi:.1f}", 2, "中性整理區間")

        # 5. 量價配合
        vol_ratio = (latest["Volume"] / latest["VolMA5"]) if pd.notna(latest["VolMA5"]) and latest["VolMA5"] > 0 else 1.0
        if chg_pct > 0.5 and vol_ratio >= 1.3:
            add_rule("量價關係", f"量比 {vol_ratio:.2f}x", 8, "價漲量增，買盤進場表態")
        elif chg_pct < -1.5 and vol_ratio >= 1.3:
            add_rule("量價關係", f"量比 {vol_ratio:.2f}x", -6, "價跌量增，籌碼鬆動警訊")
        else:
            add_rule("量價關係", f"量比 {vol_ratio:.2f}x", 0, "量能溫和，未見異常爆量")

        # 6. 月線乖離風控
        bias20 = latest["Bias20"]
        if pd.notna(bias20):
            if bias20 > 12:
                add_rule("月線乖離風控", f"{bias20:+.1f}%", -10, "短線乖離過大，不建議追高")
            elif 0 <= bias20 <= 6:
                add_rule("月線乖離風控", f"{bias20:+.1f}%", 4, "剛站穩月線附近，風險報酬比佳")
            else:
                add_rule("月線乖離風控", f"{bias20:+.1f}%", 0, "乖離率在正常波動範圍")

        # 7. 基本面輔助
        if roe_pct is not None and roe_pct >= 15:
            add_rule("基本面加分(ROE)", f"{roe_pct:.1f}%", 5, "獲利能力優異，具備基本面支撐")

    else:
        # 長線存股模式
        # 1. 現金殖利率
        if div_yield is not None:
            if div_yield >= 6.0:
                add_rule("近一年殖利率", f"{div_yield:.2f}%", 20, "高息水準，具現金流吸引力")
            elif div_yield >= 4.5:
                add_rule("近一年殖利率", f"{div_yield:.2f}%", 14, "殖利率表現穩健")
            elif div_yield >= 3.0:
                add_rule("近一年殖利率", f"{div_yield:.2f}%", 7, "具備基本配息保護")
            else:
                add_rule("近一年殖利率", f"{div_yield:.2f}%", -6, "殖利率偏低，偏向成長型標的")
        else:
            add_rule("近一年殖利率", "無資料", 0, "近一年無配息紀錄或資料源未提供")

        # 2. 本益比 (PE)
        if pe is not None and pe > 0:
            if pe <= 15:
                add_rule("本益比 (PE)", f"{pe:.1f} 倍", 10, "估值合理偏低，安全邊際高")
            elif pe <= 22:
                add_rule("本益比 (PE)", f"{pe:.1f} 倍", 5, "估值處於合理區間")
            elif pe > 35:
                add_rule("本益比 (PE)", f"{pe:.1f} 倍", -8, "估值偏高，留意回調風險")
            else:
                add_rule("本益比 (PE)", f"{pe:.1f} 倍", 0, "估值略高於均值")
        else:
            add_rule("本益比 (PE)", "ETF／無資料", 0, "ETF 或虧損股不採計本益比")

        # 3. ROE 獲利體質
        if roe_pct is not None:
            if roe_pct >= 15:
                add_rule("股東權益報酬率", f"{roe_pct:.1f}%", 10, "公司賺錢效率極佳")
            elif roe_pct >= 10:
                add_rule("股東權益報酬率", f"{roe_pct:.1f}%", 5, "獲利體質穩健")
            else:
                add_rule("股東權益報酬率", f"{roe_pct:.1f}%", -6, "獲利能力偏弱")
        else:
            add_rule("股東權益報酬率", "ETF／無資料", 0, "ETF 不採計單一公司 ROE")

        # 4. 季線位階評估
        bias60 = latest["Bias60"]
        if pd.notna(bias60):
            if -10 <= bias60 <= 0:
                add_rule("季線位階", f"乖離 {bias60:+.1f}%", 8, "回測季線下方，適合分批逢低布局")
            elif 0 < bias60 <= 8:
                add_rule("季線位階", f"乖離 {bias60:+.1f}%", 4, "站穩季線且未過熱")
            elif bias60 > 18:
                add_rule("季線位階", f"乖離 {bias60:+.1f}%", -8, "遠高於季線成本，建議等回檔")
            else:
                add_rule("季線位階", f"乖離 {bias60:+.1f}%", -4, "跌幅較深，需確認基本面是否轉壞")

        # 5. RSI 長線買點
        rsi = latest["RSI14"]
        if rsi <= 40:
            add_rule("RSI(14) 買點", f"{rsi:.1f}", 8, "進入超賣低接區，分批買進勝率較高")
        elif rsi <= 60:
            add_rule("RSI(14) 買點", f"{rsi:.1f}", 4, "情緒平穩，適合定期定額")
        elif rsi >= 75:
            add_rule("RSI(14) 買點", f"{rsi:.1f}", -8, "短線過熱，暫緩單筆加碼")
        else:
            add_rule("RSI(14) 買點", f"{rsi:.1f}", 0, "中性偏強")

        # 6. 波動穩健度
        ann_vol = float(df["Close"].pct_change().tail(20).std() * np.sqrt(252) * 100)
        if pd.notna(ann_vol):
            if ann_vol <= 20:
                add_rule("波動穩健度", f"年化 {ann_vol:.1f}%", 6, "走勢平穩，適合長抱")
            elif ann_vol >= 45:
                add_rule("波動穩健度", f"年化 {ann_vol:.1f}%", -6, "波動劇烈，存股需注意心態與倉位")
            else:
                add_rule("波動穩健度", f"年化 {ann_vol:.1f}%", 0, "波動度屬正常水準")

    final_score = int(max(0, min(100, round(score))))
    if final_score >= 80:
        grade = "🟢 強勢高分（優先關注）"
    elif final_score >= 65:
        grade = "🟡 偏多留意（結構不錯）"
    elif final_score >= 50:
        grade = "⚪ 中性觀望（等待訊號）"
    else:
        grade = "🔴 偏弱警示（注意風險）"

    return final_score, grade, chg_pct, details


def plot_kline(df: pd.DataFrame, title: str):
    df_plot = df.tail(80).copy()
    dates = df_plot.index.strftime("%m/%d")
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
            name="K線",
            increasing_line_color="#ef5350",
            decreasing_line_color="#26a69a",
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

    fig.add_trace(
        go.Bar(x=dates, y=df_plot["Volume"], name="成交量", marker_color=vol_colors, showlegend=False),
        row=2,
        col=1,
    )

    fig.update_layout(
        title=title,
        height=440,
        margin=dict(l=10, r=10, t=40, b=10),
        xaxis_rangeslider_visible=False,
        hovermode="x unified",
        dragmode=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    )
    fig.update_xaxes(type="category", nticks=6)
    return fig


# ================= 介面主體 =================
st.title("📈 台股多因子分析評分系統")

top_c1, top_c2 = st.columns([3, 1])
with top_c1:
    mode = st.radio(
        "選擇評分策略模式",
        ["波段動能模式", "長線存股模式"],
        horizontal=True,
    )
with top_c2:
    if st.button("🔄 更新最新報價", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

tab1, tab2 = st.tabs(["🔍 個股深度評分", "🏆 自選股排行榜"])

with tab1:
    code_input = st.text_input(
        "輸入股票或 ETF 代號（例：2330、0050、00878、8069、NVDA）",
        value="2330",
    )
    if code_input:
        with st.spinner("正在抓取最新行情與計算評分..."):
            data = fetch_stock_data(code_input)

        if not data:
            st.error(f"找不到代號「{code_input}」，請確認代號是否正確。")
        else:
            score, grade, chg_pct, details = score_stock(data, mode)
            latest = data["df"].iloc[-1]
            last_date = data["df"].index[-1].strftime("%Y-%m-%d")

            st.subheader(f"{data['name']}（{data['symbol']}）")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("綜合評分（滿分 100）", f"{score} 分")
            m2.metric("最新收盤／成交價", f"{latest['Close']:.2f}", f"{chg_pct:+.2f}%")
            m3.metric("RSI(14)", f"{latest['RSI14']:.1f}")
            dy_text = f"{data['div_yield']:.2f}%" if data["div_yield"] is not None else "無資料"
            m4.metric("近一年殖利率", dy_text)

            st.info(f"**綜合評級：{grade}** ｜ 資料日期：{last_date} ｜ 策略：{mode}")

            fig = plot_kline(data["df"], f"{data['symbol']} 近 80 交易日走勢")
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            st.markdown("### 📋 加減分明細（基礎分 50 分）")
            st.dataframe(pd.DataFrame(details), use_container_width=True, hide_index=True)

with tab2:
    watchlist_raw = st.text_area(
        "輸入自選股清單（用逗號或換行分隔）",
        value="2330, 2317, 2454, 0050, 00878, 0056",
        height=80,
    )
    if st.button("🚀 開始批次掃描與評分", type="primary"):
        codes = [
            c.strip()
            for c in watchlist_raw.replace("\n", ",").replace("，", ",").split(",")
            if c.strip()
        ]
        results = []
        progress = st.progress(0)
        for i, c in enumerate(codes):
            d = fetch_stock_data(c)
            if d:
                s, g, chg, _ = score_stock(d, mode)
                results.append(
                    {
                        "代號": d["symbol"],
                        "名稱": d["name"],
                        "總分": s,
                        "評級": g,
                        "最新價": round(float(d["df"]["Close"].iloc[-1]), 2),
                        "漲跌幅(%)": round(chg, 2),
                        "殖利率(%)": round(d["div_yield"], 2) if d["div_yield"] is not None else None,
                    }
                )
            progress.progress((i + 1) / max(len(codes), 1))

        if results:
            rank_df = pd.DataFrame(results).sort_values("總分", ascending=False)
            st.dataframe(rank_df, use_container_width=True, hide_index=True)
        else:
            st.warning("沒有成功抓到任何標的，請檢查輸入代號。")

st.caption("資料來源：Yahoo Finance。本系統僅供量化學習與個人整理參考，不構成任何投資建議。")
