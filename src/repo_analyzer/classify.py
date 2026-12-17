"""提交信息分类：根据提交标题判断提交意图（修复 / 新功能 / 文档 / 测试 ...）。

函数都是纯函数，并用 icontract 写了前置/后置条件，可以用 CrossHair 做符号执行检查。
"""
from __future__ import annotations

import re
from typing import Dict, List

import icontract

CATEGORIES: List[str] = ["merge", "release", "fix", "feature", "docs", "test", "refactor", "ci", "other"]

# 按优先级排列：先匹配的类别优先
_PATTERNS: Dict[str, re.Pattern] = {
    "merge": re.compile(r"^merge\b", re.I),
    "release": re.compile(r"^(release\b|v?\d+\.\d+(\.\d+)?\b|bump (version|to)|version bump|prep(are)? (for )?\d)", re.I),
    "fix": re.compile(r"\b(fix(es|ed|ing)?|bugs?|bugfix|patch|issue|crash|error|regression|broken|resolve[sd]?|correct(s|ed)?|workaround)\b", re.I),
    "docs": re.compile(r"\b(docs?|documentation|readme|typo|changelog|history|docstring|comment)\b", re.I),
    "test": re.compile(r"\b(tests?|testing|pytest|coverage|tox)\b", re.I),
    "ci": re.compile(r"\b(ci|travis|appveyor|github actions|workflow|pre-commit|lint|flake8|black|ruff|mypy|dependabot)\b", re.I),
    "refactor": re.compile(r"\b(refactor(ed|ing)?|clean(ed)? ?up|cleanup|simplif(y|ied)|rename[sd]?|remove[sd]?|reorgani[sz]e|move[sd]?|style|pep ?8)\b", re.I),
    "feature": re.compile(r"\b(add(s|ed)?|support|implement(s|ed)?|introduce[sd]?|new|feature|allow(s|ed)?|enable[sd]?)\b", re.I),
}

_ISSUE_REF = re.compile(r"(?:#|gh-)(\d+)", re.I)


@icontract.ensure(lambda result: result in CATEGORIES)
def classify_message(subject: str) -> str:
    """返回提交标题所属的类别。"""
    text = subject.strip()
    if not text:
        return "other"
    for name, pattern in _PATTERNS.items():
        if pattern.search(text):
            return name
    return "other"


@icontract.ensure(lambda subject, result: result == (classify_message(subject) == "fix"))
def is_bugfix(subject: str) -> bool:
    return classify_message(subject) == "fix"


@icontract.ensure(lambda result: all(n > 0 for n in result))
@icontract.ensure(lambda result: len(result) == len(set(result)))
def extract_issue_refs(text: str) -> List[int]:
    """从文本中提取 issue/PR 编号（去重、保序）。"""
    seen: List[int] = []
    for m in _ISSUE_REF.finditer(text):
        n = int(m.group(1))
        if n > 0 and n not in seen:
            seen.append(n)
    return seen


@icontract.require(lambda path: len(path) > 0)
@icontract.ensure(lambda result: len(result) > 0)
def module_of(path: str) -> str:
    """把文件路径归一化为"模块"名称。

    ``requests/models.py`` 与 ``src/requests/models.py``（2023 年目录调整后）视为同一模块 ``models``；
    其它文件按顶层目录归类（如 ``tests``、``docs``）。
    """
    p = path.replace("\\", "/")
    parts = [x for x in p.split("/") if x]
    if not parts:
        return "(root)"
    if parts[0] == "src":
        parts = parts[1:] or parts
    if len(parts) >= 2 and parts[0] == "requests":
        if parts[1] == "packages":
            return "packages(vendored)"
        name = parts[-1]
        return name[:-3] if name.endswith(".py") else name
    if len(parts) == 1:
        return "(root)"
    return parts[0]


@icontract.require(lambda counts: all(v >= 0 for v in counts))
@icontract.require(lambda fraction: 0.0 < fraction <= 1.0)
@icontract.ensure(lambda result: 0.0 <= result <= 1.0)
def top_share(counts: List[int], fraction: float = 0.1) -> float:
    """前 ``fraction`` 比例的贡献者占总提交数的比重（帕累托分析）。"""
    total = sum(counts)
    if total == 0 or not counts:
        return 0.0
    k = max(1, int(round(len(counts) * fraction)))
    top = sum(sorted(counts, reverse=True)[:k])
    return min(1.0, top / total)


@icontract.require(lambda counts: all(v >= 0 for v in counts))
@icontract.require(lambda threshold: 0.0 < threshold <= 1.0)
@icontract.ensure(lambda counts, result: 0 <= result <= len(counts))
def bus_factor(counts: List[int], threshold: float = 0.5) -> int:
    """巴士因子：最少多少名开发者的提交合计超过 ``threshold`` 比例。"""
    total = sum(counts)
    if total == 0:
        return 0
    acc = 0
    for i, v in enumerate(sorted(counts, reverse=True), start=1):
        acc += v
        if acc / total > threshold:
            return i
    return len(counts)
