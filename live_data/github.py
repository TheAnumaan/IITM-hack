"""
GitHub Data Fetchers

Production-ready fetchers for GitHub:
- Repository information
- Code search
- Issues and PRs
- Trending repositories
- User profiles
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging
import re

from .base import DataFetcher, FetchResult, DataSource

logger = logging.getLogger(__name__)


@dataclass
class Repository:
    """GitHub repository data."""
    id: int
    name: str
    full_name: str
    description: str
    url: str
    html_url: str
    owner: str
    stars: int
    forks: int
    watchers: int
    language: Optional[str]
    topics: List[str]
    created_at: datetime
    updated_at: datetime
    pushed_at: datetime
    open_issues: int
    license: Optional[str]
    is_fork: bool
    default_branch: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "full_name": self.full_name,
            "description": self.description,
            "url": self.url,
            "html_url": self.html_url,
            "owner": self.owner,
            "stars": self.stars,
            "forks": self.forks,
            "watchers": self.watchers,
            "language": self.language,
            "topics": self.topics,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "pushed_at": self.pushed_at.isoformat(),
            "open_issues": self.open_issues,
            "license": self.license,
            "is_fork": self.is_fork,
            "default_branch": self.default_branch,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        return (
            f"{self.full_name}: {self.description or 'No description'}. "
            f"Stars: {self.stars}, Forks: {self.forks}, Language: {self.language or 'Unknown'}"
        )


@dataclass
class Issue:
    """GitHub issue data."""
    id: int
    number: int
    title: str
    body: str
    state: str
    author: str
    labels: List[str]
    created_at: datetime
    updated_at: datetime
    comments: int
    html_url: str
    is_pull_request: bool
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "title": self.title,
            "body": self.body[:500] if self.body else "",
            "state": self.state,
            "author": self.author,
            "labels": self.labels,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "comments": self.comments,
            "html_url": self.html_url,
            "is_pull_request": self.is_pull_request,
        }


class GitHubFetcher(DataFetcher):
    """
    Fetcher for GitHub API v3 (REST).
    
    Works with or without authentication.
    
    Rate limits:
    - Without auth: 60 requests/hour
    - With token: 5000 requests/hour
    """
    
    source_name = "github"
    data_type = DataSource.CODE
    BASE_URL = "https://api.github.com"
    
    def __init__(self, token: Optional[str] = None, **kwargs):
        # Adjust rate limit based on authentication
        rate_limit = 1.0 if token else 0.015  # ~60/hour without auth
        
        super().__init__(
            api_key=token,
            rate_limit=rate_limit,
            cache_ttl=300,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return True  # Works without token (with lower rate limit)
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "AgenticCopilot/1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"token {self.api_key}"
        return headers
    
    async def fetch(
        self,
        endpoint: str = "repo",
        owner: Optional[str] = None,
        repo: Optional[str] = None,
        query: Optional[str] = None,
        **kwargs
    ) -> FetchResult:
        """
        Fetch GitHub data.
        
        Args:
            endpoint: repo, search_repos, search_code, issues, user, events
            owner: Repository owner
            repo: Repository name
            query: Search query
        """
        headers = self._get_headers()
        
        if endpoint == "repo" and owner and repo:
            url = f"{self.BASE_URL}/repos/{owner}/{repo}"
            result = await self._make_request(url, headers=headers)
            
            if result.success:
                parsed = self._parse_repo(result.data)
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=parsed.to_dict(),
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint},
                )
        
        elif endpoint == "search_repos" and query:
            url = f"{self.BASE_URL}/search/repositories"
            params = {
                "q": query,
                "sort": kwargs.get("sort", "stars"),
                "order": kwargs.get("order", "desc"),
                "per_page": kwargs.get("per_page", 30),
            }
            result = await self._make_request(url, headers=headers, params=params)
            
            if result.success:
                repos = [self._parse_repo(r).to_dict() for r in result.data.get("items", [])]
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=repos,
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={
                        "endpoint": endpoint,
                        "total_count": result.data.get("total_count"),
                    },
                )
        
        elif endpoint == "search_code" and query:
            url = f"{self.BASE_URL}/search/code"
            params = {
                "q": query,
                "per_page": kwargs.get("per_page", 30),
            }
            result = await self._make_request(url, headers=headers, params=params)
            
            if result.success:
                code_results = [
                    {
                        "name": item.get("name"),
                        "path": item.get("path"),
                        "sha": item.get("sha"),
                        "url": item.get("html_url"),
                        "repository": item.get("repository", {}).get("full_name"),
                        "score": item.get("score"),
                    }
                    for item in result.data.get("items", [])
                ]
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=code_results,
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint, "total_count": result.data.get("total_count")},
                )
        
        elif endpoint == "issues" and owner and repo:
            url = f"{self.BASE_URL}/repos/{owner}/{repo}/issues"
            params = {
                "state": kwargs.get("state", "open"),
                "per_page": kwargs.get("per_page", 30),
                "sort": kwargs.get("sort", "updated"),
            }
            result = await self._make_request(url, headers=headers, params=params)
            
            if result.success:
                issues = [self._parse_issue(i).to_dict() for i in result.data]
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=issues,
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint, "count": len(issues)},
                )
        
        elif endpoint == "user":
            username = kwargs.get("username") or owner
            if not username:
                return FetchResult(
                    success=False,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=None,
                    error="Username required",
                )
            
            url = f"{self.BASE_URL}/users/{username}"
            result = await self._make_request(url, headers=headers)
            
            if result.success:
                user = result.data
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data={
                        "login": user.get("login"),
                        "name": user.get("name"),
                        "bio": user.get("bio"),
                        "company": user.get("company"),
                        "location": user.get("location"),
                        "blog": user.get("blog"),
                        "public_repos": user.get("public_repos"),
                        "followers": user.get("followers"),
                        "following": user.get("following"),
                        "created_at": user.get("created_at"),
                        "html_url": user.get("html_url"),
                    },
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint},
                )
        
        elif endpoint == "events":
            if owner and repo:
                url = f"{self.BASE_URL}/repos/{owner}/{repo}/events"
            elif owner:
                url = f"{self.BASE_URL}/users/{owner}/events/public"
            else:
                url = f"{self.BASE_URL}/events"
            
            result = await self._make_request(url, headers=headers)
            
            if result.success:
                events = [
                    {
                        "id": e.get("id"),
                        "type": e.get("type"),
                        "actor": e.get("actor", {}).get("login"),
                        "repo": e.get("repo", {}).get("name"),
                        "created_at": e.get("created_at"),
                        "payload_action": e.get("payload", {}).get("action"),
                    }
                    for e in result.data[:30]
                ]
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=events,
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint},
                )
        
        elif endpoint == "readme" and owner and repo:
            url = f"{self.BASE_URL}/repos/{owner}/{repo}/readme"
            result = await self._make_request(url, headers=headers)
            
            if result.success:
                import base64
                content = result.data.get("content", "")
                try:
                    decoded = base64.b64decode(content).decode("utf-8")
                except:
                    decoded = content
                
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data={
                        "name": result.data.get("name"),
                        "path": result.data.get("path"),
                        "content": decoded,
                        "html_url": result.data.get("html_url"),
                    },
                    cached=result.cached,
                    request_duration_ms=result.request_duration_ms,
                    metadata={"endpoint": endpoint},
                )
        
        return FetchResult(
            success=False,
            source=self.source_name,
            data_type=self.data_type,
            data=None,
            error=f"Invalid endpoint or missing parameters: {endpoint}",
        )
    
    def _parse_repo(self, data: Dict) -> Repository:
        """Parse repository data."""
        def parse_dt(s):
            if s:
                return datetime.fromisoformat(s.replace("Z", "+00:00"))
            return datetime.now()
        
        return Repository(
            id=data.get("id", 0),
            name=data.get("name", ""),
            full_name=data.get("full_name", ""),
            description=data.get("description") or "",
            url=data.get("url", ""),
            html_url=data.get("html_url", ""),
            owner=data.get("owner", {}).get("login", ""),
            stars=data.get("stargazers_count", 0),
            forks=data.get("forks_count", 0),
            watchers=data.get("watchers_count", 0),
            language=data.get("language"),
            topics=data.get("topics", []),
            created_at=parse_dt(data.get("created_at")),
            updated_at=parse_dt(data.get("updated_at")),
            pushed_at=parse_dt(data.get("pushed_at")),
            open_issues=data.get("open_issues_count", 0),
            license=data.get("license", {}).get("name") if data.get("license") else None,
            is_fork=data.get("fork", False),
            default_branch=data.get("default_branch", "main"),
        )
    
    def _parse_issue(self, data: Dict) -> Issue:
        """Parse issue data."""
        def parse_dt(s):
            if s:
                return datetime.fromisoformat(s.replace("Z", "+00:00"))
            return datetime.now()
        
        return Issue(
            id=data.get("id", 0),
            number=data.get("number", 0),
            title=data.get("title", ""),
            body=data.get("body") or "",
            state=data.get("state", ""),
            author=data.get("user", {}).get("login", ""),
            labels=[l.get("name") for l in data.get("labels", [])],
            created_at=parse_dt(data.get("created_at")),
            updated_at=parse_dt(data.get("updated_at")),
            comments=data.get("comments", 0),
            html_url=data.get("html_url", ""),
            is_pull_request="pull_request" in data,
        )
    
    # Convenience methods
    
    async def get_repo(self, owner: str, repo: str) -> FetchResult:
        """Get repository information."""
        return await self.fetch(endpoint="repo", owner=owner, repo=repo)
    
    async def search_repos(self, query: str, per_page: int = 30) -> FetchResult:
        """Search repositories."""
        return await self.fetch(endpoint="search_repos", query=query, per_page=per_page)
    
    async def search_code(self, query: str, per_page: int = 30) -> FetchResult:
        """Search code."""
        return await self.fetch(endpoint="search_code", query=query, per_page=per_page)
    
    async def get_issues(self, owner: str, repo: str, state: str = "open") -> FetchResult:
        """Get repository issues."""
        return await self.fetch(endpoint="issues", owner=owner, repo=repo, state=state)
    
    async def get_user(self, username: str) -> FetchResult:
        """Get user profile."""
        return await self.fetch(endpoint="user", username=username)
    
    async def get_readme(self, owner: str, repo: str) -> FetchResult:
        """Get repository README."""
        return await self.fetch(endpoint="readme", owner=owner, repo=repo)


class GitHubTrendsFetcher(DataFetcher):
    """
    Fetcher for GitHub Trending.
    
    Uses GitHub's trending page (unofficial).
    Also uses GitHub API for search-based trending.
    """
    
    source_name = "github_trends"
    data_type = DataSource.CODE
    BASE_URL = "https://api.github.com"
    
    def __init__(self, token: Optional[str] = None, **kwargs):
        super().__init__(
            api_key=token,
            rate_limit=0.5,
            cache_ttl=3600,  # Cache trends for 1 hour
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return True
    
    async def fetch(
        self,
        language: Optional[str] = None,
        since: str = "daily",
        **kwargs
    ) -> FetchResult:
        """
        Get trending repositories.
        
        Args:
            language: Programming language filter
            since: daily, weekly, monthly
        """
        # Use search API to find recently created repos with high stars
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "AgenticCopilot/1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"token {self.api_key}"
        
        # Build query
        days = {"daily": 1, "weekly": 7, "monthly": 30}.get(since, 7)
        date_threshold = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        query = f"created:>{date_threshold}"
        if language:
            query += f" language:{language}"
        
        params = {
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": 30,
        }
        
        url = f"{self.BASE_URL}/search/repositories"
        result = await self._make_request(url, headers=headers, params=params)
        
        if result.success:
            repos = []
            for item in result.data.get("items", []):
                repos.append({
                    "rank": len(repos) + 1,
                    "name": item.get("name"),
                    "full_name": item.get("full_name"),
                    "description": item.get("description"),
                    "html_url": item.get("html_url"),
                    "stars": item.get("stargazers_count"),
                    "forks": item.get("forks_count"),
                    "language": item.get("language"),
                    "topics": item.get("topics", []),
                    "created_at": item.get("created_at"),
                    "owner": item.get("owner", {}).get("login"),
                })
            
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=repos,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "language": language,
                    "since": since,
                    "count": len(repos),
                },
            )
        
        return result
    
    async def get_trending(
        self,
        language: Optional[str] = None,
        since: str = "weekly",
    ) -> FetchResult:
        """Get trending repositories."""
        return await self.fetch(language=language, since=since)
    
    async def get_trending_by_language(
        self,
        languages: List[str],
        since: str = "weekly",
    ) -> FetchResult:
        """Get trending repos for multiple languages."""
        tasks = [
            self.fetch(language=lang, since=since)
            for lang in languages
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        all_repos = []
        for lang, result in zip(languages, results):
            if isinstance(result, FetchResult) and result.success:
                for repo in result.data:
                    repo["trending_language"] = lang
                    all_repos.append(repo)
        
        # Sort by stars
        all_repos.sort(key=lambda r: r.get("stars", 0), reverse=True)
        
        return FetchResult(
            success=len(all_repos) > 0,
            source=self.source_name,
            data_type=self.data_type,
            data=all_repos,
            metadata={
                "languages": languages,
                "since": since,
                "total_repos": len(all_repos),
            },
        )
