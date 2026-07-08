"""Build executive AI Lab daily radar items from repository details."""

from __future__ import annotations

import re

from scripts.extract_keywords import extract_keywords
from scripts.score_confidence import score_confidence
from scripts.score_relevance import confidence_level_label, score_relevance


TECHNICAL_EVIDENCE_TERMS = [
    "architecture", "design", "workflow", "pipeline", "local", "memory", "graph", "index",
    "agent", "tool", "cli", "plugin", "benchmark", "docker", "api", "runtime", "sandbox",
    "knowledge graph", "code graph", "mcp", "deployment", "test", "evaluation",
]

DEFAULT_PRESERVE_TERMS = [
    "code graph",
    "CLI",
    "MCP",
    "agent memory",
    "plugin",
    "Docker",
    "API",
    "sandbox",
    "knowledge graph",
    "vector search",
    "RAG",
]


def summarize_repo(repo: dict) -> dict:
    keyword_data = extract_keywords(repo)
    repo_with_keywords = {**repo, **keyword_data}
    confidence = score_confidence(repo_with_keywords)
    repo_with_scores = {
        **repo_with_keywords,
        "confidence_score": confidence["score"],
        "confidence_level": confidence["level"],
        "confidence_level_label": confidence.get("level_label") or confidence_level_label(confidence["score"]),
        "confidence_breakdown": confidence["breakdown"],
    }
    relevance = score_relevance(repo_with_scores)
    technical_core_summary = _technical_summary(repo_with_scores)
    repo_with_summary = {**repo_with_scores, "technical_core_summary": technical_core_summary}
    return {
        **repo_with_summary,
        "relevance": relevance,
        "relevance_score": relevance["score"],
        "relevance_level": relevance["level"],
        "relevance_level_label": relevance["level_label"],
        "matched_directions": relevance["top_directions"],
        "lab_takeaway": _lab_takeaway(repo_with_summary, relevance),
        "contributors_ai_agents": _contributors_summary(repo_with_summary),
        "risk_notice": relevance["risk"]["notice"],
        "risk_severity": relevance["risk"].get("severity"),
    }


def summarize_repos(repos: list[dict]) -> list[dict]:
    return [summarize_repo(repo) for repo in repos]


def _technical_summary(repo: dict) -> str:
    sentences = _candidate_sentences(_evidence_text(repo))
    selected = []
    for sentence in sentences:
        lowered = sentence.lower()
        if any(term in lowered for term in TECHNICAL_EVIDENCE_TERMS):
            selected.append(sentence)
        if len(selected) == 2:
            break
    if not selected:
        description = _clean_sentence(repo.get("description") or "")
        selected = [description] if description else []
    summary = " ".join(selected[:2]).strip()
    if not summary:
        return "README 证据不足，需人工确认。"
    return summary


def _lab_takeaway(repo: dict, relevance: dict) -> str:
    feature = _specific_feature(repo)
    workflow = _workflow_mapping(repo, relevance)
    evidence = _reproducible_evidence(repo)
    action = _recommended_action(repo, relevance)
    signal = _short_evidence_phrase(repo)
    takeaway = f"{feature} 对应 {workflow}；可复现依据是 {evidence}；证据线索：{signal}；建议：{action}。"
    return takeaway


def _specific_feature(repo: dict) -> str:
    technical = repo.get("technical_keyword") or "技术模块"
    fallback = repo.get("fallback_signals") or {}
    if fallback.get("examples"):
        return f"{technical} 的 examples 样例"
    if fallback.get("docs"):
        return f"{technical} 的 docs 说明"
    if fallback.get("manifests"):
        return f"{technical} 的 manifest/依赖结构"
    if "cli" in (repo.get("full_name", "") + " " + (repo.get("description") or "")).lower():
        return f"{technical} 的 CLI 入口"
    return f"{technical} 的可复用能力"


def _workflow_mapping(repo: dict, relevance: dict) -> str:
    scenario = repo.get("business_scenario_keyword") or "研发流程标准化"
    directions = "、".join(relevance.get("top_directions") or [])
    return f"{scenario}" + (f"（{directions}）" if directions else "")


def _reproducible_evidence(repo: dict) -> str:
    fallback = repo.get("fallback_signals") or {}
    evidence = []
    if "cli" in (repo.get("description") or "").lower() or "CLI" in repo.get("technical_keyword", ""):
        evidence.append("CLI")
    if _mentions_api(repo):
        evidence.append("API")
    if fallback.get("manifests"):
        evidence.append("manifest")
    if fallback.get("examples"):
        evidence.append("examples")
    if fallback.get("docs"):
        evidence.append("docs")
    if repo.get("ai_code_agents"):
        evidence.append("plugin/AI agent mention")
    if fallback.get("docker_files") or fallback.get("devcontainer"):
        evidence.append("Docker/local deployment")
    if fallback.get("tests") or fallback.get("ci"):
        evidence.append("tests/CI")
    if _mentions_sandbox(repo):
        evidence.append("sandbox")
    if _mentions_benchmark(repo):
        evidence.append("benchmark")
    return "、".join(dict.fromkeys(evidence).keys()) if evidence else "README/description 证据有限"


def _recommended_action(repo: dict, relevance: dict) -> str:
    if relevance["score"] >= 80 and (repo.get("confidence_score") or 0) >= 50:
        return "PoC"
    if relevance["score"] >= 55 or int(repo.get("rank") or 999) <= 2:
        return "观察"
    return "暂缓"


def _contributors_summary(repo: dict) -> dict:
    fallback = repo.get("fallback_signals") or {}
    partial = bool(fallback.get("contributors_partial", True))
    count = fallback.get("contributors_count")
    top = fallback.get("top_contributors") or []
    agents = repo.get("ai_code_agents") or []
    return {
        "human_contributor_count": count,
        "human_contributor_label": "未知 / API partial" if partial or count is None else str(count),
        "top_contributors": top,
        "human_display": _human_contributors_display(top, count, partial),
        "ai_code_agents": agents,
        "ai_agents_display": _ai_agents_display(agents),
    }


def _candidate_sentences(readme: str) -> list[str]:
    if not readme:
        return []
    cleaned = re.sub(r"```.*?```", " ", readme, flags=re.DOTALL)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    cleaned = re.sub(r"\|", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    parts = re.split(r"(?<=[.!?。！？])\s+", cleaned)
    return [_clean_sentence(part) for part in parts if 30 <= len(_clean_sentence(part)) <= 260][:40]


def _clean_sentence(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" -#*`>")[:240]


def _evidence_text(repo: dict) -> str:
    fallback = repo.get("fallback_signals") or {}
    parts = [
        repo.get("description") or "",
        repo.get("readme") or "",
        " ".join(fallback.get("docs_snippets") or []),
        " ".join(fallback.get("examples_snippets") or []),
    ]
    return "\n".join(part for part in parts if part)


def _short_evidence_phrase(repo: dict) -> str:
    summary = repo.get("technical_core_summary") or _technical_summary(repo)
    if summary == "README 证据不足，需人工确认。":
        return summary
    return _clean_sentence(summary)[:120]


def _human_contributors_display(top: list[dict], count: int | None, partial: bool) -> str:
    if partial or count is None:
        return "Top贡献者：未知 / API partial"
    names = [item.get("login") for item in top if item.get("login")]
    if names:
        return f"Top贡献者：{'、'.join(names[:3])}"
    return f"Top贡献者：{count}"


def _ai_agents_display(agents: list[str]) -> str:
    return "AI Agents：" + ("、".join(agents) if agents else "未提及")


def _mentions_api(repo: dict) -> bool:
    return "api" in _evidence_text(repo).lower()


def _mentions_sandbox(repo: dict) -> bool:
    return "sandbox" in _evidence_text(repo).lower()


def _mentions_benchmark(repo: dict) -> bool:
    text = _evidence_text(repo).lower()
    return "benchmark" in text or "evaluation" in text


def polish_evidence(text: str, config: dict | None = None) -> str:
    return text


def _polish_with_provider(text: str, repo: dict, config: dict) -> str:
    return text
