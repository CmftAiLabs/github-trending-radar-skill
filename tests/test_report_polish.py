import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

from scripts.report_polish import _clean_matrix_png_text, _clean_matrix_report_text, _matrix_repo_payload, build_trend_signal, polish_report_context
from scripts.summarize_repo import summarize_repo


class FakeResponse:
    def __init__(self, content, status_code=200):
        self.status_code = status_code
        self.content = content

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


def env():
    return {"NEWAPI_BASE_URL": "https://newapi.example/v1", "NEWAPI_API_KEY": "test-token"}


def sample_repo(full_name="owner/repo", rank=1, relevance_score=90):
    return {
        "period": "daily",
        "rank": rank,
        "canonical_period": "daily",
        "canonical_period_label": "今日",
        "periods": ["daily"],
        "ranks_by_period": {"daily": rank},
        "best_rank": rank,
        "trend_label": "新信号",
        "full_name": full_name,
        "html_url": f"https://github.com/{full_name}",
        "description": "Agent CLI with API and docs",
        "technical_keyword": "Agent-Native CLI",
        "business_scenario_keyword": "tool orchestration",
        "matched_directions": ["Agent"],
        "technical_core_summary": "Deterministic technical summary.",
        "lab_takeaway": "Deterministic lab takeaway. 建议：PoC。",
        "png_technical_line": "Deterministic PNG technical.",
        "png_business_line": "Deterministic PNG business.",
        "readme": "README evidence for Agent CLI API docs.",
        "fallback_signals": {
            "docs": ["docs/index.md"],
            "examples": ["examples/demo.py"],
            "tests": ["tests/test_demo.py"],
            "ci": [".github/workflows/test.yml"],
            "manifests": {"pyproject.toml": ""},
        },
        "relevance_score": relevance_score,
        "confidence_score": 70,
        "relevance_level": "high" if relevance_score >= 80 else "medium",
        "confidence_level": "medium",
        "relevance_level_label": "高相关" if relevance_score >= 80 else "可观察",
        "confidence_level_label": "证据一般",
        "contributors_ai_agents": {
            "human_display": "Top contributors: alice",
            "ai_agents_display": "AI Agents: Codex",
        },
        "relevance": {"risk": {"has_alert": False, "notice": "—"}},
        "risk_notice": "—",
        "risk_severity": None,
    }


def sample_context(history_runs=None):
    repo = sample_repo()
    return {
        "generated_at": "2026-05-27 10:00:00 CST",
        "period_labels": {"daily": "今日", "weekly": "周度", "monthly": "月度"},
        "groups": {"daily": [repo], "weekly": [sample_repo("owner/nonmatrix", 9, 10)], "monthly": []},
        "all_repos": [repo, sample_repo("owner/nonmatrix", 9, 10)],
        "matrix_repos": [repo],
        "matrix_risky_repos": [],
        "kpis": [{"label": "scanned", "value": "2"}],
        "hero_summary": "Deterministic hero.",
        "keyword_heat_ranking": [{"keyword": "Agent-Native CLI", "heat": 10}],
        "direction_heatmap": [{"direction": "Agent", "cells": []}],
        "overlap_analysis": [],
        "trend_analysis": {"stage": "weekly", "title": "weekly", "summary": "Deterministic trend."},
        "alert_cards": [],
        "_history_runs": history_runs or [],
    }


def llm_config(tmp=None, **overrides):
    config = {
        "enabled": True,
        "provider": "openai_compatible",
        "model": "aly-qwen3.7-max",
        "max_input_chars": 400,
        "max_calls_per_run": 26,
        "max_consecutive_failures": 2,
        "cache_enabled": False,
        "matrix_fields": ["technical_core_summary", "lab_takeaway"],
        "apply_to": {"hero_summary": True, "matrix_fields": True, "trend_analysis": True},
        "trend_min_history_days": 6,
        "preserve_terms": ["CLI", "API"],
    }
    if tmp is not None:
        config["cache_enabled"] = True
        config["cache_path"] = str(Path(tmp) / "llm_polish_cache.json")
    config.update(overrides)
    return config


class ReportPolishTest(unittest.TestCase):
    def test_summarize_repo_does_not_call_llm_polish(self):
        repo = {
            "full_name": "owner/repo",
            "description": "Agent CLI with API",
            "topics": ["agent"],
            "readme": "The architecture provides an agent CLI and API for local workflow.",
            "rank": 1,
            "period": "daily",
            "stargazers_count": 10,
            "fallback_signals": {"contributors_partial": True, "contributors_count": None, "top_contributors": []},
        }

        with mock.patch("scripts.llm_polish.requests.post") as post:
            result = summarize_repo(repo)

        post.assert_not_called()
        self.assertIn("technical_core_summary", result)

    def test_matrix_repo_lines_update_html_and_png_text_fields(self):
        matrix_payload = (
            "TECH: Tech polished.\n"
            "PRODUCT: Takeaway polished.\n"
            "PNG_TECH: PNG technical polished sentence for report card.\n"
            "PNG_PRODUCT: PNG business polished sentence for report card."
        )
        responses = [
            FakeResponse("Hero polished"),
            FakeResponse(matrix_payload),
            FakeResponse("技术：Tech polished."),
            FakeResponse("产品：Takeaway polished."),
        ]
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", side_effect=responses):
                result = polish_report_context(sample_context(), llm_config(apply_to={"trend_analysis": False}))

        self.assertEqual(result["hero_summary"], "Hero polished")
        self.assertEqual(result["matrix_repos"][0]["technical_core_summary"], "Tech polished.")
        self.assertEqual(result["matrix_repos"][0]["lab_takeaway"], "Takeaway polished.")
        self.assertEqual(result["matrix_repos"][0]["png_technical_line"], "PNG technical polished sentence for report card.")
        self.assertEqual(result["matrix_repos"][0]["png_business_line"], "PNG business polished sentence for report card.")
        self.assertEqual(result["groups"]["weekly"][0]["technical_core_summary"], "Deterministic technical summary.")

    def test_duplicate_matrix_repo_is_polished_only_once(self):
        context = sample_context()
        context["matrix_repos"] = [sample_repo("owner/repo"), sample_repo("owner/repo", rank=2)]
        duplicate_payload = (
            "TECH: Tech once.\n"
            "PRODUCT: Takeaway once.\n"
            "PNG_TECH: PNG technical once sentence for report card.\n"
            "PNG_PRODUCT: PNG business once sentence for report card."
        )
        responses = [
            FakeResponse(duplicate_payload),
            FakeResponse("Tech once."),
            FakeResponse("Takeaway once."),
        ]
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", side_effect=responses) as post:
                result = polish_report_context(
                    context,
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": True, "trend_analysis": False}),
                )

        self.assertEqual(post.call_count, 1)
        self.assertEqual(result["matrix_repos"][0]["technical_core_summary"], "Tech once.")
        self.assertEqual(result["matrix_repos"][1]["technical_core_summary"], "Tech once.")
        self.assertEqual(result["matrix_repos"][1]["lab_takeaway"], "Takeaway once.")

    def test_matrix_repo_retries_once_after_504_with_same_input(self):
        matrix_payload = (
            "TECH: Tech after retry.\n"
            "PRODUCT: Takeaway after retry.\n"
            "PNG_TECH: PNG technical retry sentence for report card.\n"
            "PNG_PRODUCT: PNG business retry sentence for report card."
        )
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch(
                "scripts.llm_polish.requests.post",
                side_effect=[FakeResponse("gateway timeout", status_code=504), FakeResponse(matrix_payload)],
            ) as post:
                result = polish_report_context(
                    sample_context(),
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": True, "trend_analysis": False}),
                )

        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args_list[0].kwargs["json"]["messages"], post.call_args_list[1].kwargs["json"]["messages"])
        self.assertEqual(result["matrix_repos"][0]["technical_core_summary"], "Tech after retry.")
        self.assertEqual(result["llm_polish_stats"]["attempted"], 2)
        self.assertEqual(result["llm_polish_stats"]["failed"], 0)

    def test_matrix_repo_retries_once_after_invalid_text_with_same_input(self):
        matrix_payload = (
            "TECH: Tech after invalid text retry.\n"
            "PRODUCT: Takeaway after invalid text retry.\n"
            "PNG_TECH: PNG technical retry after invalid text.\n"
            "PNG_PRODUCT: PNG business retry after invalid text."
        )
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch(
                "scripts.llm_polish.requests.post",
                side_effect=[FakeResponse("not labeled output"), FakeResponse(matrix_payload)],
            ) as post:
                result = polish_report_context(
                    sample_context(),
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": True, "trend_analysis": False}),
                )

        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args_list[0].kwargs["json"]["messages"], post.call_args_list[1].kwargs["json"]["messages"])
        self.assertEqual(result["matrix_repos"][0]["technical_core_summary"], "Tech after invalid text retry.")
        self.assertEqual(result["llm_polish_stats"]["attempted"], 2)
        self.assertEqual(result["llm_polish_stats"]["failed"], 0)

    def test_matrix_payload_excludes_readme_and_file_signal_noise(self):
        payload = _matrix_repo_payload(sample_repo())
        serialized = json.dumps(payload, ensure_ascii=False)

        self.assertNotIn("readme", serialized)
        self.assertNotIn("reproducible_signals", serialized)
        self.assertNotIn("evidence_files", serialized)
        self.assertIn("deterministic_draft", payload)

    def test_matrix_png_cleaner_rejects_short_fragments(self):
        self.assertIsNone(_clean_matrix_png_text("\u8d856"))
        self.assertEqual(_clean_matrix_png_text("Valid PNG line for cards."), "Valid PNG line for cards.")

    def test_matrix_cleaners_preserve_real_chinese_sentence_endings(self):
        self.assertEqual(
            _clean_matrix_report_text(
                "\u6280\u672f\u89c6\u89d2\uff1a\u8fd9\u662f\u7b2c\u4e00\u53e5\u3002\u8fd9\u662f\u7b2c\u4e8c\u53e5\u3002",
                limit=80,
            ),
            "\u8fd9\u662f\u7b2c\u4e00\u53e5\u3002\u8fd9\u662f\u7b2c\u4e8c\u53e5\u3002",
        )
        self.assertEqual(
            _clean_matrix_png_text(
                "\u8fd9\u662f\u4e00\u6761\u9762\u5411\u5185\u90e8\u62a5\u544a\u5361\u7247\u5c55\u793a\u7684\u5b8c\u6574PNG\u77ed\u53e5\uff0c\u8868\u8fbe\u6e05\u6670\u7a33\u5b9a\u3002"
            ),
            "\u8fd9\u662f\u4e00\u6761\u9762\u5411\u5185\u90e8\u62a5\u544a\u5361\u7247\u5c55\u793a\u7684\u5b8c\u6574PNG\u77ed\u53e5\uff0c\u8868\u8fbe\u6e05\u6670\u7a33\u5b9a\u3002",
        )

    def test_invalid_matrix_text_falls_back_to_deterministic_fields(self):
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse("这是一个超过七十个字符的模型返回文本，用来触发 plain text 校验失败，因为它太长而且不应该进入最终报告字段里面，还额外增加很多无关描述以确保超过限制长度。")):
                result = polish_report_context(
                    sample_context(),
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": True, "trend_analysis": False}),
                )

        repo = result["matrix_repos"][0]
        self.assertEqual(repo["technical_core_summary"], "Deterministic technical summary.")
        self.assertEqual(repo["lab_takeaway"], "Deterministic lab takeaway. 建议：PoC。")
        self.assertEqual(repo["png_technical_line"], "Deterministic PNG technical.")
        self.assertEqual(repo["png_business_line"], "Deterministic PNG business.")

    def test_trend_analysis_history_threshold(self):
        trend_payload = json.dumps(
            {"title": "周度动量", "summary": "趋势判断：Agent 信号在近 6 天重复出现。结合新增高相关项目，适合继续观察。"},
            ensure_ascii=False,
        )
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse(trend_payload)) as post:
                insufficient = polish_report_context(
                    sample_context(history_runs=[{"repos": [], "keyword_heat_ranking": []}] * 5),
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": False, "trend_analysis": True}),
                )
                sufficient = polish_report_context(
                    sample_context(history_runs=[{"repos": [], "keyword_heat_ranking": []}] * 6),
                    llm_config(apply_to={"hero_summary": False, "matrix_fields": False, "trend_analysis": True}),
                )

        self.assertEqual(insufficient["trend_analysis"]["summary"], "Deterministic trend.")
        self.assertEqual(sufficient["trend_analysis"]["title"], "周度动量")
        self.assertIn("趋势判断", sufficient["trend_analysis"]["summary"])
        self.assertEqual(post.call_count, 1)

    def test_max_calls_per_run_is_respected_and_stats_populated(self):
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse("Polished")) as post:
                result = polish_report_context(sample_context(), llm_config(max_calls_per_run=1))

        self.assertEqual(post.call_count, 1)
        self.assertEqual(result["llm_polish_stats"]["attempted"], 1)
        self.assertGreater(result["llm_polish_stats"]["skipped_limit"], 0)

    def test_cache_hit_avoids_requests_post_and_corrupted_cache_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = llm_config(tmp, apply_to={"hero_summary": True, "matrix_fields": False, "trend_analysis": False})
            with mock.patch.dict("os.environ", env(), clear=True):
                with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse("Cached hero")) as post:
                    first = polish_report_context(sample_context(), config)
                    second = polish_report_context(sample_context(), config)
            self.assertEqual(first["hero_summary"], "Cached hero")
            self.assertEqual(second["hero_summary"], "Cached hero")
            self.assertEqual(post.call_count, 1)

            Path(config["cache_path"]).write_text("{bad json", encoding="utf-8")
            with mock.patch.dict("os.environ", env(), clear=True):
                with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse("After corruption")) as post_after:
                    recovered = polish_report_context(sample_context(), config)
            self.assertEqual(recovered["hero_summary"], "After corruption")
            self.assertEqual(post_after.call_count, 1)

    def test_matrix_cache_key_uses_task_schema_model_date_and_full_name(self):
        matrix_payload = (
            "TECH: Tech cached.\n"
            "PRODUCT: Takeaway cached.\n"
            "PNG_TECH: PNG technical cached sentence for report card.\n"
            "PNG_PRODUCT: PNG business cached sentence for report card."
        )
        with tempfile.TemporaryDirectory() as tmp:
            config = llm_config(
                tmp,
                max_input_chars=120,
                apply_to={"hero_summary": False, "matrix_fields": True, "trend_analysis": False},
            )
            first_context = sample_context()
            second_context = sample_context()
            second_context["matrix_repos"][0]["stargazers_count"] = 999999
            second_context["matrix_repos"][0]["forks_count"] = 888888
            next_day_context = sample_context()
            next_day_context["generated_at"] = "2026-05-28 10:00:00 CST"
            other_repo_context = sample_context()
            other_repo_context["matrix_repos"][0]["full_name"] = "owner/other"
            with mock.patch.dict("os.environ", env(), clear=True):
                with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse(matrix_payload)) as post:
                    first = polish_report_context(first_context, config)
                    second = polish_report_context(second_context, config)
                    next_day = polish_report_context(next_day_context, config)
                    other_repo = polish_report_context(other_repo_context, config)

        self.assertEqual(post.call_count, 3)
        self.assertEqual(first["matrix_repos"][0]["technical_core_summary"], "Tech cached.")
        self.assertEqual(second["matrix_repos"][0]["technical_core_summary"], "Tech cached.")
        self.assertEqual(next_day["matrix_repos"][0]["technical_core_summary"], "Tech cached.")
        self.assertEqual(other_repo["matrix_repos"][0]["technical_core_summary"], "Tech cached.")
        self.assertEqual(second["llm_polish_stats"]["cached"], 1)
        self.assertEqual(next_day["llm_polish_stats"]["cached"], 0)
        self.assertEqual(other_repo["llm_polish_stats"]["cached"], 0)

    def test_model_failure_returns_deterministic_original_text(self):
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", side_effect=requests.exceptions.Timeout):
                result = polish_report_context(sample_context(), llm_config(apply_to={"hero_summary": True, "matrix_fields": False, "trend_analysis": False}))

        self.assertEqual(result["hero_summary"], "Deterministic hero.")
        self.assertEqual(result["llm_polish_stats"]["failed"], 1)

    def test_api_key_is_never_printed(self):
        stream = io.StringIO()
        with mock.patch.dict("os.environ", env(), clear=True):
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse("Hero")):
                with redirect_stdout(stream):
                    polish_report_context(
                        sample_context(),
                        llm_config(api_key_env="NEWAPI_API_KEY", apply_to={"hero_summary": True, "matrix_fields": False, "trend_analysis": False}),
                    )

        self.assertNotIn("NEWAPI_API_KEY=", stream.getvalue())
        self.assertNotIn("test-token", stream.getvalue())

    def test_build_trend_signal(self):
        signal = build_trend_signal(
            [{"repos": [{"full_name": "owner/repo"}], "keyword_heat_ranking": [{"keyword": "old", "heat": 3}]}],
            [sample_repo("owner/repo"), sample_repo("owner/new", relevance_score=90)],
            [sample_repo("owner/new", relevance_score=90)],
        )

        self.assertEqual(signal["history_days"], 2)
        self.assertIn("owner/repo", signal["persistent_repos"])
        self.assertIn("owner/new", signal["new_high_relevance_repos"])
        self.assertIn("top_matrix_repos", signal)
        self.assertLessEqual(len(signal["current_top_keywords"]), 5)


if __name__ == "__main__":
    unittest.main()
