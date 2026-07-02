# -*- coding: utf-8 -*-
"""
Gleanix - OpenAlex Academic API Client
Free, open, no API key required.
Docs: https://docs.openalex.org/
"""
from __future__ import annotations

import re
import time
import random
from typing import Optional
from datetime import datetime

import requests

from config import OPENALEX_EMAIL, SCHOLAR_RECENT_YEARS, SCHOLAR_MAX_PAPERS
from models import ScholarProfile


# University name mappings for OpenAlex institution search
INSTITUTION_ALIASES = {
    "清华大学": ["Tsinghua University"],
    "北京大学": ["Peking University"],
    "中国科学院大学": [
        "Chinese Academy of Sciences",
        "University of Chinese Academy of Sciences",
        "Institute of Computing Technology",
        "Institute of Automation",
    ],
    "北京邮电大学": ["Beijing University of Posts and Telecommunications"],
}


class OpenAlexClient:
    """
    Client for the OpenAlex API.
    Searches for authors by name + affiliation and retrieves academic metrics.
    """

    BASE_URL = "https://api.openalex.org"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": f"Gleanix/1.0 (mailto:{OPENALEX_EMAIL})",
            "Accept": "application/json",
        })

    def _request(self, endpoint: str, params: dict) -> Optional[dict]:
        """Make a rate-limited request to OpenAlex."""
        params["mailto"] = OPENALEX_EMAIL
        url = f"{self.BASE_URL}/{endpoint}"
        try:
            time.sleep(random.uniform(0.2, 0.5))  # Polite delay
            resp = self.session.get(url, params=params, timeout=15)
            if resp.status_code == 200:
                return resp.json()
            elif resp.status_code == 429:
                print("    ⚠ OpenAlex rate limited, waiting 5s...")
                time.sleep(5)
                resp = self.session.get(url, params=params, timeout=15)
                if resp.status_code == 200:
                    return resp.json()
            else:
                print(f"    ⚠ OpenAlex HTTP {resp.status_code}")
        except Exception as e:
            print(f"    ⚠ OpenAlex error: {e}")
        return None

    def search_author(
        self,
        name: str,
        university: str = "",
        name_en: str = "",
    ) -> Optional[ScholarProfile]:
        """
        Search for an author on OpenAlex and return their scholar profile.
        
        Strategy:
        1. Try English name + institution filter
        2. Try Chinese name + institution filter
        3. Try name without institution filter (less precise)
        """
        # Build search queries to try
        queries = []
        
        # Get institution aliases
        inst_aliases = INSTITUTION_ALIASES.get(university, [])
        
        # Prefer English name if available
        names_to_try = []
        if name_en:
            names_to_try.append(name_en)
        names_to_try.append(name)  # Chinese name
        
        for search_name in names_to_try:
            for inst in inst_aliases:
                queries.append((search_name, inst))
            queries.append((search_name, ""))  # No institution filter
        
        for search_name, institution in queries:
            result = self._try_author_search(search_name, institution, university)
            if result:
                return result
        
        return None

    def _try_author_search(
        self,
        name: str,
        institution: str,
        original_university: str,
    ) -> Optional[ScholarProfile]:
        """Try a single author search query."""
        params = {
            "search": name,
            "per_page": 5,
        }
        
        # Add institution filter if available
        if institution:
            # Search for institution first to get its ID
            inst_data = self._request("institutions", {
                "search": institution,
                "per_page": 1,
            })
            if inst_data and inst_data.get("results"):
                inst_id = inst_data["results"][0]["id"]
                params["filter"] = f"last_known_institutions.id:{inst_id}"
        
        data = self._request("authors", params)
        if not data or not data.get("results"):
            return None
        
        # Find the best matching author
        best_author = None
        for author in data["results"]:
            display_name = author.get("display_name", "")
            # Check if name matches (Chinese or English)
            if (name.lower() in display_name.lower() or
                display_name.lower() in name.lower() or
                self._names_match(name, display_name)):
                # Check affiliation if we have the original university
                affiliations = [
                    inst.get("display_name", "")
                    for inst in author.get("last_known_institutions", [])
                ]
                affiliation_text = " ".join(affiliations).lower()
                
                # If we had an institution filter, trust the results more
                if institution:
                    best_author = author
                    break
                
                # Otherwise check if any affiliation matches
                for alias in INSTITUTION_ALIASES.get(original_university, []):
                    if alias.lower() in affiliation_text:
                        best_author = author
                        break
                
                if best_author:
                    break
                
                # Fallback: take first name match even without institution match
                if not best_author:
                    best_author = author
        
        if not best_author:
            return None
        
        return self._build_profile(best_author)

    def _build_profile(self, author: dict) -> ScholarProfile:
        """Build a ScholarProfile from OpenAlex author data."""
        # Get summary stats
        summary = author.get("summary_stats", {})
        
        # Fetch recent papers
        recent_papers = self._fetch_recent_papers(author["id"])
        
        # Extract interests from topics/concepts
        interests = []
        for topic in author.get("topics", [])[:10]:
            display_name = topic.get("display_name", "")
            if display_name:
                interests.append(display_name)
        
        # Build OpenAlex URL
        author_id = author["id"].split("/")[-1] if "/" in author["id"] else author["id"]
        scholar_url = f"https://openalex.org/authors/{author_id}"
        
        return ScholarProfile(
            source="openalex",
            h_index=summary.get("h_index", 0) or author.get("h_index", 0) or 0,
            citation_count=author.get("cited_by_count", 0),
            paper_count=author.get("works_count", 0),
            h_index_5y=summary.get("h_index", 0),  # OpenAlex doesn't separate 5yr
            recent_papers=recent_papers,
            interests=interests,
            scholar_url=scholar_url,
        )

    def _fetch_recent_papers(self, author_id: str) -> list[dict]:
        """Fetch recent papers for an author."""
        current_year = datetime.now().year
        from_year = current_year - SCHOLAR_RECENT_YEARS
        
        params = {
            "filter": f"authorships.author.id:{author_id},publication_year:{from_year}-{current_year}",
            "sort": "cited_by_count:desc",
            "per_page": min(SCHOLAR_MAX_PAPERS, 25),
            "select": "title,publication_year,cited_by_count,primary_location",
        }
        
        data = self._request("works", params)
        if not data or not data.get("results"):
            return []
        
        papers = []
        for work in data["results"]:
            venue = ""
            primary_loc = work.get("primary_location", {})
            if primary_loc and primary_loc.get("source"):
                venue = primary_loc["source"].get("display_name", "")
            
            papers.append({
                "title": work.get("title", ""),
                "year": work.get("publication_year", 0),
                "citations": work.get("cited_by_count", 0),
                "venue": venue,
            })
        
        return papers

    @staticmethod
    def _names_match(name1: str, name2: str) -> bool:
        """
        Check if two names likely refer to the same person.
        Handles Chinese/English name matching.
        """
        n1 = name1.strip().lower()
        n2 = name2.strip().lower()
        
        if n1 == n2:
            return True
        
        # Check if one contains the other
        if n1 in n2 or n2 in n1:
            return True
        
        # Split and compare parts
        parts1 = set(re.split(r'[\s,]+', n1))
        parts2 = set(re.split(r'[\s,]+', n2))
        
        # If most parts overlap
        if parts1 and parts2:
            overlap = parts1 & parts2
            if len(overlap) >= min(len(parts1), len(parts2)):
                return True
        
        return False
