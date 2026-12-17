"""统计分析模块：把提交 / 文件 / 发布 / issue 数据整理成 pandas 表格并计算各项指标。"""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from .classify import bus_factor, classify_message, extract_issue_refs, module_of, top_share
from .collector import Commit


def commits_frame(commits: List[Commit]) -> pd.DataFrame:
    df = pd.DataFrame([{
        "sha": c.sha,
        "author": c.author,
        "email": c.email,
        "date": pd.Timestamp(c.author_date).tz_convert("UTC") if c.author_date.tzinfo else pd.Timestamp(c.author_date),
        "local_hour": c.author_date.hour,
        "weekday": c.author_date.weekday(),
        "subject": c.subject,
        "is_merge": c.is_merge,
        "n_files": len(c.files),
        "added": c.lines_added,
        "deleted": c.lines_deleted,
    } for c in commits])
    if df.empty:
        return df
    df["category"] = df["subject"].map(classify_message)
    df["is_fix"] = df["category"].eq("fix")
    df["issue_refs"] = df["subject"].map(extract_issue_refs)
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.tz_localize(None).dt.to_period("M")
    return df.sort_values("date").reset_index(drop=True)


def files_frame(commits: List[Commit], cdf: pd.DataFrame) -> pd.DataFrame:
    rows = [{"sha": c.sha, "path": f.path, "added": f.added, "deleted": f.deleted}
            for c in commits if not c.is_merge for f in c.files]
    fdf = pd.DataFrame(rows, columns=["sha", "path", "added", "deleted"])
    if fdf.empty:
        return fdf
    fdf["module"] = fdf["path"].map(module_of)
    meta = cdf.set_index("sha")[["year", "is_fix", "author"]]
    return fdf.join(meta, on="sha")


def merge_aliases(cdf: pd.DataFrame) -> pd.DataFrame:
    """同一开发者可能用多个名字/邮箱提交：按邮箱归并，取最常用的名字。"""
    if cdf.empty:
        return cdf
    canonical = cdf.groupby("email")["author"].agg(lambda s: s.value_counts().index[0])
    cdf = cdf.copy()
    cdf["author"] = cdf["email"].map(canonical)
    by_name = cdf.groupby("author")["email"].first()
    cdf["email"] = cdf["author"].map(by_name)
    return cdf


# ------------------------------------------------------------------ 指标
def overview(cdf: pd.DataFrame, fdf: pd.DataFrame) -> Dict[str, object]:
    nm = cdf[~cdf["is_merge"]]
    counts = nm["author"].value_counts().tolist()
    return {
        "提交总数": int(len(cdf)),
        "非合并提交数": int(len(nm)),
        "合并提交数": int(cdf["is_merge"].sum()),
        "贡献者数": int(cdf["author"].nunique()),
        "首次提交": str(cdf["date"].min().date()),
        "最近提交": str(cdf["date"].max().date()),
        "跨度(年)": round((cdf["date"].max() - cdf["date"].min()).days / 365.25, 1),
        "累计新增行": int(nm["added"].sum()),
        "累计删除行": int(nm["deleted"].sum()),
        "修复类提交占比": round(float(nm["is_fix"].mean()), 3),
        "前10%贡献者提交占比": round(top_share(counts, 0.1), 3),
        "巴士因子(50%)": bus_factor(counts, 0.5),
        "涉及文件数": int(fdf["path"].nunique()) if not fdf.empty else 0,
    }


def yearly_activity(cdf: pd.DataFrame) -> pd.DataFrame:
    nm = cdf[~cdf["is_merge"]]
    g = nm.groupby("year")
    out = pd.DataFrame({
        "commits": g.size(),
        "authors": g["author"].nunique(),
        "added": g["added"].sum(),
        "deleted": g["deleted"].sum(),
        "fix_ratio": g["is_fix"].mean().round(3),
    })
    out["merges"] = cdf[cdf["is_merge"]].groupby("year").size().reindex(out.index, fill_value=0)
    # 新贡献者：首次提交出现在该年的作者数
    first_year = nm.groupby("author")["year"].min()
    out["new_authors"] = first_year.value_counts().reindex(out.index, fill_value=0)
    return out


def monthly_commits(cdf: pd.DataFrame) -> pd.Series:
    nm = cdf[~cdf["is_merge"]]
    return nm.groupby("month").size()


def top_authors(cdf: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    nm = cdf[~cdf["is_merge"]]
    g = nm.groupby("author")
    out = pd.DataFrame({
        "commits": g.size(),
        "added": g["added"].sum(),
        "deleted": g["deleted"].sum(),
        "first": g["date"].min().dt.date,
        "last": g["date"].max().dt.date,
    }).sort_values("commits", ascending=False)
    out["share"] = (out["commits"] / out["commits"].sum()).round(3)
    out["active_years"] = ((pd.to_datetime(out["last"]) - pd.to_datetime(out["first"])).dt.days / 365.25).round(1)
    return out.head(n)


def contribution_curve(cdf: pd.DataFrame) -> pd.Series:
    """累计贡献曲线（洛伦兹曲线的反向形式）：前 x% 的开发者贡献了 y% 的提交。"""
    counts = cdf[~cdf["is_merge"]]["author"].value_counts().sort_values(ascending=False)
    cum = counts.cumsum() / counts.sum()
    cum.index = [(i + 1) / len(counts) for i in range(len(counts))]
    return cum


def category_by_year(cdf: pd.DataFrame) -> pd.DataFrame:
    nm = cdf[~cdf["is_merge"]]
    return pd.crosstab(nm["year"], nm["category"])


def module_hotspots(fdf: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    g = fdf.groupby("module")
    out = pd.DataFrame({
        "commits": g["sha"].nunique(),
        "churn": g["added"].sum() + g["deleted"].sum(),
        "fix_commits": fdf[fdf["is_fix"]].groupby("module")["sha"].nunique(),
        "authors": g["author"].nunique(),
    }).fillna(0).astype(int)
    out["fix_ratio"] = (out["fix_commits"] / out["commits"]).round(3)
    return out.sort_values("commits", ascending=False).head(n)


def file_hotspots(fdf: pd.DataFrame, n: int = 15, only_source: bool = True) -> pd.DataFrame:
    df = fdf
    if only_source:
        df = df[df["path"].str.endswith(".py") & ~df["module"].isin(["tests", "packages(vendored)", "docs"])]
    g = df.groupby("module")
    out = pd.DataFrame({
        "commits": g["sha"].nunique(),
        "fix_commits": df[df["is_fix"]].groupby("module")["sha"].nunique(),
        "churn": g["added"].sum() + g["deleted"].sum(),
    }).fillna(0).astype(int)
    out["fix_ratio"] = (out["fix_commits"] / out["commits"]).round(3)
    return out.sort_values("fix_commits", ascending=False).head(n)


def cochange_matrix(fdf: pd.DataFrame, modules: List[str]) -> pd.DataFrame:
    """模块共变矩阵：两个模块在同一次提交中同时被修改的次数。"""
    sub = fdf[fdf["module"].isin(modules)][["sha", "module"]].drop_duplicates()
    onehot = pd.crosstab(sub["sha"], sub["module"]).clip(upper=1)
    m = onehot.T.dot(onehot)
    return m.reindex(index=modules, columns=modules, fill_value=0)


def weekday_hour(cdf: pd.DataFrame) -> pd.DataFrame:
    nm = cdf[~cdf["is_merge"]]
    return pd.crosstab(nm["weekday"], nm["local_hour"]).reindex(index=range(7), columns=range(24), fill_value=0)


def commit_size_stats(cdf: pd.DataFrame) -> pd.DataFrame:
    nm = cdf[~cdf["is_merge"]].copy()
    nm["size"] = nm["added"] + nm["deleted"]
    return nm.groupby("category")["size"].describe(percentiles=[0.5, 0.9])[["count", "mean", "50%", "90%"]].round(1)


# ------------------------------------------------------------------ 发布 & Issue
def releases_frame(rows: List[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    df["major"] = df["version"].str.split(".").str[0]
    df["kind"] = df["version"].map(_release_kind)
    df["days_since_prev"] = df["date"].diff().dt.days
    return df


def _release_kind(v: str) -> str:
    parts = (v.split(".") + ["0", "0"])[:3]
    if parts[1] == "0" and parts[2] == "0":
        return "major"
    if parts[2] == "0":
        return "minor"
    return "patch"


def issues_frame(rows: List[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["created_at"] = pd.to_datetime(df["created_at"])
    df["closed_at"] = pd.to_datetime(df["closed_at"])
    df["days_open"] = (df["closed_at"] - df["created_at"]).dt.total_seconds() / 86400
    df["year"] = df["created_at"].dt.year
    df["is_bug_label"] = df["labels"].map(lambda ls: any("bug" in x.lower() for x in ls))
    df["title_bug"] = df["title"].map(lambda t: classify_message(t) == "fix")
    return df


def issue_stats(idf: pd.DataFrame) -> Optional[pd.DataFrame]:
    if idf is None or idf.empty:
        return None
    rows = []
    for kind, sub in [("Issue", idf[~idf["is_pr"]]), ("Pull Request", idf[idf["is_pr"]])]:
        closed = sub["days_open"].dropna()
        rows.append({
            "类型": kind,
            "数量": len(sub),
            "已关闭": int(sub["closed_at"].notna().sum()),
            "关闭耗时中位数(天)": round(closed.median(), 1) if len(closed) else None,
            "关闭耗时P90(天)": round(closed.quantile(0.9), 1) if len(closed) else None,
            "1天内关闭比例": round(float((closed <= 1).mean()), 3) if len(closed) else None,
        })
    return pd.DataFrame(rows).set_index("类型")


def issue_yearly(idf: pd.DataFrame) -> pd.DataFrame:
    iss = idf[~idf["is_pr"]]
    g = iss.groupby("year")
    return pd.DataFrame({
        "issues": g.size(),
        "bug_like": g["title_bug"].sum(),
        "median_days_open": g["days_open"].median().round(1),
    })
