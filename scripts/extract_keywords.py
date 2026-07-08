"""Extract executive radar keywords from repository evidence."""

from __future__ import annotations

import re
from collections import Counter


TECHNICAL_TAXONOMY: dict[str, list[str]] = {
    "Codebase Knowledge Graph": ["code graph", "codegraph", "knowledge graph", "dependency graph", "call graph", "repo map", "codebase map"],
    "Agent Memory": ["agent memory", "memory", "persistent memory", "episodic", "semantic memory", "context store"],
    "Skill Pack": ["skill pack", "skills", "skill", "prompt pack", "codex skill", "claude skill"],
    "Plugin Directory": ["plugin directory", "plugin", "plugins", "extension marketplace", "registry"],
    "Agent-Native CLI": ["cli", "command line", "terminal", "agent cli", "shell"],
    "Coding Agent Runtime": ["coding agent", "code agent", "claude code", "codex", "cursor", "copilot", "opencode", "runtime"],
    "Workflow Skill Methodology": ["workflow", "methodology", "standard operating", "sop", "playbook", "process"],
    "Local-First AI App": ["local-first", "local first", "desktop", "offline", "on-device", "local model"],
    "Domain Agent Template": ["template", "agent template", "vertical agent", "domain agent", "industry"],
    "Browser Automation": ["browser automation", "browser", "playwright", "selenium", "web automation"],
    "Developer Runtime": ["runtime", "bun", "node", "package manager", "developer runtime", "build tool"],
    "Type Checker/LSP": ["type checker", "lsp", "language server", "static analysis", "type inference"],
    "Security/OSINT Tool": ["osint", "threat intelligence", "security scanner", "vulnerability", "forensics"],
    "Content Automation Pipeline": ["content pipeline", "content automation", "publishing", "newsletter", "video", "generation pipeline"],
}

BUSINESS_SCENARIO_TAXONOMY: dict[str, list[str]] = {
    "内部代码库理解": ["code graph", "codebase", "repository", "repo map", "call graph", "dependency"],
    "Agent 持久记忆": ["agent memory", "memory", "persistent", "context", "recall"],
    "研发流程标准化": ["workflow", "sop", "playbook", "methodology", "standard", "engineering process"],
    "技能市场治理": ["skill", "plugin", "marketplace", "registry", "directory", "governance"],
    "需求-测试-上线自动化": ["requirements", "spec", "test", "testing", "ci", "deploy", "release"],
    "企业知识库增强": ["rag", "retrieval", "knowledge", "vector", "search", "embedding"],
    "私有化 AI 助手": ["local-first", "private", "self-hosted", "offline", "desktop", "on-prem"],
    "金融行业方案模板": ["finance", "financial", "trading", "quant", "banking", "payment"],
    "工具调用编排": ["tool use", "mcp", "function calling", "orchestration", "workflow", "api"],
    "浏览器自动化风险评估": ["browser automation", "captcha", "anti-detect", "selenium", "playwright"],
    "内容生产自动化": ["content", "publishing", "video", "newsletter", "copywriting", "media"],
    "安全合规观察": ["security", "privacy", "compliance", "auth", "permission", "vulnerability"],
}

AI_CODE_AGENTS = [
    "Claude Code",
    "Codex",
    "Cursor",
    "Copilot",
    "OpenCode",
    "OpenClaw",
    "MCP",
    "Hermes",
]


def extract_keywords(repo: dict) -> dict:
    technical_text = _technical_text(repo)
    business_text = _business_text(repo)
    technical_scores = _taxonomy_scores(technical_text, TECHNICAL_TAXONOMY)
    business_scores = _taxonomy_scores(business_text, BUSINESS_SCENARIO_TAXONOMY)
    technical_keyword = _best_keyword(technical_scores) or _fallback_keyword(repo, technical_text) or "Developer Runtime"
    business_scenario_keyword = _best_keyword(business_scores) or "研发流程标准化"

    return {
        "technical_keyword": technical_keyword,
        "business_scenario_keyword": business_scenario_keyword,
        "technical_keywords": _top_keywords(technical_scores, limit=5),
        "business_scenario_keywords": _top_keywords(business_scores, limit=5),
        "ai_code_agents": detect_ai_code_agents(repo),
    }


def detect_ai_code_agents(repo: dict) -> list[str]:
    text = _joined_text(
        [
            repo.get("full_name", ""),
            repo.get("description", ""),
            " ".join(repo.get("topics") or []),
            (repo.get("readme") or "")[:4000],
        ]
    ).lower()
    return [agent for agent in AI_CODE_AGENTS if agent.lower() in text]


def extract_readme_headings(readme: str | None) -> list[str]:
    if not readme:
        return []
    headings = []
    for line in readme.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            headings.append(stripped.lstrip("#").strip())
    return headings[:20]


def _technical_text(repo: dict) -> str:
    fallback = repo.get("fallback_signals") or {}
    return _joined_text(
        [
            repo.get("full_name", ""),
            repo.get("description", ""),
            " ".join(repo.get("topics") or []),
            " ".join(extract_readme_headings(repo.get("readme"))),
            (repo.get("readme") or "")[:1500],
            " ".join((fallback.get("manifests") or {}).values())[:2500],
            " ".join(fallback.get("root_dirs") or []),
            " ".join(fallback.get("root_files") or []),
        ]
    )


def _business_text(repo: dict) -> str:
    readme = repo.get("readme") or ""
    return _joined_text(
        [
            repo.get("description", ""),
            " ".join(repo.get("topics") or []),
            _extract_usage_sections(readme),
            (readme or "")[:1500],
        ]
    )


def _extract_usage_sections(readme: str) -> str:
    if not readme:
        return ""
    lines = readme.splitlines()
    selected: list[str] = []
    capture = False
    for line in lines:
        normalized = line.strip().lower()
        if normalized.startswith("#"):
            capture = any(word in normalized for word in ["usage", "feature", "example", "quickstart", "use case"])
        if capture:
            selected.append(line)
        if len(" ".join(selected)) > 2000:
            break
    return "\n".join(selected)


def _taxonomy_scores(text: str, taxonomy: dict[str, list[str]]) -> dict[str, int]:
    lowered = text.lower()
    scores: dict[str, int] = {}
    for label, keywords in taxonomy.items():
        score = 0
        for keyword in keywords:
            if keyword.lower() in lowered:
                score += 1
        if score:
            scores[label] = score
    return scores


def _best_keyword(scores: dict[str, int]) -> str | None:
    if not scores:
        return None
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[0][0]


def _top_keywords(scores: dict[str, int], limit: int) -> list[str]:
    return [label for label, _ in sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def _fallback_keyword(repo: dict, text: str) -> str | None:
    topics = repo.get("topics") or []
    if topics:
        return topics[0]
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", text.lower())
    ignore = {"the", "and", "for", "with", "this", "that", "from", "your", "github", "readme"}
    candidates = [word for word in words if word not in ignore]
    return Counter(candidates).most_common(1)[0][0] if candidates else None


def _joined_text(parts: list[str]) -> str:
    return " ".join(str(part) for part in parts if part)
