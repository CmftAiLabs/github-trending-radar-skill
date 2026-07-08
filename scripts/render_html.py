"""Render AI Lab technical radar report files."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jinja2 import Environment, FileSystemLoader, select_autoescape

from scripts.radar_report import build_report_context, load_history, prune_history, save_history_snapshot
from scripts.report_polish import polish_report_context


def render_reports(
    groups: dict[str, list[dict]],
    output_dir: Path,
    template_dir: Path,
    history_dir: Path | None = None,
    history_config: dict | None = None,
    llm_polish_config: dict | None = None,
    return_context: bool = False,
) -> dict[str, Path] | tuple[dict[str, Path], dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    shanghai_now = datetime.now(_china_timezone())
    generated_at = shanghai_now.strftime("%Y-%m-%d %H:%M:%S CST")
    run_date = shanghai_now.strftime("%Y-%m-%d")
    history_dir = history_dir or output_dir.parents[1] / "data" / "history"
    history_config = history_config or {}
    history_enabled = bool(history_config.get("enabled", True))
    retention_days = int(history_config.get("retention_days", 60))
    save_full_snapshot = bool(history_config.get("save_full_snapshot", False))
    history_runs = load_history(history_dir, retention_days=retention_days) if history_enabled else []
    context = build_report_context(groups, generated_at=generated_at, history_runs=history_runs)
    context["_history_runs"] = history_runs
    context = polish_report_context(context, llm_polish_config or {})

    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        autoescape=select_autoescape(enabled_extensions=("html", "xml")),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["compact_count"] = _compact_count
    env.filters["language_class"] = _language_class

    html = env.get_template("report.html.j2").render(**context)
    markdown = env.get_template("report.md.j2").render(**context)

    html_path = output_dir / "report.html"
    md_path = output_dir / "report.md"
    json_path = output_dir / "report.json"

    html_path.write_text(html, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    json_path.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")
    history_path = save_history_snapshot(context, history_dir, run_date, save_full_snapshot=save_full_snapshot) if history_enabled else None
    if history_enabled:
        prune_history(history_dir, retention_days=retention_days)

    paths = {
        "html": html_path,
        "markdown": md_path,
        "json": json_path,
    }
    if history_path is not None:
        paths["history"] = history_path
    if return_context:
        return paths, context
    return paths


def _china_timezone():
    try:
        return ZoneInfo("Asia/Shanghai")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=8), name="CST")


def _compact_count(value, fallback_text=None) -> str:
    number = _coerce_count(value)
    if number is not None:
        return _compact_number(number)
    fallback = str(fallback_text or "").strip()
    return fallback or "-"


def _coerce_count(value) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _compact_number(value: int) -> str:
    if value >= 1_000_000:
        return _compact_suffix(value, 1_000_000, "m")
    if value >= 1_000:
        return _compact_suffix(value, 1_000, "k")
    return str(value)


def _compact_suffix(value: int, divisor: int, suffix: str) -> str:
    compact = f"{value / divisor:.1f}".rstrip("0").rstrip(".")
    return f"{compact}{suffix}"


def _language_class(value) -> str:
    text = str(value or "other").strip().lower()
    text = text.replace("#", "sharp").replace("+", "plus")
    slug = []
    for char in text:
        slug.append(char if char.isalnum() else "-")
    normalized = "-".join(part for part in "".join(slug).split("-") if part)
    return f"lang-{normalized or 'other'}"
