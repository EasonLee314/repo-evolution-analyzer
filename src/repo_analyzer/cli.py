"""命令行入口：python -m repo_analyzer --repo <git 仓库> --out <输出目录>"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import collector, crawler, metrics, visualize


def run(repo: Path, out: Path, github: str = "psf/requests", skip_issues: bool = False,
        max_pages: int = 50) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data_dir, fig_dir = out / "data", out / "figures"

    print(f"[1/5] 采集 git 历史: {repo}")
    commits = collector.collect_commits(repo)
    collector.save_csv(collector.commits_to_rows(commits), data_dir / "commits.csv")
    collector.save_csv(collector.file_rows(commits), data_dir / "file_changes.csv")

    print(f"[2/5] 统计分析 ({len(commits)} 个提交)")
    cdf = metrics.merge_aliases(metrics.commits_frame(commits))
    fdf = metrics.files_frame(commits, cdf)
    summary = metrics.overview(cdf, fdf)
    yearly = metrics.yearly_activity(cdf)
    top = metrics.top_authors(cdf)
    cat = metrics.category_by_year(cdf)
    hot_mod = metrics.module_hotspots(fdf)
    hot_src = metrics.file_hotspots(fdf)
    src_modules = hot_src.sort_values("commits", ascending=False).head(12).index.tolist()
    co = metrics.cochange_matrix(fdf, src_modules)

    print("[3/5] 爬取发布历史 / issue")
    releases, rel_source = crawler.fetch_release_history(repo / "HISTORY.md")
    rel = metrics.releases_frame(crawler.releases_to_rows(releases))
    idf = None
    if not skip_issues:
        try:
            issues = crawler.fetch_issues(github, cache=data_dir / "issues.json", max_pages=max_pages)
            idf = metrics.issues_frame(issues)
        except Exception as e:  # 网络问题不影响其余分析
            print(f"    issue 获取失败，跳过: {e}")

    print("[4/5] 绘图")
    figs = [
        visualize.plot_yearly(yearly, fig_dir),
        visualize.plot_monthly(metrics.monthly_commits(cdf), fig_dir, rel if not rel.empty else None),
        visualize.plot_contribution_curve(metrics.contribution_curve(cdf), fig_dir),
        visualize.plot_top_authors(top, fig_dir),
        visualize.plot_category_trend(cat, fig_dir),
        visualize.plot_module_hotspots(hot_src, fig_dir),
        visualize.plot_weekday_hour(metrics.weekday_hour(cdf), fig_dir),
        visualize.plot_cochange_heatmap(co, fig_dir),
        visualize.cochange_graph(co, fig_dir),
    ]
    if not rel.empty:
        figs.append(visualize.plot_releases(rel, fig_dir))
    if idf is not None and not idf.empty:
        figs.append(visualize.plot_issue_close_time(idf, fig_dir))

    print("[5/5] 导出结果表")
    tables = {
        "yearly": yearly, "top_authors": top, "category_by_year": cat,
        "module_hotspots": hot_mod, "source_hotspots": hot_src, "cochange": co,
        "commit_size": metrics.commit_size_stats(cdf),
    }
    if not rel.empty:
        tables["releases"] = rel
    if idf is not None and not idf.empty:
        tables["issue_stats"] = metrics.issue_stats(idf)
        tables["issue_yearly"] = metrics.issue_yearly(idf)
    for name, df in tables.items():
        df.to_csv(data_dir / f"{name}.csv", encoding="utf-8-sig")
    summary["发布版本数"] = int(len(rel))
    summary["发布历史来源"] = rel_source
    summary["issue/PR 样本数"] = 0 if idf is None else int(len(idf))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in summary.items():
        print(f"    {k}: {v}")
    print(f"完成，图表 {len(figs)} 张，输出目录: {out}")
    return summary


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="开源仓库演化与缺陷规律分析工具")
    p.add_argument("--repo", type=Path, required=True, help="本地 git 仓库路径")
    p.add_argument("--out", type=Path, default=Path("output"), help="输出目录")
    p.add_argument("--github", default="psf/requests", help="GitHub 仓库名 owner/name")
    p.add_argument("--skip-issues", action="store_true", help="不访问 GitHub API")
    p.add_argument("--max-pages", type=int, default=50, help="issue API 最大页数（每页 100 条）")
    a = p.parse_args(argv)
    run(a.repo, a.out, a.github, a.skip_issues, a.max_pages)


if __name__ == "__main__":
    main()
