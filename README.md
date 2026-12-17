# repo-evolution-analyzer

基于 Git 历史挖掘的开源 Python 项目演化与缺陷规律分析工具——以 [`psf/requests`](https://github.com/psf/requests) 为实证研究对象（《开源软件基础》课程大作业）。

## 项目特点与所涉开源工具

| 模块 | 所用工具 / 库 | 用途 |
|---|---|---|
| 环境与依赖管理 | `venv` / `pip` / `pyproject.toml` | 虚拟环境隔离与可编辑安装 |
| Git 历史采集 | `subprocess` + `git log --numstat` / `git cat-file` | 解析全量提交 DAG、文件改动行数与 Git 底层对象 |
| 网页与 API 采集 | `requests` + `BeautifulSoup4` | 爬取官方文档 Release History，分页拉取 GitHub Issues / PR |
| 数据分析 | `pandas` | 贡献者别名归并、帕累托集中度、巴士因子、模块热点与共变矩阵 |
| 可视化 | `matplotlib` + `graphviz` | 趋势图、热力图、模块共变 DOT 图与网络图 |
| 交互式分析 | `Jupyter Notebook` | 可复现的交互式探索报告（`notebooks/analysis.ipynb`） |
| 质量与契约验证 | `unittest` + `coverage` + `icontract` + `CrossHair` | 单元测试、分支覆盖率统计与基于 Z3 的符号执行契约校验 |
| 文档排版 | `XeLaTeX` + `ctexrep` + `TikZ` | 编译毕业论文规范版式的中文 PDF 报告（含矢量架构图与三线表） |

## 目录结构

```text
repo-evolution-analyzer/
├── src/repo_analyzer/
│   ├── collector.py      # subprocess 调用 git log / git cat-file
│   ├── classify.py       # 提交分类、模块归类、巴士因子（含 icontract 契约）
│   ├── crawler.py        # BeautifulSoup 爬发布历史 + GitHub Issues 游标分页采集
│   ├── metrics.py        # pandas 演化与缺陷指标计算
│   ├── visualize.py      # matplotlib 图表 + graphviz DOT 生成
│   └── cli.py            # 命令行入口
├── tests/                # unittest 测试套件（含临时 Git 仓库构造与 Mock）
├── notebooks/
│   └── analysis.ipynb    # 已执行并保留结果的交互式分析 Notebook
├── output/               # psf/requests 实证结果（汇总 JSON、CSV 与 11 张图）
├── docs/
│   ├── report.tex                   # XeLaTeX 课程大作业论文源码（含 TikZ 矢量架构图）
│   ├── 开源软件基础大作业报告.pdf      # XeLaTeX 编译产出的正式 PDF 报告
│   └── report.md                    # Markdown 版本源文档
├── pyproject.toml
├── requirements.txt
└── README.md
```

## 快速开始

```powershell
# 1. 创建并激活虚拟环境（建议使用清华镜像源）
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
pip install --no-deps -e .

# 2. 克隆目标仓库并运行完整分析
git clone https://github.com/psf/requests.git ..\data\requests
python -m repo_analyzer --repo ..\data\requests --out output --max-pages 50
```

> 可选：设置环境变量 `GITHUB_TOKEN` 可将 GitHub API 速率限制从 60 次/小时提升至 5000 次/小时；若离线运行，可添加 `--skip-issues`，发布历史将自动回退解析本地 `HISTORY.md`。

## 运行测试、覆盖率与契约验证

```powershell
# 单元测试 + 分支覆盖率
python -m coverage run -m unittest discover -s tests -t tests -v
python -m coverage report

# 基于 Z3 的 CrossHair 符号执行契约检查
crosshair check --per_condition_timeout 10 --per_path_timeout 3 src\repo_analyzer\classify.py
```

## 主要分析发现（psf/requests, 2011-02 至 2026-12）

- **历史规模**：6,497 次提交（4,885 次非合并提交，1,612 次合并提交），771 位贡献者，162 个发布版本，跨度 15.8 年。
- **生命周期**：经历 2011–2012 爆发期、2013–2017 成熟期、2019 年移交 PSF 后的长期稳定维护期。
- **核心集中度**：前 10% 贡献者完成 78.1% 的提交，**巴士因子为 2**（创始人 Kenneth Reitz 占 45.3%）。
- **缺陷与响应规律**：修复类提交占 15.1%，改动中位数仅 5 行（显著小于 feature/refactor）；核心缺陷集中于 `models`、`sessions`、`utils` 与 `auth`；5,000 条 Issue/PR 样本关闭耗时呈强重尾分布（中位数 0.3 天，P90 达 203.5 天），且在 2019 年维护交接期出现显著的响应断层（中位数飙升至 106.8 天）。
