"""Score repository relevance for AI Lab executive radar."""

from __future__ import annotations

from math import log10


AI_LAB_DIRECTIONS: dict[str, list[str]] = {
    "Agent 训练框架": [
        "agent framework", "multi-agent", "autonomous agent", "self-directed agent",
        "agentic workflow", "tool use", "tool calling", "trajectory",
        "agent evaluation", "agent benchmark", "agent runtime",
        "agent memory", "mcp", "planning agent", "task decomposition",
        "自主 agent",
    ],
    "Skills / Plugin 治理": [
        "skill", "skills", "skill pack", "plugin", "plugin directory",
        "registry", "marketplace", "claude plugin", "codex skill",
        "mcp server", "tool registry", "extension", "connector",
    ],
    "代码库知识图谱": [
        "code graph", "codebase graph", "call graph", "symbol relationship",
        "dependency graph", "repo map", "static analysis", "semantic index",
        "code index", "code search", "repository map", "ast",
    ],
    "企业知识库 / RAG": [
        "rag", "retrieval", "knowledge base", "embedding", "vector search",
        "hybrid search", "document index", "semantic search", "knowledge graph",
        "enterprise search", "context retrieval",
    ],
    "数据安全 / 私有化": [
        "local-first", "self-hosted", "on-prem", "private", "privacy",
        "permission", "sandbox", "agent sandbox", "isolation", "isolated execution",
        "container isolation", "secure connector", "data isolation",
        "data residency", "secure runtime", "access control", "隔离技术",
    ],
    "资源池 / 工具调度": [
        "worker", "scheduler", "queue", "orchestration", "runtime pool",
        "resource pool", "managed resources", "hosted resources",
        "托管资源", "gpu", "cluster", "deployment", "kubernetes", "docker",
        "container", "containerized", "devcontainer", "一体化容器",
        "tool scheduling", "job runner", "task runner",
    ],
    "需求-测试-上线自动化": [
        "requirements", "spec generation", "test generation", "ci", "release",
        "deployment", "code review", "workflow automation", "pull request",
        "software lifecycle", "ai development platform", "AI 研发平台可持续化",
        "platform sustainability", "observability", "evaluation pipeline",
        "devops", "continuous delivery",
    ],
}

RISK_PATTERNS: dict[str, tuple[str, str]] = {
    "ddos": ("高", "DDoS 攻击相关"),
    "credential stuffing": ("高", "凭证撞库相关"),
    "password cracking": ("高", "密码破解相关"),
    "password attack": ("高", "密码攻击相关"),
    "captcha bypass": ("高", "验证码绕过相关"),
    "anti-detect browser": ("中", "反检测浏览器相关"),
    "antidetect browser": ("中", "反检测浏览器相关"),
    "phishing kit": ("高", "钓鱼工具包相关"),
    "malware": ("高", "恶意软件相关"),
    "botnet": ("高", "僵尸网络相关"),
    "exploit kit": ("高", "漏洞利用工具包相关"),
    "osint": ("低", "OSINT 信息收集相关，需限定合规用途"),
}

CONTEXTUAL_KEYWORDS: dict[str, list[str]] = {
    "workflow automation": [
        "requirements", "spec generation", "test generation", "ci", "release",
        "pull request", "software lifecycle", "ai development platform",
        "evaluation pipeline", "devops", "continuous delivery",
    ],
}


def score_relevance(repo: dict) -> dict:
    text = _repo_text(repo)
    direction_scores = {direction: _semantic_score(text, keywords) for direction, keywords in AI_LAB_DIRECTIONS.items()}
    ranked = [(direction, score) for direction, score in sorted(direction_scores.items(), key=lambda item: item[1], reverse=True) if score > 0]
    top_directions = [direction for direction, _ in ranked[:3]]
    semantic_match = ranked[0][1] if ranked else 0
    direction_match = min(25, sum(score for _, score in ranked[:2]) // 2)
    engineering_reusability = _engineering_reusability(repo)
    trend_heat = _trend_heat(repo)
    confidence_component = round((repo.get("confidence_score") or 0) * 0.15)
    risk = detect_risk(repo)
    total = max(
        0,
        min(
            100,
            semantic_match
            + direction_match
            + engineering_reusability
            + trend_heat
            + confidence_component
            - risk["penalty"],
        ),
    )
    return {
        "score": total,
        "level": _level(total),
        "level_label": relevance_level_label(total),
        "direction_scores": direction_scores,
        "top_directions": top_directions,
        "focus_matches": top_directions,
        "components": {
            "semantic_match": semantic_match,
            "direction_match": direction_match,
            "engineering_reusability": engineering_reusability,
            "trend_heat": trend_heat,
            "confidence": confidence_component,
            "risk_penalty": risk["penalty"],
        },
        "risk": risk,
    }


def relevance_level_label(score: int) -> str:
    if score >= 80:
        return "高相关"
    if score >= 55:
        return "可观察"
    return "低相关"


def confidence_level_label(score: int) -> str:
    if score >= 80:
        return "证据充分"
    if score >= 50:
        return "证据一般"
    return "证据不足"


def detect_risk(repo: dict) -> dict:
    text = _repo_text(repo)
    hits = []
    severity_rank = {"低": 1, "中": 2, "高": 3}
    max_severity = "低"
    for pattern, (severity, label) in RISK_PATTERNS.items():
        if pattern in text:
            hits.append({"keyword": pattern, "severity": severity, "label": label})
            if severity_rank[severity] > severity_rank[max_severity]:
                max_severity = severity
    if not hits:
        return {"keywords": [], "severity": None, "penalty": 0, "notice": "—", "has_alert": False}
    penalty = {"低": 6, "中": 14, "高": 28}[max_severity]
    return {
        "keywords": [hit["keyword"] for hit in hits],
        "severity": max_severity,
        "penalty": penalty,
        "notice": "；".join(hit["label"] for hit in hits[:3]),
        "has_alert": True,
    }


def _semantic_score(text: str, keywords: list[str]) -> int:
    hits = 0
    for keyword in keywords:
        lowered = keyword.lower()
        if lowered not in text:
            continue
        context = CONTEXTUAL_KEYWORDS.get(lowered)
        if context and not any(term.lower() in text for term in context):
            continue
        hits += 1
    return 0 if hits == 0 else min(30, 10 + hits * 5)


def _engineering_reusability(repo: dict) -> int:
    fallback = repo.get("fallback_signals") or {}
    score = 0
    if fallback.get("manifests"):
        score += 5
    if fallback.get("examples"):
        score += 4
    if fallback.get("docs"):
        score += 4
    if fallback.get("tests"):
        score += 3
    if fallback.get("ci"):
        score += 2
    if fallback.get("root_files") or fallback.get("root_dirs"):
        score += 2
    return min(score, 20)


def _trend_heat(repo: dict) -> int:
    rank = int(repo.get("rank") or 10)
    rank_score = max(0, 10 - rank)
    stars = int(repo.get("stargazers_count") or 0)
    star_score = min(5, int(log10(stars + 1))) if stars else 0
    period_bonus = {"daily": 5, "weekly": 3, "monthly": 2}.get(repo.get("period"), 0)
    return min(15, rank_score + star_score + period_bonus)


def _repo_text(repo: dict) -> str:
    fallback = repo.get("fallback_signals") or {}
    parts = [
        repo.get("full_name", ""),
        repo.get("description", ""),
        " ".join(repo.get("topics") or []),
        (repo.get("readme") or "")[:5000],
        " ".join(fallback.get("root_files") or []),
        " ".join(fallback.get("root_dirs") or []),
        " ".join(fallback.get("docs") or []),
        " ".join(fallback.get("examples") or []),
        " ".join((fallback.get("manifests") or {}).values())[:3000],
        repo.get("technical_keyword", ""),
        repo.get("business_scenario_keyword", ""),
        " ".join(repo.get("technical_keywords") or []),
        " ".join(repo.get("business_scenario_keywords") or []),
    ]
    return " ".join(str(part) for part in parts if part).lower()


def _level(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 55:
        return "medium"
    return "low"
