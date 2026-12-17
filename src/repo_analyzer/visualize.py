"""可视化模块：matplotlib 画统计图，graphviz 画模块共变关系图。"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _save(fig, out: Path, name: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_yearly(yearly: pd.DataFrame, out: Path) -> Path:
    fig, ax1 = plt.subplots(figsize=(9, 4.5))
    ax1.bar(yearly.index, yearly["commits"], color="#4C72B0", label="非合并提交数")
    ax1.set_xlabel("年份")
    ax1.set_ylabel("提交数")
    ax2 = ax1.twinx()
    ax2.plot(yearly.index, yearly["authors"], color="#DD8452", marker="o", label="活跃贡献者")
    ax2.plot(yearly.index, yearly["new_authors"], color="#55A868", marker="s", ls="--", label="新贡献者")
    ax2.set_ylabel("人数")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right")
    ax1.set_title("每年提交数与贡献者数")
    ax1.set_xticks(yearly.index)
    ax1.tick_params(axis="x", rotation=45)
    return _save(fig, out, "fig_yearly_activity.png")


def plot_monthly(monthly: pd.Series, out: Path, releases: Optional[pd.DataFrame] = None) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4))
    ts = monthly.copy()
    ts.index = ts.index.to_timestamp()
    ax.plot(ts.index, ts.values, lw=0.8, color="#8C8C8C", label="月提交数")
    ax.plot(ts.index, ts.rolling(6, min_periods=1).mean(), color="#C44E52", lw=2, label="6 个月滑动平均")
    if releases is not None and not releases.empty:
        for _, r in releases[releases["kind"] != "patch"].iterrows():
            ax.axvline(r["date"], color="#4C72B0", alpha=0.25, lw=1)
        majors = releases[releases["kind"] == "major"]
        for _, r in majors.iterrows():
            ax.text(r["date"], ax.get_ylim()[1] * 0.92, r["version"], fontsize=8, color="#4C72B0")
    ax.set_title("月度提交趋势（竖线为 major / minor 版本发布）")
    ax.set_ylabel("提交数")
    ax.legend()
    return _save(fig, out, "fig_monthly_trend.png")


def plot_contribution_curve(curve: pd.Series, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(6, 4.5))
    x = [0] + [v * 100 for v in curve.index]
    y = [0] + [v * 100 for v in curve.values]
    ax.plot(x, y, color="#4C72B0", lw=2)
    ax.plot([0, 100], [0, 100], ls="--", color="gray", lw=1, label="完全平均")
    for pct in (1, 10):
        idx = max(0, int(len(curve) * pct / 100) - 1)
        val = curve.values[idx] * 100
        ax.scatter([pct], [val], color="#C44E52", zorder=3)
        ax.annotate(f"前 {pct}% 开发者 → {val:.1f}% 提交", (pct, val), xytext=(pct + 8, val - 8), fontsize=9)
    ax.set_xlabel("开发者累计比例 (%)")
    ax.set_ylabel("提交累计比例 (%)")
    ax.set_title("贡献集中度曲线")
    ax.legend(loc="lower right")
    return _save(fig, out, "fig_contribution_curve.png")


def plot_top_authors(top: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 5))
    data = top.iloc[::-1]
    ax.barh(data.index, data["commits"], color="#55A868")
    for i, (c, s) in enumerate(zip(data["commits"], data["share"])):
        ax.text(c, i, f" {c} ({s:.1%})", va="center", fontsize=8)
    ax.set_xlabel("非合并提交数")
    ax.set_title("提交数最多的开发者")
    return _save(fig, out, "fig_top_authors.png")


def plot_category_trend(cat: pd.DataFrame, out: Path) -> Path:
    order = [c for c in ["fix", "feature", "docs", "test", "refactor", "ci", "release", "other"] if c in cat.columns]
    share = cat[order].div(cat[order].sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    share.plot(kind="bar", stacked=True, ax=ax, colormap="tab10", width=0.85)
    ax.set_ylabel("占比")
    ax.set_xlabel("年份")
    ax.set_title("各年份提交类型构成")
    ax.legend(bbox_to_anchor=(1.01, 1), loc="upper left")
    return _save(fig, out, "fig_category_trend.png")


def plot_module_hotspots(hot: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 5))
    data = hot.sort_values("commits")
    ax.barh(data.index, data["commits"], color="#B0C4DE", label="全部提交")
    ax.barh(data.index, data["fix_commits"], color="#C44E52", label="修复类提交")
    for i, r in enumerate(data.itertuples()):
        ax.text(r.commits, i, f" {r.fix_ratio:.0%}", va="center", fontsize=8)
    ax.set_xlabel("涉及该模块的提交数（右侧为修复占比）")
    ax.set_title("源码模块热点与缺陷修复分布")
    ax.legend(loc="lower right")
    return _save(fig, out, "fig_module_hotspots.png")


def plot_weekday_hour(mat: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 3.6))
    im = ax.imshow(mat.values, aspect="auto", cmap="YlGnBu")
    ax.set_yticks(range(7))
    ax.set_yticklabels(WEEKDAYS)
    ax.set_xticks(range(24))
    ax.set_xlabel("提交者本地时间（小时）")
    ax.set_title("提交时间分布热力图")
    fig.colorbar(im, ax=ax, label="提交数")
    return _save(fig, out, "fig_weekday_hour.png")


def plot_cochange_heatmap(mat: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(mat.values, cmap="Reds")
    ax.set_xticks(range(len(mat)))
    ax.set_xticklabels(mat.columns, rotation=60, ha="right")
    ax.set_yticks(range(len(mat)))
    ax.set_yticklabels(mat.index)
    for i in range(len(mat)):
        for j in range(len(mat)):
            ax.text(j, i, int(mat.values[i, j]), ha="center", va="center", fontsize=6)
    ax.set_title("模块共变矩阵（同一次提交中同时修改的次数）")
    fig.colorbar(im, ax=ax)
    return _save(fig, out, "fig_cochange_heatmap.png")


def plot_releases(rel: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4))
    by_year = rel.groupby(rel["date"].dt.year).agg(releases=("version", "size"), bugfix=("n_bugfix", "sum"))
    ax.bar(by_year.index - 0.2, by_year["releases"], width=0.4, label="发布次数", color="#4C72B0")
    ax.bar(by_year.index + 0.2, by_year["bugfix"], width=0.4, label="Changelog 中的 Bugfix 条目", color="#C44E52")
    ax.set_xticks(by_year.index)
    ax.tick_params(axis="x", rotation=45)
    ax.set_title("每年版本发布次数与修复条目数")
    ax.legend()
    return _save(fig, out, "fig_releases.png")


def plot_issue_close_time(idf: pd.DataFrame, out: Path) -> Path:
    import numpy as np

    fig, ax = plt.subplots(figsize=(8, 4))
    bins = np.logspace(-3, 4, 40)
    for is_pr, label, color in [(False, "Issue", "#C44E52"), (True, "Pull Request", "#4C72B0")]:
        data = idf[(idf["is_pr"] == is_pr)]["days_open"].dropna().clip(lower=1e-3)
        ax.hist(data, bins=bins, alpha=0.6, label=label, color=color)
    ax.set_xscale("log")
    ax.set_xlabel("从创建到关闭的天数（对数坐标）")
    ax.set_ylabel("数量")
    ax.set_title("Issue / PR 关闭耗时分布")
    ax.legend()
    return _save(fig, out, "fig_issue_close_time.png")


def cochange_graph(mat: pd.DataFrame, out: Path, min_weight: int = 20) -> Path:
    """用 graphviz 生成模块共变关系图（DOT 源码及 PNG）；未安装 Graphviz 时用 matplotlib 渲染网络图作为回退。"""
    import graphviz
    import numpy as np

    g = graphviz.Graph("cochange", engine="neato", format="png")
    g.attr(overlap="false", splines="true", fontname="Microsoft YaHei")
    g.attr("node", shape="ellipse", style="filled", fillcolor="#EAF2F8", fontname="Microsoft YaHei")
    for m in mat.index:
        g.node(m, f"{m}\\n({int(mat.loc[m, m])})")
    names = list(mat.index)
    maxw = max(1, max(int(mat.iloc[i, j]) for i in range(len(names)) for j in range(i + 1, len(names))) if len(names) > 1 else 1)
    edges = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            w = int(mat.loc[a, b])
            if w >= min_weight:
                edges.append((a, b, w))
                g.edge(a, b, label=str(w), penwidth=f"{0.5 + 5 * w / maxw:.2f}", fontsize="9")
    out.mkdir(parents=True, exist_ok=True)
    dot_path = out / "fig_cochange_graph.dot"
    dot_path.write_text(g.source, encoding="utf-8")
    try:
        return Path(g.render(filename="fig_cochange_graph", directory=str(out), cleanup=True))
    except graphviz.ExecutableNotFound:
        # 清理 graphviz.render 留下的无后缀中间文件
        raw_tmp = out / "fig_cochange_graph"
        if raw_tmp.exists() and raw_tmp.is_file():
            raw_tmp.unlink()
        # 用 matplotlib 圆环布局补绘模块共变网络图，便于直接插入论文
        if names:
            fig, ax = plt.subplots(figsize=(7.5, 7.5))
            angles = np.linspace(0, 2 * np.pi, len(names), endpoint=False)
            pos = {name: (np.cos(a), np.sin(a)) for name, a in zip(names, angles)}
            for a, b, w in edges:
                x1, y1 = pos[a]
                x2, y2 = pos[b]
                ax.plot([x1, x2], [y1, y2], color="#4C72B0",
                        alpha=0.25 + 0.65 * (w / maxw), lw=0.8 + 4.5 * (w / maxw), zorder=1)
                if w >= maxw * 0.4:
                    ax.text((x1 + x2) / 2, (y1 + y2) / 2, str(w), fontsize=7, color="#333333",
                            ha="center", va="center",
                            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.75))
            diag = [int(mat.loc[m, m]) for m in names]
            maxd = max(1, max(diag))
            for m, d in zip(names, diag):
                x, y = pos[m]
                ax.scatter([x], [y], s=300 + 1200 * (d / maxd), color="#EAF2F8",
                           edgecolors="#2C5F8A", linewidths=1.5, zorder=2)
                ax.text(x, y, f"{m}\n({d})", ha="center", va="center", fontsize=8, zorder=3)
            ax.set_xlim(-1.35, 1.35)
            ax.set_ylim(-1.35, 1.35)
            ax.axis("off")
            ax.set_title(f"核心源码模块共变网络图（边权 ≥ {min_weight}）")
            _save(fig, out, "fig_cochange_network.png")
        return dot_path
