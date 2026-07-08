"""Assemble executive AI Lab daily radar context."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timedelta, timezone


PERIOD_ORDER = {"daily": 0, "weekly": 1, "monthly": 2}

PERIOD_LABELS = {
    "daily": "今日",
    "weekly": "周度",
    "monthly": "月度",
}


def dedupe_trending_repos(groups: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], list[dict]]:
    """Keep period lists intact while creating one canonical row per repo."""
    appearances: dict[str, list[dict]] = defaultdict(list)
    annotated_groups: dict[str, list[dict]] = {}

    for period, repos in groups.items():
        annotated_groups[period] = []
        for repo in repos:
            row = {**repo, "period": period}
            appearances[row["full_name"]].append(row)
            annotated_groups[period].append(row)

    metadata_by_repo: dict[str, dict] = {}
    unique_repos = []
    for full_name, rows in appearances.items():
        periods = _ordered_periods({row.get("period") for row in rows if row.get("period")})
        ranks_by_period = {
            period: min(int(row.get("rank") or 999) for row in rows if row.get("period") == period)
            for period in periods
        }
        canonical_period = periods[0]
        canonical_row = sorted(
            [row for row in rows if row.get("period") == canonical_period],
            key=lambda row: int(row.get("rank") or 999),
        )[0]
        metadata = {
            "periods": periods,
            "canonical_period": canonical_period,
            "canonical_period_label": PERIOD_LABELS.get(canonical_period, canonical_period),
            "ranks_by_period": ranks_by_period,
            "best_rank": min(ranks_by_period.values() or [int(canonical_row.get("rank") or 999)]),
        }
        metadata_by_repo[full_name] = metadata
        unique_repos.append({**canonical_row, **metadata, "period": canonical_period, "rank": ranks_by_period[canonical_period]})

    for period, repos in annotated_groups.items():
        annotated_groups[period] = [{**repo, **metadata_by_repo[repo["full_name"]]} for repo in repos]

    return annotated_groups, sorted(
        unique_repos,
        key=lambda repo: (PERIOD_ORDER.get(repo.get("canonical_period"), 99), int(repo.get("best_rank") or 999), repo["full_name"]),
    )


def build_report_context(groups: dict[str, list[dict]], generated_at: str, history_runs: list[dict]) -> dict:
    all_period_rows = [repo for repos in groups.values() for repo in repos]
    all_repos = build_unique_repos(groups)
    matrix_repos = build_unique_matrix_repos(groups)
    keyword_heat = keyword_heat_ranking(all_repos)
    return {
        "generated_at": generated_at,
        "period_labels": PERIOD_LABELS,
        "groups": groups,
        "all_period_rows": all_period_rows,
        "all_repos": all_repos,
        "matrix_repos": matrix_repos,
        "matrix_risky_repos": matrix_risky_repos(matrix_repos),
        "kpis": kpis(all_repos, matrix_repos),
        "hero_summary": hero_summary(all_repos, matrix_repos, keyword_heat),
        "keyword_heat_ranking": keyword_heat,
        "direction_heatmap": direction_heatmap(all_repos),
        "overlap_analysis": overlap_analysis(groups),
        "trend_analysis": trend_analysis(history_runs, all_repos),
        "alert_cards": alert_cards(all_repos),
    }


def filter_matrix_repos(groups: dict[str, list[dict]]) -> list[dict]:
    return build_unique_matrix_repos(groups)


def build_unique_repos(groups: dict[str, list[dict]]) -> list[dict]:
    rows_by_repo: dict[str, list[dict]] = defaultdict(list)
    for period, repos in groups.items():
        for repo in repos:
            rows_by_repo[repo["full_name"]].append({**repo, "period": repo.get("period") or period})
    return sorted(
        [_merge_repo_appearances(rows) for rows in rows_by_repo.values()],
        key=lambda repo: (PERIOD_ORDER.get(repo.get("canonical_period"), 99), int(repo.get("best_rank") or 999), repo["full_name"]),
    )


def build_unique_matrix_repos(groups: dict[str, list[dict]]) -> list[dict]:
    all_rows = [repo for repos in groups.values() for repo in repos]
    top_relevance = sorted(
        all_rows,
        key=lambda repo: -(repo.get("relevance_score") or 0),
    )[:6]
    rank_top_two = [
        repo
        for repo in all_rows
        if int(repo.get("rank") or 999) <= 2
    ]
    selected = {}
    for repo in [*top_relevance, *rank_top_two]:
        selected.setdefault(repo.get("full_name"), []).append(repo)
    return sorted(
        [_merge_repo_appearances(rows) for rows in selected.values()],
        key=_matrix_report_sort_key,
    )


def _matrix_report_sort_key(repo: dict) -> tuple:
    canonical_period = repo.get("canonical_period") or repo.get("period")
    ranks_by_period = repo.get("ranks_by_period") or {}
    canonical_rank = ranks_by_period.get(canonical_period) or repo.get("rank") or repo.get("best_rank") or 999
    return (
        PERIOD_ORDER.get(canonical_period, 99),
        -(repo.get("relevance_score") or 0),
        int(canonical_rank),
        -(repo.get("confidence_score") or 0),
        repo.get("full_name") or "",
    )


def kpis(all_repos: list[dict], matrix_repos: list[dict]) -> list[dict]:
    high_relevance = sum(1 for repo in all_repos if repo.get("relevance_level_label") == "高相关")
    strong_evidence = sum(1 for repo in all_repos if repo.get("confidence_level_label") == "证据充分")
    alerts = sum(1 for repo in all_repos if ((repo.get("relevance") or {}).get("risk") or {}).get("has_alert"))
    return [
        {"label": "扫描项目", "value": str(len(all_repos)), "hint": "unique repos"},
        {"label": "雷达入选", "value": str(len(matrix_repos)), "hint": "Top 6 相关性 + 榜单前二"},
        {"label": "高相关", "value": str(high_relevance), "hint": "可直接评估 PoC"},
        {"label": "证据充分", "value": str(strong_evidence), "hint": "README / 结构 / 维护信号完整"},
        {"label": "风险提示", "value": str(alerts), "hint": "仅真实安全敏感项"},
    ]


def hero_summary(all_repos: list[dict], matrix_repos: list[dict], keyword_heat: list[dict]) -> str:
    top_keyword = keyword_heat[0]["keyword"] if keyword_heat else "暂无明显关键词"
    high = [repo for repo in matrix_repos if repo.get("relevance_level_label") == "高相关"]
    if high:
        names = "、".join(repo["full_name"] for repo in high[:3])
        return f"今日雷达重点关注 {top_keyword}，高相关项目包括 {names}。建议从矩阵项目中选择 1-2 个做可复现 PoC。"
    return f"今日热点集中在 {top_keyword}，但高相关证据仍有限，适合先做轻量观察和源码抽样。"


def daily_hotspot_distribution(daily_repos: list[dict]) -> list[dict]:
    counter: Counter[str] = Counter()
    for repo in daily_repos:
        for direction in repo.get("matched_directions") or ["观察"]:
            counter[direction] += 1
    return [{"direction": direction, "count": count} for direction, count in counter.most_common()]


def keyword_heat_ranking(all_repos: list[dict], limit: int = 12) -> list[dict]:
    counter: Counter[str] = Counter()
    for repo in all_repos:
        for keyword in [repo.get("technical_keyword"), repo.get("business_scenario_keyword")]:
            if keyword:
                counter[keyword] += _period_weight(repo.get("canonical_period") or repo.get("period")) + max(0, 11 - int(repo.get("best_rank") or repo.get("rank") or 10))
    rows = [{"keyword": keyword, "heat": heat} for keyword, heat in counter.most_common(limit)]
    max_heat = max([row["heat"] for row in rows] or [1])
    for row in rows:
        row["width"] = max(8, round(row["heat"] / max_heat * 100))
    return rows


def direction_heatmap(all_repos: list[dict]) -> list[dict]:
    periods = ["daily", "weekly", "monthly"]
    directions = sorted({direction for repo in all_repos for direction in (repo.get("matched_directions") or [])})
    rows = []
    for direction in directions:
        cells = []
        for period in periods:
            count = sum(
                1
                for repo in all_repos
                if period in (repo.get("periods") or [repo.get("period")])
                and direction in (repo.get("matched_directions") or [])
            )
            cells.append({"period": PERIOD_LABELS[period], "count": count, "level": min(4, count)})
        rows.append({"direction": direction, "cells": cells})
    return rows


def overlap_analysis(groups: dict[str, list[dict]]) -> list[dict]:
    periods_by_repo: dict[str, list[str]] = defaultdict(list)
    for period, repos in groups.items():
        for repo in repos:
            periods_by_repo[repo["full_name"]].append(period)
    rows = []
    for full_name, periods in periods_by_repo.items():
        label = _stability_label(set(periods))
        if label:
            rows.append({"full_name": full_name, "periods": [PERIOD_LABELS[p] for p in periods], "stability": label})
    return sorted(rows, key=lambda row: (-len(row["periods"]), row["full_name"]))


def trend_analysis(history_runs: list[dict], all_repos: list[dict]) -> dict:
    days = len(history_runs)
    current_keywords = [row["keyword"] for row in keyword_heat_ranking(all_repos, limit=5)]
    if days < 6:
        return {"stage": "insufficient", "title": "历史不足", "summary": "历史样本少于 6 天，当前仅展示今日快照，不做趋势判断。", "keywords": current_keywords}
    if days < 21:
        return {"stage": "weekly", "title": "周度动量", "summary": _momentum_summary(history_runs[-6:], current_keywords, "近 6 天"), "keywords": current_keywords}
    return {"stage": "monthly", "title": "月度趋势", "summary": _momentum_summary(history_runs[-21:], current_keywords, "近 21 天"), "keywords": current_keywords}


def alert_cards(all_repos: list[dict]) -> list[dict]:
    cards = []
    for repo in all_repos:
        risk = (repo.get("relevance") or {}).get("risk") or {}
        if not risk.get("has_alert"):
            continue
        cards.append(
            {
                "full_name": repo.get("full_name"),
                "html_url": repo.get("html_url"),
                "severity": risk.get("severity") or "低",
                "notice": risk.get("notice") or "需人工复核",
                "keywords": risk.get("keywords") or [],
            }
        )
    return sorted(cards, key=lambda card: {"高": 0, "中": 1, "低": 2}.get(card["severity"], 3))[:6]


def matrix_risky_repos(matrix_repos: list[dict]) -> list[dict]:
    return [repo for repo in matrix_repos if _has_real_risk(repo)]


def load_history(history_dir: Path, retention_days: int = 60) -> list[dict]:
    if not history_dir.exists():
        return []
    cutoff = _utc_now() - timedelta(days=retention_days)
    runs = []
    for path in sorted(history_dir.glob("*.json")):
        snapshot_date = _snapshot_date(path)
        if snapshot_date is not None and snapshot_date < cutoff:
            continue
        try:
            runs.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return runs[-retention_days:]


def save_history_snapshot(context: dict, history_dir: Path, run_date: str, save_full_snapshot: bool = False) -> Path:
    history_dir.mkdir(parents=True, exist_ok=True)
    path = history_dir / f"{run_date}.json"
    payload = {
        "generated_at": context["generated_at"],
        "repos": [
            {
                "full_name": repo.get("full_name"),
                "period": repo.get("period"),
                "rank": repo.get("rank"),
                "relevance_score": repo.get("relevance_score"),
                "confidence_score": repo.get("confidence_score"),
                "relevance_level_label": repo.get("relevance_level_label"),
                "confidence_level_label": repo.get("confidence_level_label"),
                "technical_keyword": repo.get("technical_keyword"),
                "business_scenario_keyword": repo.get("business_scenario_keyword"),
                "matched_directions": repo.get("matched_directions") or [],
            }
            for repo in context["all_repos"]
        ],
        "keyword_heat_ranking": context["keyword_heat_ranking"],
    }
    if save_full_snapshot:
        payload["groups"] = context["groups"]
        payload["matrix_repos"] = context["matrix_repos"]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def prune_history(history_dir: Path, retention_days: int = 60) -> list[Path]:
    if not history_dir.exists():
        return []
    cutoff = _utc_now() - timedelta(days=retention_days)
    deleted = []
    for path in history_dir.glob("*.json"):
        snapshot_date = _snapshot_date(path)
        if snapshot_date is None:
            continue
        if snapshot_date < cutoff:
            path.unlink()
            deleted.append(path)
    return deleted


def _merge_repo_appearances(rows: list[dict]) -> dict:
    periods = _ordered_periods(
        {
            period
            for row in rows
            for period in (row.get("periods") or [row.get("period")])
            if period
        }
    )
    ranks_by_period = {}
    for period in periods:
        ranks = [
            int((row.get("ranks_by_period") or {}).get(period) or row.get("rank") or 999)
            for row in rows
            if period in (row.get("periods") or [row.get("period")])
        ]
        ranks_by_period[period] = min(ranks or [999])
    canonical_period = periods[0] if periods else rows[0].get("period")
    best_rank = min(ranks_by_period.values() or [int(rows[0].get("rank") or 999)])
    best = sorted(
        rows,
        key=lambda row: (
            -(row.get("relevance_score") or 0),
            PERIOD_ORDER.get(row.get("canonical_period") or row.get("period"), 99),
            int(row.get("rank") or 999),
        ),
    )[0]
    relevance_score = max(row.get("relevance_score") or 0 for row in rows)
    confidence_score = max(row.get("confidence_score") or 0 for row in rows)
    merged = {
        **best,
        "period": canonical_period,
        "rank": ranks_by_period.get(canonical_period, best_rank),
        "canonical_period": canonical_period,
        "canonical_period_label": PERIOD_LABELS.get(canonical_period, canonical_period),
        "periods": periods,
        "ranks_by_period": ranks_by_period,
        "best_rank": best_rank,
        "trend_label": _trend_label(set(periods)),
        "relevance_score": relevance_score,
        "confidence_score": confidence_score,
        "relevance_level": _score_level(relevance_score, high=80, medium=55),
        "confidence_level": _score_level(confidence_score, high=80, medium=50),
        "relevance_level_label": _relevance_level_label(relevance_score),
        "confidence_level_label": _confidence_level_label(confidence_score),
        "matched_directions": _union_limited([row.get("matched_directions") or [] for row in rows], limit=3),
        "png_technical_line": best.get("png_technical_line") or _first_sentence(best.get("technical_core_summary") or best.get("description") or ""),
        "png_business_line": best.get("png_business_line") or _first_sentence(best.get("lab_takeaway") or best.get("business_scenario_keyword") or ""),
    }
    risk_row = _highest_risk_row(rows)
    if risk_row:
        merged["risk_notice"] = risk_row.get("risk_notice")
        merged["risk_severity"] = risk_row.get("risk_severity")
        if risk_row.get("relevance"):
            merged["relevance"] = risk_row.get("relevance")
    return merged


def _ordered_periods(periods: set[str]) -> list[str]:
    return sorted(periods, key=lambda period: PERIOD_ORDER.get(period, 99))


def _union_limited(groups: list[list[str]], limit: int) -> list[str]:
    values = []
    for group in groups:
        for item in group:
            if item and item not in values:
                values.append(item)
            if len(values) >= limit:
                return values
    return values


def _trend_label(periods: set[str]) -> str:
    if periods == {"daily", "weekly", "monthly"}:
        return "稳定趋势"
    if periods == {"daily", "weekly"}:
        return "短期升温"
    if periods == {"weekly", "monthly"}:
        return "持续趋势"
    if periods == {"monthly"}:
        return "长尾热度"
    if periods == {"daily"}:
        return "新信号"
    return "观察"


def _highest_risk_row(rows: list[dict]) -> dict | None:
    risky = [row for row in rows if _has_real_risk(row)]
    if not risky:
        return None
    rank = {"高": 0, "中": 1, "低": 2}
    return sorted(risky, key=lambda row: rank.get(row.get("risk_severity"), 3))[0]


def _has_real_risk(repo: dict) -> bool:
    notice = str(repo.get("risk_notice") or "").strip()
    return bool((notice and notice not in {"—", "-", "â€”"}) or repo.get("risk_severity") in {"低", "中", "高"})


def _score_level(score: int, *, high: int, medium: int) -> str:
    if score >= high:
        return "high"
    if score >= medium:
        return "medium"
    return "low"


def _relevance_level_label(score: int) -> str:
    if score >= 80:
        return "高相关"
    if score >= 55:
        return "可观察"
    return "低相关"


def _confidence_level_label(score: int) -> str:
    if score >= 80:
        return "证据充分"
    if score >= 50:
        return "证据一般"
    return "证据不足"


def _first_sentence(value: str, limit: int = 90) -> str:
    value = " ".join(str(value or "").split())
    if not value:
        return "证据不足，需人工复核。"
    for marker in ["。", "！", "？", ".", "!", "?"]:
        if marker in value:
            value = value.split(marker, 1)[0] + marker
            break
    return value[:limit]


def _stability_label(periods: set[str]) -> str | None:
    if periods == {"daily", "weekly", "monthly"}:
        return "稳定趋势"
    if periods == {"daily", "weekly"}:
        return "短期升温"
    if periods == {"weekly", "monthly"}:
        return "持续趋势"
    if periods == {"monthly"}:
        return "长尾热度"
    if len(periods) >= 2:
        return "跨榜单出现"
    return None


def _momentum_summary(history: list[dict], current_keywords: list[str], label: str) -> str:
    historical = Counter()
    for run in history:
        for row in run.get("keyword_heat_ranking") or []:
            historical[row.get("keyword")] += row.get("heat", 0)
    overlap = [keyword for keyword in current_keywords if historical.get(keyword)]
    if overlap:
        return f"{label}持续出现的关键词包括 {'、'.join(overlap[:3])}，可作为后续观察主线。"
    return f"{label}与当前关键词重叠较少，热点可能仍处于快速切换阶段。"


def _period_weight(period: str | None) -> int:
    return {"daily": 5, "weekly": 3, "monthly": 2}.get(period or "", 1)


def _snapshot_date(path: Path) -> datetime | None:
    try:
        return datetime.strptime(path.stem, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
