"""Final report intelligence layer for optional model-assisted wording."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

from scripts.llm_polish import call_openai_compatible
from scripts.radar_report import keyword_heat_ranking


ROOT = Path(__file__).resolve().parents[1]
MATRIX_SCHEMA_VERSION = "matrix_combined_v3.4"
RETRYABLE_LLM_ERRORS = {"http_504", "timeout", "request_error"}
MATRIX_LINE_LABELS = {
    "TECH": "technical_core_summary",
    "PRODUCT": "lab_takeaway",
    "PNG_TECH": "png_technical_line",
    "PNG_PRODUCT": "png_business_line",
}

DEFAULT_APPLY_TO = {
    "hero_summary": True,
    "matrix_fields": True,
    "trend_analysis": True,
}

DEFAULT_MATRIX_FIELDS = [
    "technical_core_summary",
    "lab_takeaway",
]

SENTENCE_ENDINGS = "\u3002\uff01\uff1f.!?"
TRAILING_PUNCTUATION = "\uff1b;\uff0c,\u3001"
ELLIPSIS = "\u2026"
QUOTE_CHARS = "\"'\u201c\u201d\u2018\u2019"
MATRIX_LABEL_PATTERN = r"^(技术|产品|场景|技术视角|产品视角|AI Lab参考意义)\s*[\uff1a:]\s*"


def polish_report_context(context: dict, llm_config: dict) -> dict:
    """Polish final report text after deterministic unique-matrix construction."""
    context = {**context}
    history_runs = context.pop("_history_runs", [])
    stats = _init_stats(llm_config)
    context["llm_polish_stats"] = _public_stats(stats)

    if not llm_config.get("enabled", False):
        print("[llm_polish] disabled")
        return context

    provider = (llm_config.get("provider") or "").strip().lower()
    model = _model_name(llm_config)
    print(f"[llm_polish] enabled provider={provider or 'unknown'} model={model or 'unknown'}")
    if provider != "openai_compatible":
        print("[llm_polish] fallback: unsupported_provider")
        return context

    cache = _load_cache(llm_config)
    stats["_history_runs"] = history_runs
    stats["_cache_dirty"] = False
    try:
        context["hero_summary"] = polish_hero_summary(context, llm_config, stats, cache)
        context["matrix_repos"] = polish_matrix_repos(context, llm_config, stats, cache)
        context["matrix_risky_repos"] = [
            repo
            for repo in context.get("matrix_repos") or []
            if str(repo.get("risk_notice") or "").strip() not in {"", "—", "-", "â€”"} or repo.get("risk_severity") in {"低", "中", "高"}
        ]
        context["trend_analysis"] = polish_trend_analysis(context, llm_config, stats, cache)
    finally:
        if stats.get("_cache_dirty"):
            _save_cache(llm_config, cache)
        context["llm_polish_stats"] = _public_stats(stats)
    return context


def polish_hero_summary(context: dict, llm_config: dict, stats: dict, cache: dict) -> str:
    if not _task_enabled(llm_config, "hero_summary"):
        return context.get("hero_summary", "")
    compact = {
        "top_matrix_repos": [
            {
                "full_name": repo.get("full_name"),
                "canonical_period_label": repo.get("canonical_period_label"),
                "technical_keyword": repo.get("technical_keyword"),
                "business_scenario_keyword": repo.get("business_scenario_keyword"),
                "matched_directions": repo.get("matched_directions") or [],
                "relevance_level_label": repo.get("relevance_level_label"),
                "confidence_level_label": repo.get("confidence_level_label"),
                "recommended_action": _recommended_action(repo),
            }
            for repo in (context.get("matrix_repos") or [])[:6]
        ],
        "top_keywords": (context.get("keyword_heat_ranking") or [])[:5],
        "direction_heatmap_summary": _compact_heatmap(context.get("direction_heatmap") or []),
        "risk_count": len(context.get("matrix_risky_repos") or []),
        "trend_stage": (context.get("trend_analysis") or {}).get("stage"),
        "deterministic_summary": context.get("hero_summary", ""),
    }
    messages = _messages(
        "hero_summary",
        "Output max 2 short Chinese sentences. Mention the summary of top matrix repositories and the strongest AI Lab signal. "
        "Do not mention raw numeric scores. Do not invent facts.",
        compact,
        llm_config,
    )
    print("[llm_polish] task=hero_summary calling model")
    result = _call_model("hero_summary", messages, llm_config, stats, cache)
    return result or context.get("hero_summary", "")


def polish_matrix_repos(context: dict, llm_config: dict, stats: dict, cache: dict) -> list[dict]:
    repos = [copy.deepcopy(repo) for repo in context.get("matrix_repos") or []]
    if not _task_enabled(llm_config, "matrix_fields"):
        return [_ensure_png_lines(repo) for repo in repos]
    cache_date = _matrix_cache_date(context, llm_config)
    seen: dict[str, dict] = {}
    total = len(repos)
    for index, repo in enumerate(repos, start=1):
        full_name = repo.get("full_name")
        if full_name in seen:
            repos[index - 1] = {**repo, **seen[full_name]}
            continue
        polished = _ensure_png_lines(repo)
        if not stats.get("_disabled_for_run") and stats["attempted"] < stats["_max_calls"]:
            print(f"[llm_polish] task=matrix_repo row={index}/{total} repo={full_name} calling model")
        polished = polish_matrix_repo(polished, llm_config, stats, cache, cache_date=cache_date)
        seen[full_name] = polished
        repos[index - 1] = polished
    return repos


def polish_unique_matrix_repo(repo: dict, llm_config: dict, stats: dict, cache: dict) -> dict:
    return polish_matrix_repo(_ensure_png_lines(copy.deepcopy(repo)), llm_config, stats, cache)


def polish_matrix_repo(repo: dict, llm_config: dict, stats: dict, cache: dict, cache_date: str | None = None) -> dict:
    fallback = _ensure_png_lines(copy.deepcopy(repo))
    payload = _matrix_repo_payload(fallback)
    rules = (
        "Background: this is an internal company GitHub technology radar report for AI Lab review. "
        "Output exactly 4 plain-text lines with labels TECH, PRODUCT, PNG_TECH, PNG_PRODUCT. "
        "No JSON, markdown, bullets, ellipsis, raw scores, slogans, or invented facts. "
        "TECH <=80 Chinese chars: technical positioning/framework/developer reference; no market or PoC. "
        "PRODUCT <=90 Chinese chars: business scenario/application/AI Lab overlap/reusable parts; avoid repeating TECH. "
        "PNG_TECH and PNG_PRODUCT 30-60 Chinese chars each: complete sentences for report cards, clean summary of TECH and PRODUCT."
    )
    messages = _messages("matrix_repo", rules, payload, llm_config)
    key = _matrix_cache_key(llm_config, fallback, cache_date or _matrix_cache_date({}, llm_config))
    if stats.get("_cache_enabled") and key in cache:
        stats["cached"] += 1
        print("[llm_polish] cache hit")
        cached = cache[key]
        if isinstance(cached, dict):
            return _apply_matrix_fields(fallback, _valid_matrix_fields(cached))

    if stats.get("_disabled_for_run"):
        return fallback
    if stats["attempted"] >= stats["_max_calls"]:
        stats["skipped_limit"] += 1
        print("[llm_polish] skipped: max_calls_per_run reached")
        return fallback

    result = _call_matrix_model_with_retry(messages, llm_config, stats)
    if not result.get("content"):
        _record_model_failure(stats, result.get("error") or "request_error")
        return fallback

    fields = _matrix_fields_from_content(result["content"])
    if not fields:
        result = _call_matrix_model_after_invalid_text(messages, llm_config, stats)
        if not result.get("content"):
            _record_model_failure(stats, result.get("error") or "request_error")
            return fallback
        fields = _matrix_fields_from_content(result["content"])
        if not fields:
            _record_model_failure(stats, "invalid_text")
            return fallback

    stats["succeeded"] += 1
    stats["_consecutive_failures"] = 0
    print("[llm_polish] success")
    if stats.get("_cache_enabled"):
        cache[key] = fields
        stats["_cache_dirty"] = True
    return _apply_matrix_fields(fallback, fields)


def _matrix_fields_from_content(content: str | None) -> dict:
    parsed = _parse_matrix_lines(content)
    if not parsed:
        return {}
    return _valid_matrix_fields(parsed)


def _call_matrix_model_with_retry(messages: list[dict[str, str]], llm_config: dict, stats: dict) -> dict[str, str | None]:
    result: dict[str, str | None] = {"content": None, "error": "request_error"}
    for attempt in range(2):
        if attempt == 1:
            print(f"[llm_polish] retry: {result.get('error') or 'request_error'}")
        stats["attempted"] += 1
        result = call_openai_compatible(messages, llm_config)
        if result.get("content"):
            return result
        if (result.get("error") or "request_error") not in RETRYABLE_LLM_ERRORS:
            return result
    return result


def _call_matrix_model_after_invalid_text(messages: list[dict[str, str]], llm_config: dict, stats: dict) -> dict[str, str | None]:
    if stats.get("_disabled_for_run"):
        return {"content": None, "error": "disabled"}
    if stats["attempted"] >= stats["_max_calls"]:
        stats["skipped_limit"] += 1
        print("[llm_polish] skipped: max_calls_per_run reached")
        return {"content": None, "error": "max_calls"}
    print("[llm_polish] retry: invalid_text")
    stats["attempted"] += 1
    return call_openai_compatible(messages, llm_config)


def polish_trend_analysis(context: dict, llm_config: dict, stats: dict, cache: dict) -> dict:
    trend = copy.deepcopy(context.get("trend_analysis") or {})
    if not _task_enabled(llm_config, "trend_analysis"):
        return trend
    history_runs = stats.get("_history_runs") or []
    min_days = int(llm_config.get("trend_min_history_days") or 6)
    if len(history_runs) < min_days:
        return trend

    if stats.get("_disabled_for_run"):
        print("[llm_polish] skipped: disabled for this run")
        return trend
    if stats["attempted"] >= stats["_max_calls"]:
        stats["skipped_limit"] += 1
        print("[llm_polish] skipped: max_calls_per_run reached")
        return trend

    signal = build_trend_signal(history_runs, context.get("all_repos") or [], context.get("matrix_repos") or [])
    stage = "weekly" if signal["history_days"] < 21 else "monthly"
    rules = (
        "Write cautious Chinese trend judgment. Output JSON only: {\"title\":\"...\",\"summary\":\"...\"}. "
        "title: 4-8 Chinese chars. summary: 3 short Chinese sentences, total <= 130 Chinese chars. "
        "summary must include 趋势判断. Mention evidence basis from input: repeated keywords, persistent repos, "
        "new high-relevance repos, or cross-period overlap. Say 适合继续观察 / 可进入 PoC 候选 / 需要更多样本, not prediction. "
        "Do not mention raw scores. Do not invent facts."
    )
    messages = _messages("trend_analysis", rules, signal, llm_config)
    print("[llm_polish] task=trend_analysis calling model")
    result = _call_model("trend_analysis", messages, llm_config, stats, cache)
    if result:
        parsed = _parse_json_object(result)
        if parsed and parsed.get("summary"):
            trend["stage"] = stage
            trend["title"] = str(parsed.get("title") or ("周度动量" if stage == "weekly" else "月度趋势"))[:12]
            trend["summary"] = _compact_trend_summary(str(parsed["summary"]))
        else:
            print("[llm_polish] fallback: invalid_json")
    return trend


def build_trend_signal(history_runs: list[dict], all_repos: list[dict], matrix_repos: list[dict] | None = None) -> dict:
    current_keywords = [row["keyword"] for row in keyword_heat_ranking(all_repos, limit=5)]
    historical_keyword_heat: Counter[str] = Counter()
    historical_repos: set[str] = set()
    current_repos = {repo.get("full_name") for repo in all_repos if repo.get("full_name")}
    current_high = {
        repo.get("full_name")
        for repo in all_repos
        if repo.get("full_name") and (repo.get("relevance_score") or 0) >= 80
    }
    for run in history_runs:
        for row in run.get("keyword_heat_ranking") or []:
            if row.get("keyword"):
                historical_keyword_heat[row["keyword"]] += int(row.get("heat") or 0)
        for repo in run.get("repos") or []:
            if repo.get("full_name"):
                historical_repos.add(repo["full_name"])

    historical_top = [keyword for keyword, _ in historical_keyword_heat.most_common(5)]
    rising = [keyword for keyword in current_keywords if historical_keyword_heat.get(keyword, 0) == 0][:3]
    cooling = [keyword for keyword in historical_top if keyword not in current_keywords][:3]
    direction_counts: Counter[str] = Counter()
    periods_by_repo: dict[str, set[str]] = defaultdict(set)
    for repo in all_repos:
        for direction in repo.get("matched_directions") or []:
            direction_counts[direction] += 1
        for period in repo.get("periods") or [repo.get("period")]:
            if repo.get("full_name") and period:
                periods_by_repo[repo["full_name"]].add(period)

    return {
        "history_days": len(history_runs) + 1,
        "current_top_keywords": current_keywords[:5],
        "historical_top_keywords": historical_top,
        "rising_keywords": rising,
        "cooling_keywords": cooling,
        "persistent_repos": sorted(current_repos & historical_repos)[:5],
        "new_high_relevance_repos": sorted(current_high - historical_repos)[:5],
        "cross_period_repos": [
            full_name
            for full_name, periods in sorted(periods_by_repo.items())
            if len(periods) >= 2
        ][:5],
        "direction_counts": [{"direction": key, "count": value} for key, value in direction_counts.most_common(5)],
        "top_matrix_repos": [
            {
                "full_name": repo.get("full_name"),
                "technical_keyword": repo.get("technical_keyword"),
                "trend_label": repo.get("trend_label"),
            }
            for repo in (matrix_repos or [])[:5]
        ],
    }


def _call_model(task: str, messages: list[dict[str, str]], llm_config: dict, stats: dict, cache: dict) -> str | None:
    key = _cache_key(llm_config, task, messages)
    if stats.get("_cache_enabled") and key in cache:
        stats["cached"] += 1
        print("[llm_polish] cache hit")
        return cache[key]
    if stats.get("_disabled_for_run"):
        return None
    if stats["attempted"] >= stats["_max_calls"]:
        stats["skipped_limit"] += 1
        print("[llm_polish] skipped: max_calls_per_run reached")
        return None

    stats["attempted"] += 1
    result = call_openai_compatible(messages, llm_config)
    if result.get("content"):
        stats["succeeded"] += 1
        stats["_consecutive_failures"] = 0
        print("[llm_polish] success")
        if stats.get("_cache_enabled"):
            cache[key] = result["content"]
            stats["_cache_dirty"] = True
        return result["content"]

    _record_model_failure(stats, result.get("error") or "request_error")
    return None


def _record_model_failure(stats: dict, reason: str) -> None:
    stats["failed"] += 1
    stats["_consecutive_failures"] += 1
    print(f"[llm_polish] fallback: {reason}")
    if stats["_consecutive_failures"] >= stats["_max_consecutive_failures"]:
        stats["_disabled_for_run"] = True
        print("[llm_polish] disabled for this run: too many consecutive failures")


def _messages(task: str, rules: str, payload: dict, llm_config: dict) -> list[dict[str, str]]:
    evidence = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    evidence = evidence[: int(llm_config.get("max_input_chars") or 400)]
    preserve_terms = ", ".join(str(term) for term in llm_config.get("preserve_terms") or [])
    system = (
        "Use only provided evidence. Do not invent facts. Keep useful English technical terms."
    )
    user = (
        f"Task: {task}\n"
        f"Preserve terms: {preserve_terms}\n"
        f"Rules: {rules}\n"
        f"Context: {evidence}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _matrix_repo_payload(repo: dict) -> dict:
    canonical_period = repo.get("canonical_period") or repo.get("period")
    ranks_by_period = repo.get("ranks_by_period") or {}
    return {
        "repo_meta": {
            "full_name": repo.get("full_name"),
            "description": repo.get("description"),
            "canonical_period": canonical_period,
            "rank": ranks_by_period.get(canonical_period) or repo.get("rank") or repo.get("best_rank"),
            "stars": repo.get("stargazers_count"),
            "forks": repo.get("forks_count"),
            "open_issues": repo.get("open_issues_count"),
            "topics": (repo.get("topics") or [])[:8],
            "relevance_level": repo.get("relevance_level_label"),
            "confidence_level": repo.get("confidence_level_label"),
        },
        "deterministic_draft": {
            "technical_core_summary": str(repo.get("technical_core_summary") or "")[:220],
            "lab_takeaway": str(repo.get("lab_takeaway") or "")[:260],
        },
        "classified_signals": {
            "technical_keyword": repo.get("technical_keyword"),
            "business_scenario_keyword": repo.get("business_scenario_keyword"),
            "matched_directions": (repo.get("matched_directions") or [])[:4],
            "recommended_action": _recommended_action(repo),
        },
        "ai_lab_focus": (repo.get("ai_lab_focus") or [])[:8],
        "evidence": {
            "risk_notice": repo.get("risk_notice"),
            "api_errors": [
                {"scope": error.get("scope"), "status": error.get("status")}
                for error in (repo.get("api_errors") or [])[:3]
                if isinstance(error, dict)
            ],
        },
    }


def _parse_matrix_lines(content: str | None) -> dict | None:
    text = str(content or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
    else:
        lines = text.splitlines()

    parsed = {}
    for line in lines:
        match = re.match(r"^\s*(TECH|PRODUCT|PNG_TECH|PNG_PRODUCT)\s*[:\uff1a]\s*(.+?)\s*$", line)
        if not match:
            continue
        parsed[MATRIX_LINE_LABELS[match.group(1)]] = match.group(2).strip()
    return parsed or None


def _valid_matrix_fields(value: dict) -> dict:
    if not isinstance(value, dict):
        return {}
    fields = {}
    technical = _clean_matrix_report_text(value.get("technical_core_summary"), limit=150)
    takeaway = _clean_matrix_report_text(value.get("lab_takeaway"), limit=160)
    png_technical = _clean_matrix_png_text(value.get("png_technical_line"))
    png_business = _clean_matrix_png_text(value.get("png_business_line"))
    if technical:
        fields["technical_core_summary"] = technical
    if takeaway:
        fields["lab_takeaway"] = takeaway
    if png_technical:
        fields["png_technical_line"] = png_technical
    if png_business:
        fields["png_business_line"] = png_business
    return fields


def _clean_matrix_report_text(content: str | None, limit: int) -> str | None:
    text = _clean_matrix_text_base(content)
    if not text:
        return None
    sentences = [part.strip() for part in re.split(r"(?<=[ã€‚ï¼ï¼Ÿ.!?])", text) if part.strip()]
    candidate = "".join(sentences[:2]) if sentences else text
    candidate = candidate.strip().rstrip("ï¼›;ï¼Œ,ã€")
    if not candidate:
        return None
    if candidate[-1] not in "ã€‚ï¼ï¼Ÿ.!?":
        candidate += "ã€‚"
    if len(candidate) > limit or "â€¦" in candidate:
        return None
    return candidate


def _clean_matrix_png_text(content: str | None) -> str | None:
    text = _clean_matrix_text_base(content)
    if not text:
        return None
    sentences = [part.strip() for part in re.split(r"(?<=[ã€‚ï¼ï¼Ÿ.!?])", text) if part.strip()]
    candidate = sentences[0] if sentences else text
    candidate = candidate.strip().rstrip("ï¼›;ï¼Œ,ã€")
    if not candidate:
        return None
    if candidate[-1] not in "ã€‚ï¼ï¼Ÿ.!?":
        candidate += "ã€‚"
    if len(candidate) < 24 or len(candidate) > 65 or "â€¦" in candidate:
        return None
    return candidate


def _clean_matrix_text_base(content: str | None) -> str | None:
    text = str(content or "").strip()
    if not text:
        return None
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"^\s*[-*]\s+", "", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text)
    text = text.strip().strip("\"'â€œâ€â€˜â€™")
    text = re.sub(r"^(æŠ€æœ¯|äº§å“|åœºæ™¯|æŠ€æœ¯è§†è§’|äº§å“è§†è§’|AI Labå‚è€ƒæ„ä¹‰)\s*[ï¼š:]\s*", "", text)
    text = " ".join(text.split()).replace("â€¦", "")
    return text or None


def _clean_matrix_plain_text(content: str | None) -> str | None:
    text = str(content or "").strip()
    if not text:
        return None
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"^\s*[-*]\s+", "", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text)
    text = text.strip().strip("\"'“”‘’")
    text = re.sub(r"^(技术|产品|场景|技术视角|产品视角|AI Lab参考意义)\s*[：:]\s*", "", text)
    text = " ".join(text.split()).replace("…", "")
    if not text:
        return None
    sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])", text) if part.strip()]
    candidate = sentences[0] if sentences else text
    candidate = candidate.strip().rstrip("；;，,、")
    if not candidate:
        return None
    if candidate[-1] not in "。！？.!?":
        candidate += "。"
    if len(candidate) > 70 or "…" in candidate:
        return None
    return candidate


def _clean_matrix_report_text(content: str | None, limit: int) -> str | None:
    text = _clean_matrix_text_base(content)
    if not text:
        return None
    sentences = [part.strip() for part in re.split(rf"(?<=[{re.escape(SENTENCE_ENDINGS)}])", text) if part.strip()]
    candidate = "".join(sentences[:2]) if sentences else text
    candidate = candidate.strip().rstrip(TRAILING_PUNCTUATION)
    if not candidate:
        return None
    if candidate[-1] not in SENTENCE_ENDINGS:
        candidate += "\u3002"
    if len(candidate) > limit or ELLIPSIS in candidate:
        return None
    return candidate


def _clean_matrix_png_text(content: str | None) -> str | None:
    text = _clean_matrix_text_base(content)
    if not text:
        return None
    sentences = [part.strip() for part in re.split(rf"(?<=[{re.escape(SENTENCE_ENDINGS)}])", text) if part.strip()]
    candidate = sentences[0] if sentences else text
    candidate = candidate.strip().rstrip(TRAILING_PUNCTUATION)
    if not candidate:
        return None
    if candidate[-1] not in SENTENCE_ENDINGS:
        candidate += "\u3002"
    if len(candidate) < 24 or len(candidate) > 65 or ELLIPSIS in candidate:
        return None
    return candidate


def _clean_matrix_text_base(content: str | None) -> str | None:
    text = str(content or "").strip()
    if not text:
        return None
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"^\s*[-*]\s+", "", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text)
    text = text.strip().strip(QUOTE_CHARS)
    text = re.sub(MATRIX_LABEL_PATTERN, "", text)
    text = " ".join(text.split()).replace(ELLIPSIS, "")
    return text or None


def _apply_matrix_fields(repo: dict, fields: dict) -> dict:
    merged = {**repo, **fields}
    return merged


def _parse_json_object(content: str | None) -> dict | None:
    text = str(content or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _compact_trend_summary(value: str) -> str:
    text = " ".join(str(value or "").split()).replace("…", "")
    sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])", text) if part.strip()]
    summary = "".join(sentences[:3]) if sentences else text
    if "趋势判断" not in summary:
        summary = "趋势判断：" + summary
    if len(summary) <= 130:
        return summary
    fallback = sentences[0] if sentences else "趋势判断：历史信号仍需更多样本验证，建议继续观察。"
    if "趋势判断" not in fallback:
        fallback = "趋势判断：" + fallback
    return fallback[:130]


def _ensure_png_lines(repo: dict) -> dict:
    repo = {**repo}
    repo["png_technical_line"] = repo.get("png_technical_line") or _first_sentence(repo.get("technical_core_summary") or "")
    repo["png_business_line"] = repo.get("png_business_line") or _first_sentence(repo.get("lab_takeaway") or "")
    return repo


def _first_sentence(value: str, limit: int = 90) -> str:
    value = " ".join(str(value or "").split())
    if not value:
        return "证据不足，需人工复核。"
    for marker in ["。", "！", "？", ".", "!", "?"]:
        if marker in value:
            value = value.split(marker, 1)[0] + marker
            break
    return value[:limit]


def _compact_heatmap(rows: list[dict]) -> list[dict]:
    return [
        {
            "direction": row.get("direction"),
            "total": sum(int(cell.get("count") or 0) for cell in row.get("cells") or []),
        }
        for row in rows[:8]
    ]


def _reproducible_signals(repo: dict, fallback: dict) -> list[str]:
    text = " ".join([repo.get("description") or "", repo.get("technical_keyword") or "", repo.get("technical_core_summary") or ""]).lower()
    signals = []
    if "cli" in text:
        signals.append("CLI")
    if "api" in text:
        signals.append("API")
    if fallback.get("docs"):
        signals.append("docs")
    if fallback.get("examples"):
        signals.append("examples")
    if fallback.get("docker_files") or fallback.get("devcontainer"):
        signals.append("Docker/local deployment")
    if "sandbox" in text:
        signals.append("sandbox")
    if fallback.get("tests"):
        signals.append("tests")
    if fallback.get("ci"):
        signals.append("CI")
    if fallback.get("manifests"):
        signals.append("manifest/plugin format")
    return list(dict.fromkeys(signals))


def _compact_fallback_files(fallback: dict) -> list[str]:
    files: list[str] = []
    for key in ["docs", "examples", "tests", "ci", "docker_files", "root_files", "root_dirs"]:
        value = fallback.get(key)
        if isinstance(value, list):
            files.extend(str(item) for item in value[:4] if item)
        elif value:
            files.append(str(value))
    manifests = fallback.get("manifests")
    if isinstance(manifests, dict):
        files.extend(str(key) for key in list(manifests.keys())[:4])
    elif isinstance(manifests, list):
        files.extend(str(item) for item in manifests[:4] if item)
    return list(dict.fromkeys(files))[:12]


def _recommended_action(repo: dict) -> str:
    if (repo.get("relevance_score") or 0) >= 80 and (repo.get("confidence_score") or 0) >= 50:
        return "PoC"
    if (repo.get("relevance_score") or 0) >= 55 or int(repo.get("best_rank") or repo.get("rank") or 999) <= 2:
        return "观察"
    return "暂缓"


def _task_enabled(llm_config: dict, task: str) -> bool:
    apply_to = {**DEFAULT_APPLY_TO, **(llm_config.get("apply_to") or {})}
    return bool(apply_to.get(task, True))


def _init_stats(llm_config: dict) -> dict:
    return {
        "enabled": bool(llm_config.get("enabled", False)),
        "provider": llm_config.get("provider") or "",
        "model": _model_name(llm_config),
        "attempted": 0,
        "succeeded": 0,
        "failed": 0,
        "cached": 0,
        "skipped_limit": 0,
        "tasks_enabled": {**DEFAULT_APPLY_TO, **(llm_config.get("apply_to") or {})},
        "fields_enabled": DEFAULT_MATRIX_FIELDS,
        "_max_calls": int(llm_config.get("max_calls_per_run") or 26),
        "_max_consecutive_failures": int(llm_config.get("max_consecutive_failures") or 2),
        "_consecutive_failures": 0,
        "_disabled_for_run": False,
        "_cache_enabled": bool(llm_config.get("cache_enabled", True)),
    }


def _public_stats(stats: dict) -> dict:
    return {key: value for key, value in stats.items() if not key.startswith("_")}


def _model_name(llm_config: dict) -> str:
    model_env = llm_config.get("model_env") or "RADAR_LLM_MODEL"
    return (os.getenv(model_env) or "").strip() or str(llm_config.get("model") or "").strip()


def _cache_key(llm_config: dict, task: str, messages: list[dict[str, str]]) -> str:
    digest = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    payload = {
        "model": _model_name(llm_config),
        "task": task,
        "input_hash": digest,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _matrix_cache_key(llm_config: dict, repo: dict, cache_date: str) -> str:
    key_payload = {
        "task": "matrix_repo",
        "output_schema_version": MATRIX_SCHEMA_VERSION,
        "model": _model_name(llm_config),
        "date": cache_date,
        "full_name": str(repo.get("full_name") or ""),
    }
    return hashlib.sha256(json.dumps(key_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _matrix_cache_date(context: dict, llm_config: dict) -> str:
    configured = str(llm_config.get("cache_date") or "").strip()
    if configured:
        return configured[:10]
    generated_at = str(context.get("generated_at") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", generated_at):
        return generated_at[:10]
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def _load_cache(llm_config: dict) -> dict:
    if not llm_config.get("cache_enabled", True):
        return {}
    path = _cache_path(llm_config)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("[llm_polish] fallback: corrupted_cache_ignored")
        return {}
    return data if isinstance(data, dict) else {}


def _save_cache(llm_config: dict, cache: dict) -> None:
    if not llm_config.get("cache_enabled", True):
        return
    path = _cache_path(llm_config)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        print("[llm_polish] fallback: cache_write_failed")


def _cache_path(llm_config: dict) -> Path:
    path = Path(llm_config.get("cache_path") or "data/cache/llm_polish_cache.json")
    return path if path.is_absolute() else ROOT / path
