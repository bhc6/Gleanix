# -*- coding: utf-8 -*-
"""
Gleanix - Academic Data Aggregator
Merges data from OpenAlex and Semantic Scholar.
"""
from __future__ import annotations

from typing import Optional
from models import ScholarProfile
from scholars.openalex_client import OpenAlexClient
from scholars.semantic_scholar_client import SemanticScholarClient


class ScholarAggregator:
    """Aggregates academic metrics from multiple APIs."""

    def __init__(self):
        self.openalex = OpenAlexClient()
        self.semantic_scholar = SemanticScholarClient()

    def get_profile(
        self,
        name: str,
        university: str,
        name_en: str = "",
    ) -> Optional[ScholarProfile]:
        """
        Fetch scholar profile from multiple sources.
        Prefers OpenAlex, falls back to Semantic Scholar.
        """
        print(f"    🔍 Searching academic profile for {name} ({university})...")
        
        # 1. Try OpenAlex first (no rate limits, clean data)
        try:
            profile = self.openalex.search_author(name, university, name_en)
            if profile and profile.h_index > 0:
                print(f"      ✓ Found on OpenAlex: h-index={profile.h_index}, citations={profile.citation_count}")
                return profile
        except Exception as e:
            print(f"      ⚠ OpenAlex search failed for {name}: {e}")

        # 2. Fallback to Semantic Scholar
        try:
            profile = self.semantic_scholar.search_author(name, university, name_en)
            if profile and profile.h_index > 0:
                print(f"      ✓ Found on Semantic Scholar: h-index={profile.h_index}, citations={profile.citation_count}")
                return profile
        except Exception as e:
            print(f"      ⚠ Semantic Scholar search failed for {name}: {e}")

        print(f"      ✗ No academic profile found for {name}")
        return None
