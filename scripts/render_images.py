"""Render executive briefing PNG image."""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[1]
LOGO_PATH = ROOT / "assets" / "ai_lab_logo.png"
USED_SOURCE_PATH = ROOT / "assets" / "used_source2.png"
CANVAS = (1680, 1180)
PNG_SENTENCE_LIMIT = 65


def render_summary_png(context: dict, output_path: Path) -> Path:
    width, height = CANVAS
    image = Image.new("RGBA", (width, height), "#f4f8faff")
    _draw_background_wash(image)
    draw = ImageDraw.Draw(image)

    title_font = _font(50, bold=True)
    subtitle_font = _font(18)
    heading_font = _font(26, bold=True)
    repo_font = _font(19, bold=True)
    body_font = _font(16)
    project_body_font = _font(18)
    project_label_font = _font(15, bold=True)
    history_summary_font = _font(14)
    label_font = _font(14, bold=True)
    small_font = _font(14)
    tiny_font = _font(14)

    matrix = (context.get("matrix_repos") or [])[:6]
    heatmap = context.get("direction_heatmap") or []
    kpis = [kpi for kpi in context.get("kpis") or [] if kpi.get("label") in {"扫描项目", "雷达入选", "高相关", "风险提示"}]

    header = (42, 32, width - 42, 206)
    _shadowed_round_rect(image, header, 30, "#10253d")
    draw = ImageDraw.Draw(image)
    _draw_logo(image, (76, 82), height_px=62)
    draw.text((158, 62), "AI Lab Daily Radar", fill="#ffffff", font=title_font)
    subtitle = _hero_subtitle(context.get("hero_summary") or "")
    for index, line in enumerate(_wrap_text(subtitle, 68)[:2]):
        draw.text((160, 126 + index * 27), line, fill="#daf8f1", font=subtitle_font)

    _draw_header_kpis(draw, kpis, origin=(1142, 66), fonts=(heading_font, tiny_font))
    generated_at = context.get("generated_at") or ""
    draw.text(
        (1144, 151),
        f"{generated_at} | GitHub Trending daily / weekly / monthly",
        fill="#b9d6de",
        font=tiny_font,
    )

    main_top = 238
    projects_box = (48, main_top, 1320, height - 44)
    heat_box = (1348, main_top, width - 48, 588)
    trend_box = (1348, 616, width - 48, 986)
    used_source_box = (1348, 1010, width - 48, height - 44)
    _shadowed_round_rect(image, projects_box, 26, "#ffffff")
    _shadowed_round_rect(image, heat_box, 24, "#fbfefd")
    _shadowed_round_rect(image, trend_box, 24, "#fbfefd")
    draw = ImageDraw.Draw(image)

    draw.text((84, main_top + 30), "Top 6 AI Lab 矩阵项目", fill="#13212d", font=heading_font)
    _draw_repo_stats_legend(draw, (430, main_top + 31), label_font)
    _draw_heatmap(draw, heatmap, heat_box, fonts=(label_font, body_font, tiny_font))
    _draw_history_box(draw, context.get("trend_analysis") or {}, trend_box, fonts=(label_font, body_font, history_summary_font))
    _draw_used_source(image, used_source_box)
    draw = ImageDraw.Draw(image)

    card_w = 590
    card_h = 256
    gap_x = 26
    gap_y = 28
    start_x = 82
    start_y = main_top + 78
    for index, repo in enumerate(matrix, start=1):
        col = (index - 1) % 2
        row = (index - 1) // 2
        x = start_x + col * (card_w + gap_x)
        y = start_y + row * (card_h + gap_y)
        _draw_project_card(draw, repo, index, (x, y, x + card_w, y + card_h), fonts=(repo_font, project_body_font, project_label_font, small_font))

    if not matrix:
        draw.text((84, start_y), "暂无入选矩阵项目。", fill="#607080", font=body_font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(output_path)
    return output_path


def _draw_background_wash(image: Image.Image) -> None:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.ellipse((1180, -140, 1740, 380), fill="#d9f7ef80")
    draw.ellipse((-180, 650, 420, 1240), fill="#e4f1ff70")
    image.alpha_composite(overlay.filter(ImageFilter.GaussianBlur(32)))


def _draw_header_kpis(draw: ImageDraw.ImageDraw, kpis: list[dict], origin: tuple[int, int], fonts: tuple[ImageFont.ImageFont, ImageFont.ImageFont]) -> None:
    heading_font, tiny_font = fonts
    x0, y = origin
    for index, kpi in enumerate(kpis[:4]):
        x = x0 + index * 120
        draw.rounded_rectangle((x, y, x + 102, y + 66), radius=15, fill="#173a52", outline="#2d647e", width=1)
        draw.text((x + 13, y + 11), str(kpi.get("value", "")), fill="#ffffff", font=heading_font)
        draw.text((x + 13, y + 42), str(kpi.get("label", "")), fill="#bfeee5", font=tiny_font)


def _draw_logo(image: Image.Image, xy: tuple[int, int], height_px: int) -> None:
    if not LOGO_PATH.exists():
        return
    try:
        logo = Image.open(LOGO_PATH).convert("RGBA")
    except OSError:
        return
    ratio = height_px / logo.height
    logo = logo.resize((max(1, int(logo.width * ratio)), height_px), Image.Resampling.LANCZOS)
    x, y = xy
    glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((x - 14, y - 14, x + logo.width + 18, y + height_px + 18), fill="#72f0d238")
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(14)))
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.rounded_rectangle((x - 10, y - 10, x + logo.width + 10, y + height_px + 10), radius=24, fill="#ffffff18", outline="#ffffff35")
    image.alpha_composite(overlay)
    image.alpha_composite(logo, (x, y))


def _draw_used_source(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    if not USED_SOURCE_PATH.exists():
        return
    try:
        source = Image.open(USED_SOURCE_PATH).convert("RGBA")
    except OSError:
        return
    x1, y1, x2, y2 = box
    target_w = x2 - x1
    target_h = min(y2 - y1, max(1, round(target_w * source.height / source.width)))
    source = source.resize((target_w, target_h), Image.Resampling.LANCZOS)
    card = Image.new("RGBA", image.size, (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(card)
    card_box = (x1, y1, x2, y1 + target_h)
    cdraw.rounded_rectangle(card_box, radius=18, fill="#fbfefd", outline="#dcebee", width=1)
    image.alpha_composite(card)
    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, target_w, target_h), radius=18, fill=255)
    clipped = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    clipped.paste(source, (0, 0), mask)
    image.alpha_composite(clipped, (x1, y1))


def _draw_project_card(draw: ImageDraw.ImageDraw, repo: dict, index: int, box: tuple[int, int, int, int], fonts: tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]) -> None:
    repo_font, body_font, label_font, small_font = fonts
    x1, y1, x2, y2 = box
    fill = "#fbfefd" if index % 2 else "#f8fbfc"
    draw.rounded_rectangle(box, radius=20, fill=fill, outline="#dcebee", width=1)
    draw.rounded_rectangle((x1 + 1, y1 + 1, x1 + 8, y2 - 1), radius=4, fill="#9de6d7")

    draw.text((x1 + 26, y1 + 22), _fit_repo_name(repo.get("full_name", ""), limit=32), fill="#102033", font=repo_font)
    _draw_repo_stats_badge(draw, (x2 - 200, y1 + 21), repo, label_font)

    tech = _png_line(
        repo.get("png_technical_line") or _first_sentence(repo.get("technical_core_summary") or ""),
        fallback=_fallback_line("技术", repo),
    )
    business = _png_line(
        repo.get("png_business_line") or _first_sentence(repo.get("lab_takeaway") or ""),
        fallback=_fallback_line("\u4ea7\u54c1", repo),
    )
    _draw_labeled_wrapped_line(
        draw,
        (x1 + 22, y1 + 68, x2 - 22, y1 + 144),
        "技术｜",
        tech,
        label_font,
        body_font,
        "#0f766e",
        "#2b4253",
        fill="#eefaf6",
    )
    _draw_labeled_wrapped_line(
        draw,
        (x1 + 22, y1 + 154, x2 - 22, y1 + 230),
        "\u4ea7\u54c1\uff5c",
        business,
        label_font,
        body_font,
        "#256f8f",
        "#587080",
        fill="#eef7fb",
    )


def _draw_labeled_wrapped_line(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    label: str,
    text: str,
    label_font: ImageFont.ImageFont,
    body_font: ImageFont.ImageFont,
    label_color: str,
    body_color: str,
    fill: str,
) -> None:
    x1, y1, x2, y2 = box
    draw.rounded_rectangle(box, radius=15, fill=fill, outline="#dbecef")
    label_x = x1 + 12
    text_x = x1 + 70
    line_gap = 22
    text_y = y1 + max(6, ((y2 - y1) - line_gap * 3) // 2 + 1)
    label_y = y1 + max(8, ((y2 - y1) - int(getattr(label_font, "size", 15))) // 2 - 1)
    draw.text((label_x, label_y), label, fill=label_color, font=label_font)
    lines = _wrap_text_pixels(draw, text, body_font, max_width=x2 - text_x - 14, max_lines=3)
    for index, line in enumerate(lines):
        draw.text((text_x, text_y + index * line_gap), line, fill=body_color, font=body_font)


def _draw_repo_stats_legend(draw: ImageDraw.ImageDraw, xy: tuple[int, int], font: ImageFont.ImageFont) -> None:
    x, y = xy
    draw.rounded_rectangle((x, y - 5, x + 226, y + 30), radius=16, fill="#eaf8f4", outline="#d1eee6")
    draw.text((x + 14, y), "★ 收藏数", fill="#0f766e", font=font)
    draw.text((x + 112, y), "Fork 复用数", fill="#256f8f", font=font)


def _draw_repo_stats_badge(draw: ImageDraw.ImageDraw, xy: tuple[int, int], repo: dict, font: ImageFont.ImageFont) -> None:
    x, y = xy
    draw.rounded_rectangle((x, y, x + 178, y + 27), radius=13, fill="#e8f8f3", outline="#c8ece2")
    draw.text((x + 10, y + 4), _repo_stats_text(repo), fill="#0f766e", font=font)


def _draw_heatmap(draw: ImageDraw.ImageDraw, heatmap: list[dict], box: tuple[int, int, int, int], fonts: tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]) -> None:
    label_font, body_font, tiny_font = fonts
    x1, y1, _, _ = box
    draw.text((x1 + 22, y1 + 26), "AI方向热力图", fill="#13212d", font=label_font)
    labels_x = x1 + 142
    for label, x in zip(["今", "周", "月"], [labels_x, labels_x + 42, labels_x + 84]):
        draw.text((x + 13, y1 + 56), label, fill="#607080", font=tiny_font)

    y = y1 + 82
    for row in _normalized_heatmap_rows(heatmap):
        draw.text((x1 + 22, y + 3), row["label"], fill="#294252", font=tiny_font)
        _draw_heat_pill(draw, (labels_x, y, labels_x + 126, y + 22), row["cells"], tiny_font)
        y += 36


def _draw_history_box(draw: ImageDraw.ImageDraw, trend: dict, box: tuple[int, int, int, int], fonts: tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]) -> None:
    label_font, body_font, summary_font = fonts
    x1, y1, x2, y2 = box
    draw.text((x1 + 22, y1 + 26), "历史分析", fill="#13212d", font=label_font)
    title = str(trend.get("title") or "历史不足")
    summary = str(trend.get("summary") or "历史样本不足，当前仅展示今日快照。")
    draw.rounded_rectangle((x1 + 22, y1 + 62, x2 - 22, y1 + 94), radius=14, fill="#eaf8f4", outline="#d1eee6")
    title_x = x1 + 36
    title_max_w = x2 - title_x - 34
    title_line = (_wrap_text_pixels(draw, title, body_font, max_width=title_max_w, max_lines=1) or [title])[0]
    draw.text((title_x, y1 + 70), title_line, fill="#0f766e", font=body_font)

    text_x = x1 + 24
    text_y = y1 + 116
    line_gap = 23
    max_lines = max(4, (y2 - text_y - 22) // line_gap)
    lines = _wrap_text_pixels(
        draw,
        _compact_history_summary(summary),
        summary_font,
        max_width=x2 - text_x - 24,
        max_lines=max_lines,
    )
    for index, line in enumerate(lines):
        draw.text((text_x, text_y + index * line_gap), line, fill="#587080", font=summary_font)


def _draw_heat_pill(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], cells: list[dict], font: ImageFont.ImageFont) -> None:
    x1, y1, x2, y2 = box
    segment_w = (x2 - x1) // 3
    normalized = list(cells or [])[:3]
    while len(normalized) < 3:
        normalized.append({"count": 0, "level": 0})
    draw.rounded_rectangle(box, radius=11, fill=_heat_color(min(4, int(normalized[0].get("level") or 0))))
    for index, cell in enumerate(normalized):
        level = min(4, int(cell.get("level") or 0))
        sx = x1 + index * segment_w
        ex = x1 + (index + 1) * segment_w if index < 2 else x2
        if index == 0:
            draw.rounded_rectangle((sx, y1, ex + 11, y2), radius=11, fill=_heat_color(level))
            draw.rectangle((ex - 1, y1, ex + 11, y2), fill=_heat_color(level))
        elif index == 2:
            draw.rounded_rectangle((sx - 11, y1, ex, y2), radius=11, fill=_heat_color(level))
            draw.rectangle((sx - 11, y1, sx + 1, y2), fill=_heat_color(level))
        else:
            draw.rectangle((sx, y1, ex, y2), fill=_heat_color(level))
        draw.text((sx + 16, y1 + 4), str(cell.get("count", 0)), fill=_heat_text(level), font=font)
        if index < 2:
            draw.line((ex, y1 + 3, ex, y2 - 3), fill="#ffffff75", width=1)
    draw.rounded_rectangle(box, radius=11, outline="#d9ece8", width=1)


def _normalized_heatmap_rows(heatmap: list[dict]) -> list[dict]:
    order = ["Agent 训练", "Skill / Plugin", "代码图谱", "企业 RAG", "数据安全", "资源调度", "测试上线"]
    by_label = {}
    for row in heatmap:
        label = _short_direction_label(row.get("direction", ""))
        if label in order and label not in by_label:
            by_label[label] = {"label": label, "cells": row.get("cells") or []}
    return [by_label.get(label, {"label": label, "cells": []}) for label in order]


def _short_direction_label(value: str) -> str:
    text = str(value)
    lowered = text.lower()
    if "agent" in lowered:
        return "Agent 训练"
    if "skill" in text or "plugin" in lowered or "技能" in text:
        return "Skill / Plugin"
    if "代码" in text or "code" in lowered or "图谱" in text:
        return "代码图谱"
    if "rag" in lowered or "知识库" in text or "企业" in text:
        return "企业 RAG"
    if "安全" in text or "私有" in text or "privacy" in lowered:
        return "数据安全"
    if "资源" in text or "调度" in text or "worker" in lowered:
        return "资源调度"
    if "测试" in text or "上线" in text or "workflow" in lowered:
        return "测试上线"
    return text


def _repo_stats_text(repo: dict) -> str:
    stars = _format_repo_count(repo.get("stargazers_count"), repo.get("stars_text"))
    forks = _format_repo_count(repo.get("forks_count"), repo.get("forks_text"))
    return f"★ {stars}  Fork {forks}"


def _format_repo_count(value: object, fallback_text: object = None) -> str:
    number = _coerce_count(value)
    if number is not None:
        return _compact_count(number)
    fallback = str(fallback_text or "").strip()
    if fallback:
        return fallback
    return "-"


def _coerce_count(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return max(0, number)


def _compact_count(value: int) -> str:
    if value >= 1_000_000:
        return _compact_suffix(value, 1_000_000, "m")
    if value >= 1_000:
        return _compact_suffix(value, 1_000, "k")
    return str(value)


def _compact_suffix(value: int, divisor: int, suffix: str) -> str:
    compact = f"{value / divisor:.1f}".rstrip("0").rstrip(".")
    return f"{compact}{suffix}"


def _hero_subtitle(value: str) -> str:
    sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])", value) if part.strip()]
    return "".join(sentences[:2]) if sentences else value[:140]


def _png_line(value: str, fallback: str) -> str:
    sentence = _complete_sentence(_remove_report_tone(value))
    if not sentence or len(sentence) > PNG_SENTENCE_LIMIT or "…" in sentence:
        sentence = _complete_sentence(_remove_report_tone(fallback))
    if not sentence:
        sentence = fallback
    return _ensure_sentence_end(sentence)


def _fallback_line(kind: str, repo: dict) -> str:
    if kind == "技术":
        keyword = repo.get("technical_keyword") or "核心能力"
        return f"聚焦 {keyword}，需要结合 README 和示例继续复核。"
    scenario = repo.get("business_scenario_keyword") or "AI Lab 观察场景"
    return f"适合进入 {scenario} 观察池，后续评估 PoC 价值。"


def _complete_sentence(value: str) -> str:
    value = " ".join(str(value or "").replace("…", "").split()).strip()
    if not value:
        return ""
    sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])", value) if part.strip()]
    if sentences:
        for sentence in sentences:
            if len(sentence) <= PNG_SENTENCE_LIMIT:
                return _ensure_sentence_end(sentence)
        return ""
    if len(value) <= PNG_SENTENCE_LIMIT:
        return _ensure_sentence_end(value)
    return ""


def _compact_history_summary(value: str) -> str:
    value = _remove_report_tone(str(value or ""))
    value = " ".join(value.replace("…", "").split()).strip()
    if not value:
        return "历史样本不足，当前仅展示今日快照。"
    sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])", value) if part.strip()]
    compact = "".join(sentences[:3]) if sentences else value
    if len(compact) <= 130:
        return _ensure_sentence_end(compact)
    fallback = sentences[0] if sentences and len(sentences[0]) <= 130 else "历史样本显示热点仍在变化，建议结合矩阵项目继续观察。"
    return _ensure_sentence_end(fallback)


def _ensure_sentence_end(value: str) -> str:
    value = str(value or "").strip().rstrip("；;，,、")
    if not value:
        return value
    if value[-1] not in "。！？.!?":
        value += "。"
    return value


def _remove_report_tone(value: str) -> str:
    replacements = {
        "映射至": "用于",
        "映射到": "用于",
        "可复现依据为": "证据是",
        "可复现依据是": "证据是",
        "覆盖": "面向",
        "支撑": "支持",
        "落地": "试点",
        "工作流": "流程",
    }
    for old, new in replacements.items():
        value = value.replace(old, new)
    return value


def _heat_color(level: int) -> str:
    return ["#e8f3f1", "#cff2e8", "#8edbcc", "#38bfae", "#0f8c7e"][level]


def _heat_text(level: int) -> str:
    return "#ffffff" if level >= 3 else "#315365"


def _shadowed_round_rect(image: Image.Image, box: tuple[int, int, int, int], radius: int, fill: str) -> None:
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    x1, y1, x2, y2 = box
    sdraw.rounded_rectangle((x1 + 4, y1 + 8, x2 + 4, y2 + 8), radius=radius, fill="#0f263616")
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(13)))
    ImageDraw.Draw(image).rounded_rectangle(box, radius=radius, fill=fill)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap_text(value: str, max_chars: int) -> list[str]:
    value = " ".join(str(value or "").split())
    if not value:
        return []
    lines = []
    while len(value) > max_chars:
        split_at = value.rfind(" ", 0, max_chars)
        if split_at < max_chars // 2:
            split_at = max_chars
        lines.append(value[:split_at].strip())
        value = value[split_at:].strip()
    if value:
        lines.append(value)
    return lines


def _wrap_text_pixels(
    draw: ImageDraw.ImageDraw,
    value: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int,
) -> list[str]:
    value = " ".join(str(value or "").split())
    if not value:
        return []

    lines: list[str] = []
    current = ""
    pending_space = False
    for token in _mixed_text_tokens(value):
        if token.isspace():
            pending_space = bool(current)
            continue
        separator = " " if pending_space and current and not _is_trailing_punctuation(token[0]) else ""
        candidate = current + separator + token
        if _text_width(draw, candidate, font) <= max_width or not current:
            current = candidate
            pending_space = False
            continue
        if _is_trailing_punctuation(token):
            current += token
            pending_space = False
            continue
        lines.append(current.strip())
        current = token.lstrip()
        pending_space = False
        if len(lines) >= max_lines - 1:
            break

    used = sum(len(line) for line in lines) + len(current)
    if len(lines) >= max_lines - 1 and used < len(value):
        current = (current + value[used:]).strip()
    if current:
        lines.append(current.strip())

    normalized: list[str] = []
    for line in lines[:max_lines]:
        if normalized and line and _is_trailing_punctuation(line[0]):
            normalized[-1] += line[0]
            line = line[1:].lstrip()
        if line:
            normalized.append(line)
    return normalized[:max_lines]


def _mixed_text_tokens(value: str) -> list[str]:
    return re.findall(r"\s+|[A-Za-z0-9][A-Za-z0-9_./+#:-]*|[^\s]", value)


def _text_width(draw: ImageDraw.ImageDraw, value: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), value, font=font)
    return box[2] - box[0]


def _is_trailing_punctuation(value: str) -> bool:
    return value in "，。！？；：、,.!?;:)]）】》"


def _first_sentence(value: str, limit: int = 90) -> str:
    value = " ".join(str(value or "").split())
    for marker in ["。", "！", "？", ".", "!", "?"]:
        if marker in value:
            value = value.split(marker, 1)[0] + marker
            break
    return _ensure_sentence_end(value[:limit] or "证据不足，需人工复核")


def _fit_repo_name(value: str, limit: int = 36) -> str:
    value = str(value or "")
    if len(value) <= limit:
        return value
    parts = value.split("/")
    if len(parts) == 2 and len(parts[1]) <= limit - 3:
        return parts[1]
    return value[:limit]
