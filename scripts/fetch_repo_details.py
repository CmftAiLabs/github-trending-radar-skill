"""Fetch GitHub repository metadata and fallback signals."""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


README_MIN_CHARS = 400
MANIFEST_NAMES = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "go.mod",
    "Cargo.toml",
    "Dockerfile",
}
SOURCE_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt", ".swift"}
DOCKER_FILES = {"Dockerfile", "docker-compose.yml", "docker-compose.yaml"}
EVIDENCE_SNIPPET_EXTENSIONS = {".md", ".mdx", ".rst", ".txt"}


@dataclass
class GitHubClient:
    token: str | None = None
    timeout_seconds: int = 6
    user_agent: str = "github-trending-radar-skill/0.1"
    trust_env_proxy: bool = True

    def __post_init__(self) -> None:
        retry = Retry(
            total=3,
            connect=3,
            read=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session = requests.Session()
        self.session.trust_env = self.trust_env_proxy
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    @classmethod
    def from_env(
        cls,
        token_env: str = "GITHUB_TOKEN",
        timeout_seconds: int = 6,
        user_agent: str = "github-trending-radar-skill/0.1",
    ) -> "GitHubClient":
        return cls(
            token=os.environ.get(token_env),
            timeout_seconds=timeout_seconds,
            user_agent=user_agent,
        )

    def get_json(self, path_or_url: str, *, accept: str = "application/vnd.github+json") -> Any:
        response = self._request(path_or_url, accept=accept)
        response.raise_for_status()
        return response.json()

    def get_text(self, path_or_url: str, *, accept: str = "application/vnd.github.raw") -> str | None:
        response = self._request(path_or_url, accept=accept)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.text

    def _request(self, path_or_url: str, *, accept: str) -> requests.Response:
        url = path_or_url if path_or_url.startswith("http") else f"https://api.github.com{path_or_url}"
        headers = {
            "Accept": accept,
            "User-Agent": self.user_agent,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return self.session.get(url, headers=headers, timeout=self.timeout_seconds)


def fetch_repo_details(repo: dict, client: GitHubClient) -> dict:
    """Enrich a Trending repository dict with GitHub API details."""
    full_name = repo["full_name"]
    api_errors: list[dict] = []
    metadata = _safe_repo_metadata(full_name, client, api_errors)
    readme = _fetch_readme(full_name, client, api_errors)
    readme_chars = len((readme or "").strip())
    fallback_signals = fetch_lightweight_signals(full_name, client, api_errors)
    confidence = "high" if readme_chars >= README_MIN_CHARS else "low"

    return {
        **repo,
        "id": metadata.get("id"),
        "node_id": metadata.get("node_id"),
        "description": metadata.get("description") or repo.get("description"),
        "homepage": metadata.get("homepage"),
        "html_url": metadata.get("html_url") or repo.get("html_url"),
        "language": metadata.get("language") or repo.get("language"),
        "stargazers_count": metadata.get("stargazers_count", 0),
        "forks_count": metadata.get("forks_count", 0),
        "watchers_count": metadata.get("watchers_count", 0),
        "open_issues_count": metadata.get("open_issues_count", 0),
        "topics": metadata.get("topics") or [],
        "license": metadata.get("license"),
        "updated_at": metadata.get("updated_at"),
        "pushed_at": metadata.get("pushed_at"),
        "created_at": metadata.get("created_at"),
        "default_branch": metadata.get("default_branch"),
        "readme": readme,
        "readme_chars": readme_chars,
        "confidence": confidence,
        "fallback_signals": fallback_signals,
        "api_errors": api_errors,
        "details_stage": "lightweight",
    }


def fetch_repo_deep_details(repo: dict, client: GitHubClient) -> dict:
    """Add deeper evidence for repos selected for the executive matrix."""
    full_name = repo["full_name"]
    api_errors = list(repo.get("api_errors") or [])
    fallback = {**empty_fallback_signals(), **(repo.get("fallback_signals") or {})}
    deep = fetch_deep_signals(full_name, repo.get("default_branch") or "main", client, api_errors)
    deep_signal_keys = {"docs", "examples", "tests", "ci", "releases", "tags", "devcontainer"}
    merged = {
        **fallback,
        **{
            key: value
            for key, value in deep.items()
            if key in deep_signal_keys and value not in (None, [], {})
        },
    }
    return {**repo, "fallback_signals": merged, "api_errors": api_errors, "details_stage": "deep"}


def fetch_lightweight_signals(full_name: str, client: GitHubClient, api_errors: list[dict] | None = None) -> dict:
    """Always fetch cheap structure signals used by confidence scoring."""
    root_items = _safe_contents(full_name, "", client, api_errors)
    root_files = [item.get("name", "") for item in root_items if item.get("type") == "file"]
    root_dirs = [item.get("name", "") for item in root_items if item.get("type") == "dir"]
    manifests = _fetch_manifest_snippets(full_name, root_files, client, api_errors) if not _has_network_error(api_errors) else {}
    contributors = _fetch_contributors(full_name, client, api_errors) if not _has_network_error(api_errors) else _unknown_contributors()
    docker_files = [name for name in root_files if name in DOCKER_FILES]
    devcontainer = [name for name in root_dirs if name == ".devcontainer"]
    return _fallback_payload(
        root_files=root_files,
        root_dirs=root_dirs,
        manifests=manifests,
        source_tree_sample=_source_tree_from_root(root_files, root_dirs),
        contributors_count=contributors["count"],
        contributors_partial=contributors["partial"],
        top_contributors=contributors["top"],
        docker_files=docker_files,
        devcontainer=devcontainer,
    )


def fetch_deep_signals(
    full_name: str,
    default_branch: str,
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> dict:
    """Fetch deeper evidence only for matrix or high relevance repos."""
    if _has_network_error(api_errors):
        return empty_fallback_signals()
    docs_files = _list_dir_names(full_name, "docs", client, api_errors)
    examples_files = [] if _has_network_error(api_errors) else _list_dir_names(full_name, "examples", client, api_errors)
    docs_snippets = [] if _has_network_error(api_errors) else _fetch_file_snippets(full_name, docs_files, client, api_errors)
    examples_snippets = [] if _has_network_error(api_errors) else _fetch_file_snippets(full_name, examples_files, client, api_errors)
    test_files = [] if _has_network_error(api_errors) else _list_known_dirs(full_name, ["tests", "test", "__tests__"], client, api_errors)
    ci_files = [] if _has_network_error(api_errors) else _list_known_dirs(full_name, [".github/workflows", ".github"], client, api_errors)
    releases = [] if _has_network_error(api_errors) else _fetch_releases(full_name, client, api_errors)
    tags = [] if _has_network_error(api_errors) else _fetch_tags(full_name, client, api_errors)
    devcontainer = [] if _has_network_error(api_errors) else _list_dir_names(full_name, ".devcontainer", client, api_errors)
    return _fallback_payload(
        docs=docs_files,
        examples=examples_files,
        docs_snippets=docs_snippets,
        examples_snippets=examples_snippets,
        tests=test_files,
        ci=ci_files,
        releases=releases,
        tags=tags,
        devcontainer=devcontainer,
    )


def fetch_fallback_signals(
    full_name: str,
    default_branch: str,
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> dict:
    """Backward-compatible full fallback collection."""
    root_items = _safe_contents(full_name, "", client, api_errors)
    if _has_network_error(api_errors):
        return empty_fallback_signals()
    root_files = [item.get("name", "") for item in root_items if item.get("type") == "file"]
    root_dirs = [item.get("name", "") for item in root_items if item.get("type") == "dir"]

    docs_files = _list_dir_names(full_name, "docs", client, api_errors)
    if _has_network_error(api_errors):
        return _fallback_payload(root_files=root_files, root_dirs=root_dirs, docs=docs_files)
    examples_files = _list_dir_names(full_name, "examples", client, api_errors)
    if _has_network_error(api_errors):
        return _fallback_payload(root_files=root_files, root_dirs=root_dirs, docs=docs_files, examples=examples_files)
    test_files = _list_known_dirs(full_name, ["tests", "test", "__tests__"], client, api_errors)
    if _has_network_error(api_errors):
        return _fallback_payload(root_files=root_files, root_dirs=root_dirs, docs=docs_files, examples=examples_files, tests=test_files)
    ci_files = _list_known_dirs(full_name, [".github/workflows", ".github"], client, api_errors)
    if _has_network_error(api_errors):
        return _fallback_payload(
            root_files=root_files,
            root_dirs=root_dirs,
            docs=docs_files,
            examples=examples_files,
            tests=test_files,
            ci=ci_files,
        )
    manifests = _fetch_manifest_snippets(full_name, root_files, client, api_errors)
    if _has_network_error(api_errors):
        return _fallback_payload(
            root_files=root_files,
            root_dirs=root_dirs,
            docs=docs_files,
            examples=examples_files,
            tests=test_files,
            ci=ci_files,
            manifests=manifests,
        )
    source_tree = _source_tree_from_root(root_files, root_dirs)
    releases = _fetch_releases(full_name, client, api_errors)
    tags = _fetch_tags(full_name, client, api_errors)
    contributors = _fetch_contributors(full_name, client, api_errors)
    docker_files = [name for name in root_files if name in DOCKER_FILES]
    devcontainer = _list_dir_names(full_name, ".devcontainer", client)

    return {
        "root_files": root_files[:80],
        "root_dirs": root_dirs[:80],
        "docs": docs_files[:40],
        "examples": examples_files[:40],
        "manifests": manifests,
        "source_tree_sample": source_tree[:80],
        "tests": test_files[:40],
        "ci": ci_files[:40],
        "releases": releases[:5],
        "tags": tags[:5],
        "contributors_count": contributors["count"],
        "contributors_partial": contributors["partial"],
        "top_contributors": contributors["top"],
        "docker_files": docker_files,
        "devcontainer": devcontainer[:20],
    }


def empty_fallback_signals() -> dict:
    return _fallback_payload()


def _fallback_payload(
    *,
    root_files: list[str] | None = None,
    root_dirs: list[str] | None = None,
    docs: list[str] | None = None,
    examples: list[str] | None = None,
    manifests: dict[str, str] | None = None,
    source_tree_sample: list[str] | None = None,
    tests: list[str] | None = None,
    ci: list[str] | None = None,
    releases: list[dict] | None = None,
    tags: list[dict] | None = None,
    contributors_count: int | None = None,
    contributors_partial: bool = True,
    top_contributors: list[dict] | None = None,
    docker_files: list[str] | None = None,
    devcontainer: list[str] | None = None,
    docs_snippets: list[str] | None = None,
    examples_snippets: list[str] | None = None,
) -> dict:
    return {
        "root_files": (root_files or [])[:80],
        "root_dirs": (root_dirs or [])[:80],
        "docs": (docs or [])[:40],
        "examples": (examples or [])[:40],
        "manifests": manifests or {},
        "source_tree_sample": (source_tree_sample or [])[:80],
        "tests": (tests or [])[:40],
        "ci": (ci or [])[:40],
        "releases": (releases or [])[:5],
        "tags": (tags or [])[:5],
        "contributors_count": contributors_count,
        "contributors_partial": contributors_partial,
        "top_contributors": top_contributors or [],
        "docker_files": docker_files or [],
        "devcontainer": (devcontainer or [])[:20],
        "docs_snippets": (docs_snippets or [])[:5],
        "examples_snippets": (examples_snippets or [])[:5],
    }


def _safe_repo_metadata(full_name: str, client: GitHubClient, api_errors: list[dict]) -> dict:
    try:
        return client.get_json(f"/repos/{full_name}")
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status == 403:
            api_errors.append(_api_error("metadata", status, exc.response))
            return {}
        if status == 404:
            api_errors.append(_api_error("metadata", status, exc.response))
            return {}
        raise
    except requests.RequestException as exc:
        api_errors.append(_request_error("metadata", exc))
        return {}


def _fetch_readme(full_name: str, client: GitHubClient, api_errors: list[dict] | None = None) -> str | None:
    try:
        return client.get_text(f"/repos/{full_name}/readme")
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status in {403, 404}:
            if api_errors is not None:
                api_errors.append(_api_error("readme", status, exc.response))
            return None
        raise
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error("readme", exc))
        return None


def _safe_contents(
    full_name: str,
    path: str,
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> list[dict]:
    try:
        data = client.get_json(f"/repos/{full_name}/contents/{path}")
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code in {403, 404, 409}:
            if api_errors is not None and exc.response.status_code == 403:
                api_errors.append(_api_error(f"contents:{path or '/'}", exc.response.status_code, exc.response))
            return []
        raise
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error(f"contents:{path or '/'}", exc))
        return []
    return data if isinstance(data, list) else []


def _list_dir_names(
    full_name: str,
    path: str,
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> list[str]:
    return [item.get("path") or item.get("name", "") for item in _safe_contents(full_name, path, client, api_errors)]


def _list_known_dirs(
    full_name: str,
    paths: list[str],
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> list[str]:
    names: list[str] = []
    for path in paths:
        names.extend(_list_dir_names(full_name, path, client, api_errors))
    return names


def _fetch_manifest_snippets(
    full_name: str,
    root_files: list[str],
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> dict[str, str]:
    snippets: dict[str, str] = {}
    for name in root_files:
        if name not in MANIFEST_NAMES:
            continue
        try:
            item = client.get_json(f"/repos/{full_name}/contents/{name}")
        except requests.HTTPError as exc:
            if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
                api_errors.append(_api_error(f"manifest:{name}", exc.response.status_code, exc.response))
            continue
        except requests.RequestException as exc:
            if api_errors is not None:
                api_errors.append(_request_error(f"manifest:{name}", exc))
            continue
        content = item.get("content") if isinstance(item, dict) else None
        if not content:
            continue
        try:
            decoded = base64.b64decode(content).decode("utf-8", errors="replace")
        except ValueError:
            continue
        snippets[name] = decoded[:2000]
    return snippets


def _fetch_file_snippets(
    full_name: str,
    paths: list[str],
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> list[str]:
    snippets: list[str] = []
    for path in paths:
        if len(snippets) >= 5:
            break
        if not any(path.lower().endswith(ext) for ext in EVIDENCE_SNIPPET_EXTENSIONS):
            continue
        try:
            text = client.get_text(f"/repos/{full_name}/contents/{path}")
        except requests.HTTPError as exc:
            if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
                api_errors.append(_api_error(f"evidence:{path}", exc.response.status_code, exc.response))
            continue
        except requests.RequestException as exc:
            if api_errors is not None:
                api_errors.append(_request_error(f"evidence:{path}", exc))
            continue
        if text:
            snippets.append(text[:1500])
    return snippets


def _fetch_source_tree(
    full_name: str,
    default_branch: str,
    client: GitHubClient,
    api_errors: list[dict] | None = None,
) -> list[str]:
    try:
        data = client.get_json(f"/repos/{full_name}/git/trees/{default_branch}?recursive=1")
    except requests.HTTPError as exc:
        if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
            api_errors.append(_api_error("source_tree", exc.response.status_code, exc.response))
        return []
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error("source_tree", exc))
        return []
    tree = data.get("tree", []) if isinstance(data, dict) else []
    paths = [
        node.get("path", "")
        for node in tree
        if node.get("type") == "blob" and _looks_like_source(node.get("path", ""))
    ]
    return paths


def _source_tree_from_root(root_files: list[str], root_dirs: list[str]) -> list[str]:
    source_files = [path for path in root_files if _looks_like_source(path)]
    likely_source_dirs = [
        path
        for path in root_dirs
        if path in {"src", "app", "lib", "packages", "server", "client", "cmd", "internal", "pkg"}
    ]
    return [*source_files, *likely_source_dirs]


def _fetch_releases(full_name: str, client: GitHubClient, api_errors: list[dict] | None = None) -> list[dict]:
    try:
        releases = client.get_json(f"/repos/{full_name}/releases?per_page=5")
    except requests.HTTPError as exc:
        if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
            api_errors.append(_api_error("releases", exc.response.status_code, exc.response))
        return []
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error("releases", exc))
        return []
    if not isinstance(releases, list):
        return []
    return [
        {
            "name": release.get("name") or release.get("tag_name"),
            "tag_name": release.get("tag_name"),
            "published_at": release.get("published_at"),
        }
        for release in releases
    ]


def _fetch_tags(full_name: str, client: GitHubClient, api_errors: list[dict] | None = None) -> list[dict]:
    try:
        tags = client.get_json(f"/repos/{full_name}/tags?per_page=5")
    except requests.HTTPError as exc:
        if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
            api_errors.append(_api_error("tags", exc.response.status_code, exc.response))
        return []
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error("tags", exc))
        return []
    if not isinstance(tags, list):
        return []
    return [{"name": tag.get("name"), "commit_sha": (tag.get("commit") or {}).get("sha")} for tag in tags]


def _fetch_contributors(full_name: str, client: GitHubClient, api_errors: list[dict] | None = None) -> dict:
    if not hasattr(client, "_request"):
        return _unknown_contributors()
    try:
        response = client._request(f"/repos/{full_name}/contributors?per_page=5", accept="application/vnd.github+json")
        if response.status_code == 403:
            if api_errors is not None:
                api_errors.append(_api_error("contributors", response.status_code, response))
            return _unknown_contributors()
        response.raise_for_status()
    except requests.HTTPError as exc:
        if api_errors is not None and exc.response is not None and exc.response.status_code == 403:
            api_errors.append(_api_error("contributors", exc.response.status_code, exc.response))
        return _unknown_contributors()
    except requests.RequestException as exc:
        if api_errors is not None:
            api_errors.append(_request_error("contributors", exc))
        return _unknown_contributors()

    contributors = response.json() if response.text else []
    if not isinstance(contributors, list):
        contributors = []
    top = [
        {
            "login": item.get("login"),
            "contributions": item.get("contributions", 0),
            "type": item.get("type"),
        }
        for item in contributors[:5]
        if item.get("login")
    ]
    return {"count": _contributors_count_from_link(response.headers.get("Link"), len(contributors)), "top": top, "partial": False}


def _unknown_contributors() -> dict:
    return {"count": None, "top": [], "partial": True}


def _contributors_count_from_link(link_header: str | None, fallback: int) -> int:
    if not link_header:
        return fallback
    for part in link_header.split(","):
        if 'rel="last"' not in part:
            continue
        marker = "page="
        if marker not in part:
            continue
        tail = part.split(marker, 1)[1]
        number = ""
        for char in tail:
            if char.isdigit():
                number += char
            else:
                break
        if number:
            return int(number)
    return fallback


def _looks_like_source(path: str) -> bool:
    return any(path.endswith(ext) for ext in SOURCE_EXTENSIONS)


def _api_error(scope: str, status: int | None, response: requests.Response | None) -> dict:
    retry_after = None
    reset_at = None
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        reset_header = response.headers.get("X-RateLimit-Reset")
        if reset_header:
            reset_at = reset_header
    return {
        "scope": scope,
        "status": status,
        "message": "GitHub API rate limit or permission block; partial data returned." if status == 403 else "GitHub API item unavailable.",
        "retry_after": retry_after,
        "rate_limit_reset": reset_at,
    }


def _request_error(scope: str, exc: requests.RequestException) -> dict:
    return {
        "scope": scope,
        "status": None,
        "message": f"GitHub API request failed; partial data returned: {exc.__class__.__name__}",
        "retry_after": None,
        "rate_limit_reset": None,
    }


def _has_network_error(api_errors: list[dict] | None) -> bool:
    return any(error.get("status") is None for error in api_errors or [])
