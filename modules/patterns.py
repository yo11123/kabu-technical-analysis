import pandas as pd

PATTERN_DESCRIPTIONS = {
    "十字線": "十字線（Doji）: 始値と終値がほぼ同じ。相場の迷いを示す転換シグナル。",
    "ハンマー足": "ハンマー足（Hammer）: 長い下ヒゲを持つ。下落トレンド後の強気転換シグナル。",
    "流れ星": "流れ星（Shooting Star）: 長い上ヒゲを持つ。上昇トレンド後の弱気転換シグナル。",
    "陽線包み足": "陽線包み足（Bullish Engulfing）: 前日の陰線を今日の陽線が包む。強気転換シグナル。",
    "陰線包み足": "陰線包み足（Bearish Engulfing）: 前日の陽線を今日の陰線が包む。弱気転換シグナル。",
    "明けの明星": "明けの明星（Morning Star）: 3本パターン。下落後の強気転換シグナル。",
    "宵の明星": "宵の明星（Evening Star）: 3本パターン。上昇後の弱気転換シグナル。",
}


def detect_all_patterns(df: pd.DataFrame, flags: dict | None = None) -> pd.DataFrame:
    """
    全パターンを検出し、pattern_name 列を追加する。

    Args:
        df: OHLCV DataFrame
        flags: {"doji": True, "hammer": True, ...} で有効/無効を制御
    """
    df = df.copy()
    if flags is None:
        flags = {k: True for k in ["doji", "hammer", "shooting_star", "engulfing", "morning_star", "evening_star"]}

    patterns: list[pd.Series] = []

    if flags.get("doji", True):
        patterns.append(_detect_doji(df).map(lambda x: "十字線" if x else None))
    if flags.get("hammer", True):
        patterns.append(_detect_hammer(df).map(lambda x: "ハンマー足" if x else None))
    if flags.get("hammer", True):
        patterns.append(_detect_shooting_star(df).map(lambda x: "流れ星" if x else None))
    if flags.get("engulfing", True):
        patterns.append(_detect_bullish_engulfing(df).map(lambda x: "陽線包み足" if x else None))
        patterns.append(_detect_bearish_engulfing(df).map(lambda x: "陰線包み足" if x else None))
    if flags.get("morning_star", True):
        patterns.append(_detect_morning_star(df).map(lambda x: "明けの明星" if x else None))
    if flags.get("evening_star", True):
        patterns.append(_detect_evening_star(df).map(lambda x: "宵の明星" if x else None))

    if patterns:
        # 複数パターンが同日に検出された場合はカンマ結合
        combined = patterns[0]
        for p in patterns[1:]:
            combined = combined.combine(p, lambda a, b: ", ".join(filter(None, [a, b])) or None)
        df["pattern_name"] = combined
    else:
        df["pattern_name"] = None

    return df


def get_pattern_description(pattern_name: str) -> str:
    """パターン名から日本語説明文を返す。"""
    parts = pattern_name.split(", ")
    return " / ".join(PATTERN_DESCRIPTIONS.get(p, p) for p in parts)


# ─── 個別パターン検出関数 ─────────────────────────────────────

def _detect_doji(df: pd.DataFrame) -> pd.Series:
    body = (df["Close"] - df["Open"]).abs()
    candle_range = df["High"] - df["Low"]
    ratio = body / candle_range.replace(0, float("nan"))
    return (ratio < 0.1) & (candle_range > 0)


def _detect_hammer(df: pd.DataFrame) -> pd.Series:
    body = (df["Close"] - df["Open"]).abs()
    lower_shadow = df[["Open", "Close"]].min(axis=1) - df["Low"]
    upper_shadow = df["High"] - df[["Open", "Close"]].max(axis=1)
    return (
        (lower_shadow >= body * 2)
        & (upper_shadow <= body * 0.5)
        & (body > 0)
    )


def _detect_shooting_star(df: pd.DataFrame) -> pd.Series:
    body = (df["Close"] - df["Open"]).abs()
    lower_shadow = df[["Open", "Close"]].min(axis=1) - df["Low"]
    upper_shadow = df["High"] - df[["Open", "Close"]].max(axis=1)
    return (
        (upper_shadow >= body * 2)
        & (lower_shadow <= body * 0.5)
        & (body > 0)
    )


def _detect_bullish_engulfing(df: pd.DataFrame) -> pd.Series:
    prev_bearish = df["Close"].shift(1) < df["Open"].shift(1)
    curr_bullish = df["Close"] > df["Open"]
    engulf = (
        (df["Open"] <= df["Close"].shift(1))
        & (df["Close"] >= df["Open"].shift(1))
    )
    return prev_bearish & curr_bullish & engulf


def _detect_bearish_engulfing(df: pd.DataFrame) -> pd.Series:
    prev_bullish = df["Close"].shift(1) > df["Open"].shift(1)
    curr_bearish = df["Close"] < df["Open"]
    engulf = (
        (df["Open"] >= df["Close"].shift(1))
        & (df["Close"] <= df["Open"].shift(1))
    )
    return prev_bullish & curr_bearish & engulf


def _detect_morning_star(df: pd.DataFrame) -> pd.Series:
    day1_body = (df["Close"].shift(2) - df["Open"].shift(2)).abs()
    day2_body = (df["Close"].shift(1) - df["Open"].shift(1)).abs()
    day1_bearish = df["Close"].shift(2) < df["Open"].shift(2)
    day2_small = day2_body < day1_body * 0.3
    day3_bullish = df["Close"] > df["Open"]
    midpoint = (df["Open"].shift(2) + df["Close"].shift(2)) / 2
    day3_recover = df["Close"] > midpoint
    return day1_bearish & day2_small & day3_bullish & day3_recover


def _detect_evening_star(df: pd.DataFrame) -> pd.Series:
    day1_body = (df["Close"].shift(2) - df["Open"].shift(2)).abs()
    day2_body = (df["Close"].shift(1) - df["Open"].shift(1)).abs()
    day1_bullish = df["Close"].shift(2) > df["Open"].shift(2)
    day2_small = day2_body < day1_body * 0.3
    day3_bearish = df["Close"] < df["Open"]
    midpoint = (df["Open"].shift(2) + df["Close"].shift(2)) / 2
    day3_decline = df["Close"] < midpoint
    return day1_bullish & day2_small & day3_bearish & day3_decline
