import pandas as pd
import yfinance as yf
import streamlit as st


@st.cache_data(ttl=3600)
def fetch_stock_data(ticker: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame | None:
    """
    yfinance で OHLCV データを取得する。1時間キャッシュ。

    Args:
        ticker: "7203.T" 形式のティッカーシンボル
        period: "1mo" / "3mo" / "6mo" / "1y" / "2y"
        interval: "1d" / "1wk"

    Returns:
        columns=[Open, High, Low, Close, Volume] の DataFrame。取得失敗時は None。
    """
    try:
        ticker_obj = yf.Ticker(ticker)
        df = ticker_obj.history(period=period, interval=interval)

        if df is None or df.empty:
            return None

        # 列名を正規化（大文字始まりに統一）
        df.columns = [col.capitalize() for col in df.columns]

        # タイムゾーン除去
        if df.index.tz is not None:
            df.index = df.index.tz_localize(None)

        # 必要な列のみ抽出
        cols = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
        df = df[cols].copy()

        # NaN が多すぎる場合は失敗扱い
        if df["Close"].isna().sum() > len(df) * 0.3:
            return None

        df.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)
        return df

    except Exception as e:
        st.error(f"データ取得エラー ({ticker}): {e}")
        return None


def load_tickers(filepath: str) -> list[dict]:
    """
    nikkei225_tickers.txt を読み込んで銘柄リストを返す。

    Returns:
        [{"code": "7203.T", "name": "トヨタ自動車", "sector": "輸送用機器"}, ...]
    """
    tickers = []
    try:
        with open(filepath, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split(",")
                if len(parts) >= 2:
                    tickers.append({
                        "code": parts[0].strip(),
                        "name": parts[1].strip(),
                        "sector": parts[2].strip() if len(parts) >= 3 else "",
                    })
    except FileNotFoundError:
        st.warning(f"銘柄リストファイルが見つかりません: {filepath}")
    return tickers
