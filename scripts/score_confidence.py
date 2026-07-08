"""Score evidence quality and engineering completeness."""

from __future__ import annotations

from datetime import datetime, timezone

from scripts.extract_keywords import extract_readme_headings


MANIFEST_HINTS = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "go.mod",
    "Cargo.toml",
    "Dockerfile",
}


def score_confidence(repo: dict, now: datetime | None = None) -> dict:
    """Return numeric confidence score from evidence, structure, and traceability."""
    now = now or datetime.now(timezone.utc)
    fallback = repo.get("fallback_signals") or {}
    readme = repo.get("readme") or ""
    readme_chars = len(readme.strip())
    headings = extract_readme_headings(readme)
    root_files = set(fallback.get("root_files") or [])
    manifests = set((fallback.get("manifests") or {}).keys()) | (root_files & MANIFEST_HINTS)

    evidence = 0
    if readme_chars >= 1500:
        evidence += 18
    elif readme_chars >= 400:
        evidence += 12
    elif readme_chars > 0:
        evidence += 5
    if headings:
        evidence += min(8, len(headings) * 2)
    if repo.get("description"):
        evidence += 3
    if repo.get("topics"):
        evidence += 3
    if fallback.get("docs"):
        evidence += 4
    if fallback.get("examples"):
        evidence += 4
    evidence = min(evidence, 40)

    structure = 0
    if manifests:
        structure += 10
    if fallback.get("tests"):
        structure += 8
    if fallback.get("ci"):
        structure += 7
    if fallback.get("docker_files") or fallback.get("devcontainer") or "Dockerfile" in root_files:
        structure += 5
    if fallback.get("source_tree_sample"):
        structure += 5
    structure = min(structure, 35)

    maintenance = 0
    if repo.get("license"):
        maintenance += 5
    if fallback.get("releases") or fallback.get("tags"):
        maintenance += 5
    if (fallback.get("contributors_count") or 0) > 0:
        maintenance += 5
    if _recently_updated(repo.get("updated_at") or repo.get("pushed_at"), now):
        maintenance += 7
    if repo.get("homepage") or fallback.get("docs") or repo.get("open_issues_count", 0) >= 0:
        maintenance += 3
    maintenance = min(maintenance, 25)

    total = min(100, evidence + structure + maintenance)
    return {
        "score": total,
        "level": _level(total),
        "level_label": _level_label(total),
        "breakdown": {
            "evidence_completeness": evidence,
            "engineering_structure": structure,
            "maintenance_traceability": maintenance,
        },
    }


def _recently_updated(value: str | None, now: datetime) -> bool:
    if not value:
        return False
    normalized = value.replace("Z", "+00:00")
    try:
        updated = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    return (now - updated).days <= 120


def _level(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 50:
        return "medium"
    return "low"


def _level_label(score: int) -> str:
    if score >= 80:
        return "证据充分"
    if score >= 50:
        return "证据一般"
    return "证据不足"
