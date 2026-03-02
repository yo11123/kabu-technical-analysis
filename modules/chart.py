import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

_MA_COLORS = ["#2196F3", "#FF9800", "#4CAF50", "#E91E63", "#9C27B0"]


def _fmt(index: pd.Index) -> list[str]:
    """DatetimeIndex を 'YYYY-MM-DD' 文字列リストに変換する。"""
    return index.strftime("%Y-%m-%d").tolist()


def create_candlestick_chart(
    df: pd.DataFrame,
    title: str = "",
    quiz_mode: bool = False,
    quiz_end_date=None,
    reveal_from: int | None = None,
) -> go.Figure:
    """
    Plotly のローソク足チャート（出来高サブプロット付き）を生成する。

    x 軸を category 型にすることで非取引日（土日・祝日）の隙間を除去する。
    """
    has_volume = "Volume" in df.columns

    fig = make_subplots(
        rows=2 if has_volume else 1,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.75, 0.25] if has_volume else [1.0],
    )

    # ─── ローソク足 ─────────────────────────────────────────────
    if reveal_from is not None:
        df_visible = df.iloc[:reveal_from]
        df_hidden = df.iloc[reveal_from:]

        fig.add_trace(
            go.Candlestick(
                x=_fmt(df_visible.index),
                open=df_visible["Open"],
                high=df_visible["High"],
                low=df_visible["Low"],
                close=df_visible["Close"],
                increasing_line_color="#26a69a",
                decreasing_line_color="#ef5350",
                name="ローソク足",
                showlegend=False,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Candlestick(
                x=_fmt(df_hidden.index),
                open=df_hidden["Open"],
                high=df_hidden["High"],
                low=df_hidden["Low"],
                close=df_hidden["Close"],
                increasing_line_color="#00BCD4",
                decreasing_line_color="#FF5722",
                name="正解ゾーン",
                showlegend=True,
            ),
            row=1, col=1,
        )
    else:
        fig.add_trace(
            go.Candlestick(
                x=_fmt(df.index),
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                increasing_line_color="#26a69a",
                decreasing_line_color="#ef5350",
                name="ローソク足",
                showlegend=False,
            ),
            row=1, col=1,
        )

    x_all = _fmt(df.index)

    # ─── SMA ────────────────────────────────────────────────────
    for i, col in enumerate(sorted(c for c in df.columns if c.startswith("SMA_"))):
        fig.add_trace(
            go.Scatter(
                x=x_all, y=df[col],
                line=dict(color=_MA_COLORS[i % len(_MA_COLORS)], width=1.2),
                name=f"SMA {col.split('_')[1]}",
            ),
            row=1, col=1,
        )

    # ─── EMA ────────────────────────────────────────────────────
    for i, col in enumerate(sorted(c for c in df.columns if c.startswith("EMA_"))):
        fig.add_trace(
            go.Scatter(
                x=x_all, y=df[col],
                line=dict(color=_MA_COLORS[i % len(_MA_COLORS)], width=1.2, dash="dot"),
                name=f"EMA {col.split('_')[1]}",
            ),
            row=1, col=1,
        )

    # ─── ボリンジャーバンド ──────────────────────────────────────
    if "BB_upper" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=x_all, y=df["BB_upper"],
                line=dict(color="rgba(100,149,237,0.5)", width=1),
                name="BB上限",
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_all, y=df["BB_lower"],
                line=dict(color="rgba(100,149,237,0.5)", width=1),
                fill="tonexty",
                fillcolor="rgba(100,149,237,0.07)",
                name="BB下限",
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=x_all, y=df["BB_middle"],
                line=dict(color="rgba(100,149,237,0.8)", width=1, dash="dash"),
                name="BB中心",
                showlegend=False,
            ),
            row=1, col=1,
        )

    # ─── パターン検出マーカー ────────────────────────────────────
    if "pattern_name" in df.columns:
        detected = df[df["pattern_name"].notna()]
        if not detected.empty:
            fig.add_trace(
                go.Scatter(
                    x=_fmt(detected.index),
                    y=detected["High"] * 1.01,
                    mode="markers+text",
                    marker=dict(symbol="triangle-down", size=10, color="#FF6F00"),
                    text=detected["pattern_name"].str.split(",").str[0],
                    textposition="top center",
                    textfont=dict(size=9),
                    name="パターン",
                ),
                row=1, col=1,
            )

    # ─── 出来高バー ──────────────────────────────────────────────
    if has_volume:
        colors = [
            "#26a69a" if c >= o else "#ef5350"
            for o, c in zip(df["Open"], df["Close"])
        ]
        fig.add_trace(
            go.Bar(
                x=x_all, y=df["Volume"],
                marker_color=colors,
                name="出来高",
                showlegend=False,
            ),
            row=2, col=1,
        )
        for col in (c for c in df.columns if c.startswith("Vol_MA_")):
            fig.add_trace(
                go.Scatter(
                    x=x_all, y=df[col],
                    line=dict(color="#FF9800", width=1),
                    name=f"出来高MA {col.split('_')[2]}",
                ),
                row=2, col=1,
            )

    # ─── クイズモードの縦線 ──────────────────────────────────────
    if quiz_mode and quiz_end_date is not None:
        x_str = pd.Timestamp(quiz_end_date).strftime("%Y-%m-%d")
        fig.add_shape(
            type="line",
            x0=x_str, x1=x_str,
            y0=0, y1=1,
            xref="x", yref="paper",
            line=dict(color="rgba(255,87,34,0.8)", width=2, dash="dash"),
        )
        fig.add_annotation(
            x=x_str, y=1,
            xref="x", yref="paper",
            text="← ここから予測",
            showarrow=False,
            xanchor="left",
            yanchor="top",
            font=dict(color="rgba(255,87,34,1)", size=12),
        )

    # ─── レイアウト設定 ──────────────────────────────────────────
    fig.update_layout(
        title=dict(text=title, font=dict(size=16)),
        xaxis_rangeslider_visible=False,
        height=600,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=20, t=60, b=40),
        plot_bgcolor="#0e1117",
        paper_bgcolor="#0e1117",
        font=dict(color="#fafafa"),
    )
    # category 型にすることで非取引日の隙間をなくす
    fig.update_xaxes(type="category", showgrid=True, gridcolor="#2a2a2a",
                     tickangle=-45, nticks=20)
    fig.update_yaxes(showgrid=True, gridcolor="#2a2a2a")

    return fig
