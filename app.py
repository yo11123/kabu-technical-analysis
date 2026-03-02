import os
import streamlit as st

from modules.data_loader import fetch_stock_data, load_tickers
from modules.indicators import calc_sma, calc_ema, calc_bollinger_bands, calc_volume_ma
from modules.patterns import detect_all_patterns, get_pattern_description
from modules.chart import create_candlestick_chart
from modules.quiz import (
    setup_quiz_state, evaluate_prediction, generate_quiz_hint,
    find_interesting_stock,
)

st.set_page_config(
    page_title="日本株テクニカル分析練習",
    page_icon="📈",
    layout="wide",
)

TICKERS_PATH = os.path.join(os.path.dirname(__file__), "data", "nikkei225_tickers.txt")

PERIOD_LABELS = {
    "1mo": "1ヶ月",
    "3mo": "3ヶ月",
    "6mo": "6ヶ月",
    "1y": "1年",
    "2y": "2年",
}


def _apply_indicators(df, show_sma, sma_periods, show_ema, ema_periods,
                      show_bb, show_vol_ma, pattern_flags):
    if show_sma and sma_periods:
        df = calc_sma(df, sma_periods)
    if show_ema and ema_periods:
        df = calc_ema(df, ema_periods)
    if show_bb:
        df = calc_bollinger_bands(df)
    if show_vol_ma:
        df = calc_volume_ma(df)
    df = detect_all_patterns(df, pattern_flags)
    return df


def main():
    st.title("📈 日本株テクニカル分析練習アプリ")

    tickers = load_tickers(TICKERS_PATH)

    # ─── サイドバー ───────────────────────────────────────────────
    with st.sidebar:
        st.header("設定")

        mode = st.radio("モード選択", ["分析モード", "クイズモード"], horizontal=True)

        st.divider()

        # 銘柄選択（分析モードのみ）
        if mode == "分析モード":
            ticker_labels = [f"{t['code']}  {t['name']}" for t in tickers]
            default_idx = next(
                (i for i, t in enumerate(tickers) if t["code"] == "7203.T"), 0
            )
            selected_label = st.selectbox("銘柄を選択", ticker_labels, index=default_idx)
            selected_ticker = selected_label.split()[0]
            manual = st.text_input("または直接入力（例: 6758.T）", value="")
            ticker = manual.strip() if manual.strip() else selected_ticker
            fetch_btn = st.button("チャートを表示", type="primary", use_container_width=True)
        else:
            st.info("クイズモードでは銘柄は自動選択されます")
            ticker = ""
            fetch_btn = False

        st.divider()

        # 期間・間隔（両モード共通）
        period = st.select_slider(
            "表示期間",
            options=list(PERIOD_LABELS.keys()),
            value="6mo",
            format_func=lambda x: PERIOD_LABELS[x],
        )
        interval = st.radio(
            "表示間隔",
            ["1d", "1wk"],
            format_func=lambda x: "日足" if x == "1d" else "週足",
            horizontal=True,
        )

        st.divider()

        # テクニカル指標（両モード共通）
        st.subheader("テクニカル指標")
        show_sma = st.checkbox("SMA（単純移動平均）", value=True)
        sma_periods = []
        if show_sma:
            sma_periods = st.multiselect(
                "SMA 期間（日）", [5, 10, 25, 50, 75, 100, 200], default=[5, 25, 75]
            )

        show_ema = st.checkbox("EMA（指数移動平均）", value=False)
        ema_periods = []
        if show_ema:
            ema_periods = st.multiselect(
                "EMA 期間（日）", [9, 12, 21, 26, 50], default=[12, 26]
            )

        show_bb = st.checkbox("ボリンジャーバンド（20日, 2σ）", value=True)
        show_vol_ma = st.checkbox("出来高移動平均（25日）", value=True)

        st.subheader("ローソク足パターン検出")
        pattern_flags = {
            "doji": st.checkbox("十字線 (Doji)", value=True),
            "hammer": st.checkbox("ハンマー足 / 流れ星", value=True),
            "engulfing": st.checkbox("包み足", value=True),
            "morning_star": st.checkbox("明けの明星", value=False),
            "evening_star": st.checkbox("宵の明星", value=False),
        }

        if mode == "クイズモード":
            st.divider()
            st.subheader("クイズ設定")
            hide_ratio = st.slider(
                "隠す割合（後半 N%）",
                min_value=10, max_value=50, value=30, step=5, format="%d%%",
            ) / 100.0
        else:
            hide_ratio = 0.3

    indicator_settings = (show_sma, sma_periods, show_ema, ema_periods,
                          show_bb, show_vol_ma, pattern_flags)

    # ─── モード別処理 ─────────────────────────────────────────────
    if mode == "分析モード":
        if fetch_btn:
            with st.spinner(f"{ticker} のデータを取得中..."):
                df_raw = fetch_stock_data(ticker, period, interval)
            if df_raw is None or df_raw.empty:
                st.error(f"'{ticker}' のデータを取得できませんでした。銘柄コードと期間を確認してください。")
                return
            st.session_state["df_raw"] = df_raw
            st.session_state["ticker"] = ticker

        if "df_raw" not in st.session_state:
            st.info("左サイドバーで銘柄と期間を選択して「チャートを表示」を押してください。")
            return

        df = _apply_indicators(st.session_state["df_raw"].copy(), *indicator_settings)
        _render_analysis_mode(df, st.session_state.get("ticker", ticker))

    else:
        _render_quiz_mode(
            tickers, period, interval, hide_ratio, *indicator_settings
        )


# ─── 分析モード ───────────────────────────────────────────────────

def _render_analysis_mode(df, ticker: str):
    last_close = df["Close"].iloc[-1]
    prev_close = df["Close"].iloc[-2] if len(df) >= 2 else last_close
    change_pct = (last_close - prev_close) / prev_close * 100

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("現在値", f"¥{last_close:,.0f}", f"{change_pct:+.2f}%",
                delta_color="normal" if change_pct >= 0 else "inverse")
    col2.metric("期間高値", f"¥{df['High'].max():,.0f}")
    col3.metric("期間安値", f"¥{df['Low'].min():,.0f}")
    if "Volume" in df.columns:
        col4.metric("平均出来高", f"{df['Volume'].mean():,.0f}")

    st.plotly_chart(create_candlestick_chart(df, title=ticker), use_container_width=True)

    if "pattern_name" in df.columns:
        detected = df[df["pattern_name"].notna()][["pattern_name"]]
        if not detected.empty:
            st.subheader("検出されたパターン")
            for date, row in detected.iterrows():
                st.info(f"**{date.strftime('%Y-%m-%d')}** — {get_pattern_description(row['pattern_name'])}")
        else:
            st.caption("選択期間内にパターンは検出されませんでした。")


# ─── クイズモード ─────────────────────────────────────────────────

def _render_quiz_mode(tickers, period, interval, hide_ratio,
                      show_sma, sma_periods, show_ema, ema_periods,
                      show_bb, show_vol_ma, pattern_flags):
    # スコア初期化
    if "quiz_score" not in st.session_state:
        st.session_state["quiz_score"] = {"correct": 0, "total": 0}
    score = st.session_state["quiz_score"]
    acc = score["correct"] / score["total"] * 100 if score["total"] > 0 else 0

    col_s1, col_s2, _ = st.columns([1, 1, 4])
    col_s1.metric("スコア", f"{score['correct']}/{score['total']}")
    col_s2.metric("正答率", f"{acc:.0f}%")

    # ─── 銘柄の自動選択 ──────────────────────────────────────────
    if "quiz_auto_raw" not in st.session_state:
        with st.spinner("テクニカル分析に適した銘柄を探しています...（初回は少し時間がかかります）"):
            result = find_interesting_stock(
                tickers, period=period, interval=interval, hide_ratio=hide_ratio
            )
        if result is None:
            st.error("銘柄データの取得に失敗しました。時間をおいて再試行してください。")
            return
        code, name, raw_df = result
        st.session_state["quiz_auto_raw"] = raw_df
        st.session_state["quiz_auto_ticker"] = code
        st.session_state["quiz_auto_name"] = name
        st.session_state["quiz_state"] = None

    raw_df = st.session_state["quiz_auto_raw"]
    quiz_ticker = st.session_state["quiz_auto_ticker"]
    quiz_name = st.session_state["quiz_auto_name"]

    # 指標計算（サイドバー設定を毎回適用）
    df = _apply_indicators(
        raw_df.copy(), show_sma, sma_periods, show_ema, ema_periods,
        show_bb, show_vol_ma, pattern_flags
    )

    # クイズ状態の初期化
    if st.session_state.get("quiz_state") is None:
        st.session_state["quiz_state"] = setup_quiz_state(df, hide_ratio)

    quiz = st.session_state["quiz_state"]
    hide_idx = quiz["hide_start_idx"]
    visible_df = df.iloc[:hide_idx]
    hidden_df = df.iloc[hide_idx:]

    if not quiz["answered"]:
        # ─── 問題表示（後半隠し）
        col_title, col_change = st.columns([4, 1])
        col_title.subheader(f"銘柄: {quiz_ticker}（{quiz_name}）")
        if col_change.button("🔄 別の銘柄を探す", use_container_width=True):
            del st.session_state["quiz_auto_raw"]
            st.session_state["quiz_state"] = None
            st.rerun()

        fig = create_candlestick_chart(
            visible_df,
            title=f"{quiz_ticker} — この先を予測してください",
            quiz_mode=True,
            quiz_end_date=visible_df.index[-1],
        )
        st.plotly_chart(fig, use_container_width=True)

        hint_text = generate_quiz_hint(visible_df)
        with st.expander("ヒントを見る"):
            for line in hint_text.split("\n"):
                st.write(f"- {line}")

        hidden_days = len(hidden_df)
        st.subheader(f"この先 {hidden_days} 日間の動きを予測してください")
        st.caption(
            f"基準日: {quiz['question_date'].strftime('%Y-%m-%d')}  |  "
            f"基準価格: ¥{quiz['visible_last_price']:,.0f}"
        )

        col_up, col_down, col_flat = st.columns(3)
        if col_up.button("📈 上昇", use_container_width=True):
            _process_answer(hidden_df, quiz, "up")
        if col_down.button("📉 下落", use_container_width=True):
            _process_answer(hidden_df, quiz, "down")
        if col_flat.button("➡️ 横ばい", use_container_width=True):
            _process_answer(hidden_df, quiz, "flat")

    else:
        # ─── 回答後の結果表示
        result = quiz["result"]
        if result["is_correct"]:
            st.success(f"✅ {result['message']}")
        else:
            st.error(f"❌ {result['message']}")

        fig_full = create_candlestick_chart(
            df,
            title=f"{quiz_ticker}（{quiz_name}）— 正解ゾーンを青/橙で表示",
            reveal_from=hide_idx,
        )
        st.plotly_chart(fig_full, use_container_width=True)

        if st.button("次の問題へ →", type="primary"):
            del st.session_state["quiz_auto_raw"]
            st.session_state["quiz_state"] = None
            st.rerun()


def _process_answer(hidden_df, quiz: dict, prediction: str):
    result = evaluate_prediction(
        prediction,
        actual_price=float(hidden_df["Close"].iloc[-1]),
        visible_last_price=quiz["visible_last_price"],
    )
    quiz["result"] = result
    quiz["answered"] = True
    if result["is_correct"]:
        st.session_state["quiz_score"]["correct"] += 1
    st.session_state["quiz_score"]["total"] += 1
    st.rerun()


if __name__ == "__main__":
    main()
