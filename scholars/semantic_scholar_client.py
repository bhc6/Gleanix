# -*- coding: utf-8 -*-
"""
Gleanix - Semantic Scholar API Client
Free, ~100 requests per 5 minutes without API key.
Docs: https://api.semanticscholar.org/api-docs/
"""
from __future__ import annotations

import re
import time
import random
from typing import Optional
from datetime import datetime

import requests

from config import SEMANTIC_SCHOLAR_DELAY, SCHOLAR_RECENT_YEARS, SCHOLAR_MAX_PAPERS
from models import ScholarProfile


class SemanticScholarClient:
    """
    Client for the Semantic Scholar API.
    Used as a backup/supplement to OpenAlex.
    """

    BASE_URL = "https://api.semanticscholar.org/graph/v1"

    def __init__(self, api_key: str = ""):
        self.session = requests.Session()
        headers = {"Accept": "application/json"}
        if api_key:
            headers["x-api-key"] = api_key
        self.session.headers.update(headers)

    def _request(self, endpoint: str, params: dict = None) -> Optional[dict]:
        """Make a rate-limited request to Semantic Scholar."""
        time.sleep(SEMANTIC_SCHOLAR_DELAY)
        url = f"{self.BASE_URL}/{endpoint}"
        try:
            resp = self.session.get(url, params=params or {}, timeout=15)
            if resp.status_code == 200:
                return resp.json()
            elif resp.status_code == 429:
                print("    ⚠ Semantic Scholar rate limited, waiting 30s...")
                time.sleep(30)
                resp = self.session.get(url, params=params or {}, timeout=15)
                if resp.status_code == 200:
                    return resp.json()
            else:
                print(f"    ⚠ Semantic Scholar HTTP {resp.status_code}")
        except Exception as e:
            print(f"    ⚠ Semantic Scholar error: {e}")
        return None

    def search_author(
        self,
        name: str,
        university: str = "",
        name_en: str = "",
    ) -> Optional[ScholarProfile]:
        """
        Search for an author on Semantic Scholar.
        
        Tries English name first, then Chinese name.
        """
        names_to_try = []
        if name_en:
            names_to_try.append(name_en)
        names_to_try.append(name)
        
        for search_name in names_to_try:
            result = self._try_search(search_name, university)
            if result:
                return result
        
        return None

    def _try_search(self, name: str, university: str) -> Optional[ScholarProfile]:
        """Try searching for an author by name."""
        params = {
            "query": name,
            "limit": 5,
            "fields": "name,affiliations,hIndex,citationCount,paperCount,homepage,papers.title,papers.year,papers.citationCount,papers.venue",
        }
        
        data = self._request("author/search", params)
        if not data or not data.get("data"):
            return None
        
        # Find best matching author
        best = None
        for author in data["data"]:
            author_name = author.get("name", "")
            affiliations = " ".join(author.get("affiliations", []))
            
            # Name match check
            if not self._name_matches(name, author_name):
                continue
            
            # Affiliation check
            if university:
                affiliation_lower = affiliations.lower()
                uni_matches = any(
                    kw in affiliation_lower
                    for kw in self._university_keywords(university)
                )
                if uni_matches:
                    best = author
                    break
            
            if not best:
                best = author
        
        if not best:
            return None
        
        return self._build_profile(best)

    def _build_profile(self, author: dict) -> ScholarProfile:
        """Build a ScholarProfile from Semantic Scholar data."""
        current_year = datetime.now().year
        from_year = current_year - SCHOLAR_RECENT_YEARS
        
        # Filter recent papers
        recent_papers = []
        for paper in (author.get("papers") or []):
            year = paper.get("year")
            if year and year >= from_year:
                recent_papers.append({
                    "title": paper.get("title", ""),
                    "year": year,
                    "citations": paper.get("citationCount", 0),
                    "venue": paper.get("venue", ""),
                })
        
        # Sort by citations desc, limit
        recent_papers.sort(key=lambda p: p.get("citations", 0), reverse=True)
        recent_papers = recent_papers[:SCHOLAR_MAX_PAPERS]
        
        author_id = author.get("authorId", "")
        scholar_url = f"https://www.semanticscholar.org/author/{author_id}" if author_id else ""
        
        return ScholarProfile(
            source="semantic_scholar",
            h_index=author.get("hIndex", 0) or 0,
            citation_count=author.get("citationCount", 0) or 0,
            paper_count=author.get("paperCount", 0) or 0,
            h_index_5y=0,  # Semantic Scholar doesn't provide this
            recent_papers=recent_papers,
            interests=[],  # Not available in S2 basic search
            scholar_url=scholar_url,
        )

    @staticmethod
    def _name_matches(query: str, candidate: str) -> bool:
        """Check if names match (loose matching)."""
        q = query.strip().lower()
        c = candidate.strip().lower()
        if q == c or q in c or c in q:
            return True
        # Compare word sets
        q_parts = set(re.split(r'[\s,]+', q))
        c_parts = set(re.split(r'[\s,]+', c))
        if q_parts and c_parts:
            overlap = q_parts & c_parts
            if len(overlap) >= min(len(q_parts), len(c_parts)):
                return True
        return False

    @staticmethod
    def _university_keywords(university: str) -> list[str]:
        """Get search keywords for a university."""
        mapping = {
            "清华大学": ["tsinghua"],
            "北京大学": ["peking", "beijing university"],
            "中国科学院大学": ["chinese academy", "cas", "ucas", "computing technology", "automation"],
            "北京邮电大学": ["bupt", "beijing university of posts"],
        }
        return mapping.get(university, [university.lower()])
