"""Run the GitHub Trending Radar report pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.fetch_repo_details import GitHubClient, fetch_repo_deep_details, fetch_repo_details
from scripts.fetch_trending import PERIODS, fetch_all_trending
from scripts.radar_report import dedupe_trending_repos
from scripts.render_html import render_reports
from scripts.render_images import render_summary_png
from scripts.summarize_repo import summarize_repos


DEEP_FETCH_TECHNICAL_KEYWORDS = {
    "Codebase Knowledge Graph",
    "Agent Memory",
    "Plugin Directory",
    "Skill Pack",
    "Agent-Native CLI",
    "Coding Agent Runtime",
    "Workflow Skill Methodology",
}

DEEP_FETCH_BUSINESS_KEYWORDS = {
    "内部代码库理解",
    "Agent 持久记忆",
    "技能市场治理",
    "需求-测试-上线自动化",
    "研发流程标准化",
    "工具调用编排",
}


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    github_config = config.get("github", {})
    report_config = config.get("report", {})
    history_config = config.get("history", {})
    llm_polish_config = config.get("llm_polish", {})

    top_n = int(report_config.get("top_n", 10))
    output_dir = ROOT / report_config.get("output_dir", "reports/latest")
    template_dir = ROOT / "templates"
    history_dir = ROOT / "data" / "history"

    client = GitHubClient.from_env(
        token_env=github_config.get("token_env", "GITHUB_TOKEN"),
        timeout_seconds=int(github_config.get("timeout_seconds", 6)),
        user_agent=github_config.get("user_agent", "github-trending-radar-skill/0.1"),
    )

    print("Fetching GitHub Trending daily / weekly / monthly...")
    trending_groups = fetch_all_trending(
        periods=PERIODS,
        top_n=top_n,
        timeout_seconds=int(github_config.get("timeout_seconds", 6)),
        user_agent=github_config.get("user_agent", "github-trending-radar-skill/0.1"),
    )
    trending_groups, unique_trending_repos = dedupe_trending_repos(trending_groups)

    detail_cache: dict[str, dict] = {}
    for repo in unique_trending_repos:
        full_name = repo["full_name"]
        print(f"Fetching details: {repo['canonical_period']} #{repo['rank']} {full_name}")
        try:
            detail_cache[full_name] = fetch_repo_details(repo, client)
        except Exception as exc:  # Keep report generation alive when one repo fails unexpectedly.
            detail_cache[full_name] = {
                **repo,
                "readme": None,
                "readme_chars": 0,
                "confidence": "low",
                "stargazers_count": 0,
                "forks_count": 0,
                "watchers_count": 0,
                "open_issues_count": 0,
                "topics": [],
                "license": None,
                "updated_at": None,
                "pushed_at": None,
                "created_at": None,
                "default_branch": None,
                "fallback_signals": {},
                "api_errors": [
                    {
                        "scope": "repo_details",
                        "status": None,
                        "message": f"Unexpected detail fetch failure; partial data returned: {exc.__class__.__name__}",
                        "retry_after": None,
                        "rate_limit_reset": None,
                    }
                ],
            }
    enriched_groups = propagate_details_to_groups(trending_groups, detail_cache)

    summarized_groups = {
        period: summarize_repos(repos)
        for period, repos in enriched_groups.items()
    }

    deep_targets = {
        repo["full_name"]
        for repos in summarized_groups.values()
        for repo in repos
        if should_deep_fetch(repo)
    }
    if deep_targets:
        print(f"Fetching deep signals for {len(deep_targets)} broader relevance/rank/keyword targets...")
    for full_name in deep_targets:
        try:
            detail_cache[full_name] = fetch_repo_deep_details(detail_cache[full_name], client)
        except Exception as exc:
            detail_cache[full_name] = {
                **detail_cache[full_name],
                "api_errors": [
                    *(detail_cache[full_name].get("api_errors") or []),
                    {
                        "scope": "deep_repo_details",
                        "status": None,
                        "message": f"Unexpected deep detail fetch failure; partial data returned: {exc.__class__.__name__}",
                        "retry_after": None,
                        "rate_limit_reset": None,
                    },
                ],
            }

    if deep_targets:
        enriched_groups = {
            period: [
                {
                    **detail_cache[repo["full_name"]],
                    "period": period,
                    "rank": repo["rank"],
                    "periods": repo.get("periods"),
                    "canonical_period": repo.get("canonical_period"),
                    "canonical_period_label": repo.get("canonical_period_label"),
                    "ranks_by_period": repo.get("ranks_by_period"),
                    "best_rank": repo.get("best_rank"),
                }
                for repo in repos
            ]
            for period, repos in trending_groups.items()
        }
        summarized_groups = {
            period: summarize_repos(repos)
            for period, repos in enriched_groups.items()
        }

    paths, report_context = render_reports(
        summarized_groups,
        output_dir=output_dir,
        template_dir=template_dir,
        history_dir=history_dir,
        history_config=history_config,
        llm_polish_config=llm_polish_config,
        return_context=True,
    )
    paths["summary_png"] = render_summary_png(report_context, output_dir / "summary.png")

    print("Report generated:")
    for label, path in paths.items():
        print(f"- {label}: {path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate GitHub Trending Radar reports.")
    parser.add_argument(
        "--config",
        default=str(ROOT / "config.example.yaml"),
        help="Path to YAML config file.",
    )
    return parser.parse_args()


def load_config(path: str) -> dict:
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    with config_path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def propagate_details_to_groups(groups: dict[str, list[dict]], detail_cache: dict[str, dict]) -> dict[str, list[dict]]:
    return {
        period: [
            {
                **detail_cache[repo["full_name"]],
                "period": period,
                "rank": repo["rank"],
                "periods": repo.get("periods"),
                "canonical_period": repo.get("canonical_period"),
                "canonical_period_label": repo.get("canonical_period_label"),
                "ranks_by_period": repo.get("ranks_by_period"),
                "best_rank": repo.get("best_rank"),
            }
            for repo in repos
        ]
        for period, repos in groups.items()
    }


def should_deep_fetch(repo: dict) -> bool:
    return (
        (repo.get("relevance_score") or 0) >= 60
        or int(repo.get("rank") or 99) <= 3
        or repo.get("technical_keyword") in DEEP_FETCH_TECHNICAL_KEYWORDS
        or repo.get("business_scenario_keyword") in DEEP_FETCH_BUSINESS_KEYWORDS
    )


if __name__ == "__main__":
    raise SystemExit(main())
