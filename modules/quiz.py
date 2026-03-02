import random
import pandas as pd


# ─── クイズ状態管理 ───────────────────────────────────────────────

def setup_quiz_state(df: pd.DataFrame, hide_ratio: float = 0.3) -> dict:
    """
    クイズの初期状態を生成する。
    df のスライスは保持せず、インデックス位置とメタデータのみ格納する。
    """
    n = len(df)
    hide_n = max(5, int(n * hide_ratio))
    hide_start = n - hide_n

    return {
        "hide_start_idx": hide_start,
        "question_date": df.index[hide_start],
        "visible_last_price": float(df["Close"].iloc[hide_start - 1]),
        "answered": False,
        "result": None,
    }


def evaluate_prediction(prediction: str, actual_price: float, visible_last_price: float) -> dict:
    """
    ユーザーの予測（up/down/flat）を正誤判定する。
    """
    change_pct = (actual_price - visible_last_price) / visible_last_price * 100

    if abs(change_pct) < 2.0:
        actual_direction = "flat"
    elif change_pct > 0:
        actual_direction = "up"
    else:
        actual_direction = "down"

    is_correct = prediction == actual_direction
    direction_label = {"up": "上昇", "down": "下落", "flat": "横ばい"}

    if is_correct:
        message = f"正解！ 実際は {direction_label[actual_direction]}（{change_pct:+.1f}%）でした。"
    else:
        message = (
            f"不正解... 実際は {direction_label[actual_direction]}（{change_pct:+.1f}%）でした。"
            f"（あなたの予測: {direction_label[prediction]}）"
        )

    return {
        "is_correct": is_correct,
        "actual_move": change_pct,
        "actual_direction": actual_direction,
        "message": message,
    }


def generate_quiz_hint(df: pd.DataFrame) -> str:
    """直近の指標状態からヒント文を生成する。"""
    hints = []
    cols = df.columns.tolist()

    sma_cols = sorted(
        [c for c in cols if c.startswith("SMA_")],
        key=lambda x: int(x.split("_")[1]),
    )
    if len(sma_cols) >= 2:
        short_col, long_col = sma_cols[0], sma_cols[-1]
        if len(df) >= 2:
            prev_diff = df[short_col].iloc[-2] - df[long_col].iloc[-2]
            curr_diff = df[short_col].iloc[-1] - df[long_col].iloc[-1]
            short_p, long_p = short_col.split("_")[1], long_col.split("_")[1]
            if prev_diff < 0 and curr_diff >= 0:
                hints.append(f"SMA{short_p} が SMA{long_p} をゴールデンクロス（強気シグナル）")
            elif prev_diff > 0 and curr_diff <= 0:
                hints.append(f"SMA{short_p} が SMA{long_p} をデッドクロス（弱気シグナル）")

    if "BB_upper" in cols and "BB_lower" in cols:
        last = df.iloc[-1]
        if last["Close"] > last["BB_upper"]:
            hints.append("終値がボリンジャーバンド上限を超えている（買われすぎの可能性）")
        elif last["Close"] < last["BB_lower"]:
            hints.append("終値がボリンジャーバンド下限を下回っている（売られすぎの可能性）")

    if "pattern_name" in cols:
        found = df.tail(5)[df.tail(5)["pattern_name"].notna()]
        for date, row in found.iterrows():
            hints.append(f"{date.strftime('%m/%d')}: {row['pattern_name']} を検出")

    return "\n".join(hints) if hints else "特筆すべきシグナルはありません。"


# ─── 銘柄自動選択 ─────────────────────────────────────────────────

def _score_stock_for_quiz(df: pd.DataFrame, hide_ratio: float = 0.3) -> float:
    """
    テクニカル分析練習として適切かスコアリングする（高いほど良い）。
    固定指標（SMA5/25/75 + BB + パターン）で評価する。
    """
    from modules.indicators import calc_sma, calc_bollinger_bands
    from modules.patterns import detect_all_patterns

    if len(df) < 40:
        return -999.0

    df = calc_sma(df.copy(), [5, 25, 75])
    df = calc_bollinger_bands(df)
    df = detect_all_patterns(df)

    n = len(df)
    hide_n = max(5, int(n * hide_ratio))
    hide_start = n - hide_n
    visible = df.iloc[:hide_start]
    hidden = df.iloc[hide_start:]

    if len(visible) < 25 or len(hidden) < 3:
        return -999.0

    score = 0.0
    recent = visible.tail(20)

    # 直近パターン（重み大）
    if "pattern_name" in visible.columns:
        score += recent["pattern_name"].notna().sum() * 3

    # SMA クロスオーバー（直近 15 本以内）
    for short_col, long_col in [("SMA_5", "SMA_25"), ("SMA_25", "SMA_75")]:
        if short_col in visible.columns and long_col in visible.columns:
            s = visible[short_col].tail(15)
            l = visible[long_col].tail(15)
            crosses = (
                ((s.shift(1) < l.shift(1)) & (s >= l)) |
                ((s.shift(1) > l.shift(1)) & (s <= l))
            )
            score += crosses.sum() * 4

    # BB タッチ（直近 10 本以内）
    if "BB_upper" in recent.columns:
        bb_touch = (
            (recent["Close"] >= recent["BB_upper"] * 0.99) |
            (recent["Close"] <= recent["BB_lower"] * 1.01)
        ).sum()
        score += bb_touch * 2

    # 隠し部分の値動き（クイズとして明確かどうか）
    actual_move = abs(
        (hidden["Close"].iloc[-1] - visible["Close"].iloc[-1]) /
        visible["Close"].iloc[-1] * 100
    )
    if actual_move >= 8:
        score += 6
    elif actual_move >= 5:
        score += 4
    elif actual_move >= 3:
        score += 2
    elif actual_move < 1.5:
        score -= 3  # 横ばいすぎは減点

    return score


def find_interesting_stock(
    tickers: list[dict],
    n_sample: int = 8,
    period: str = "6mo",
    interval: str = "1d",
    hide_ratio: float = 0.3,
) -> tuple[str, str, pd.DataFrame] | None:
    """
    ランダムに n_sample 銘柄をサンプリングし、
    テクニカル分析練習として最適な銘柄を返す。

    Returns:
        (ticker_code, ticker_name, raw_df) または None（全て失敗時）
    """
    import time
    from modules.data_loader import fetch_stock_data

    sample = random.sample(tickers, min(n_sample, len(tickers)))
    best: tuple | None = None
    best_score = -999.0

    for i, t in enumerate(sample):
        if i > 0:
            time.sleep(0.4)  # レート制限対策
        df = fetch_stock_data(t["code"], period, interval)
        if df is None or len(df) < 40:
            continue
        s = _score_stock_for_quiz(df, hide_ratio)
        if s > best_score:
            best_score = s
            best = (t["code"], t["name"], df)

    return best
