"""Fetch and parse GitHub Trending repository lists."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import requests
from bs4 import BeautifulSoup


TRENDING_URL = "https://github.com/trending"
PERIODS = ("daily", "weekly", "monthly")


@dataclass(frozen=True)
class TrendingRepo:
    period: str
    rank: int
    owner: str
    name: str
    full_name: str
    html_url: str
    description: str | None = None
    language: str | None = None
    stars_text: str | None = None
    forks_text: str | None = None

    def to_dict(self) -> dict:
        return {
            "period": self.period,
            "rank": self.rank,
            "owner": self.owner,
            "name": self.name,
            "full_name": self.full_name,
            "html_url": self.html_url,
            "description": self.description,
            "language": self.language,
            "stars_text": self.stars_text,
            "forks_text": self.forks_text,
        }


def fetch_trending_period(
    period: str,
    top_n: int = 10,
    timeout_seconds: int = 20,
    user_agent: str = "github-trending-radar-skill/0.1",
) -> list[TrendingRepo]:
    """Fetch one GitHub Trending period."""
    if period not in PERIODS:
        raise ValueError(f"Unsupported period: {period}")

    response = requests.get(
        TRENDING_URL,
        params={"since": period},
        headers={
            "Accept": "text/html,application/xhtml+xml",
            "User-Agent": user_agent,
        },
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    return parse_trending_html(response.text, period=period, top_n=top_n)


def parse_trending_html(html: str, period: str, top_n: int = 10) -> list[TrendingRepo]:
    """Parse GitHub Trending HTML into repository entries."""
    soup = BeautifulSoup(html, "html.parser")
    repos: list[TrendingRepo] = []

    for article in soup.select("article.Box-row")[:top_n]:
        title_link = article.select_one("h2 a")
        if not title_link:
            continue

        href = title_link.get("href", "").strip()
        full_name = href.strip("/")
        if "/" not in full_name:
            continue

        owner, name = full_name.split("/", 1)
        description_tag = article.select_one("p")
        language_tag = article.select_one("[itemprop='programmingLanguage']")
        star_link = article.select_one(f"a[href='/{full_name}/stargazers']")
        fork_link = article.select_one(f"a[href='/{full_name}/forks']")

        repos.append(
            TrendingRepo(
                period=period,
                rank=len(repos) + 1,
                owner=owner.strip(),
                name=name.strip(),
                full_name=full_name.strip(),
                html_url=f"https://github.com/{full_name.strip()}",
                description=_clean_text(description_tag.get_text(" ", strip=True)) if description_tag else None,
                language=_clean_text(language_tag.get_text(" ", strip=True)) if language_tag else None,
                stars_text=_clean_text(star_link.get_text(" ", strip=True)) if star_link else None,
                forks_text=_clean_text(fork_link.get_text(" ", strip=True)) if fork_link else None,
            )
        )

    return repos


def fetch_all_trending(
    periods: Iterable[str] = PERIODS,
    top_n: int = 10,
    timeout_seconds: int = 20,
    user_agent: str = "github-trending-radar-skill/0.1",
) -> dict[str, list[dict]]:
    """Fetch all requested Trending periods."""
    return {
        period: [
            repo.to_dict()
            for repo in fetch_trending_period(
                period,
                top_n=top_n,
                timeout_seconds=timeout_seconds,
                user_agent=user_agent,
            )
        ]
        for period in periods
    }


def _clean_text(value: str) -> str:
    return " ".join(value.split())
