# -*- coding: utf-8 -*-
"""
Gleanix - Data Models
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Professor:
    """Core professor profile from university website."""
    name: str
    university: str
    department: str
    title: str = ""                          # 教授/副教授/研究员 etc.
    name_en: str = ""
    research_areas: list[str] = field(default_factory=list)
    email: str = ""
    phone: str = ""
    homepage_url: str = ""                   # Personal / lab homepage
    profile_url: str = ""                    # Department page URL
    bio: str = ""                            # Brief biography text

    def generate_id(self) -> str:
        """Generate a stable ID from university + name."""
        import hashlib
        raw = f"{self.university}_{self.department}_{self.name}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


@dataclass
class ScholarProfile:
    """Academic metrics from OpenAlex / Semantic Scholar."""
    source: str = ""                         # "openalex" or "semantic_scholar"
    h_index: int = 0
    citation_count: int = 0
    paper_count: int = 0
    h_index_5y: int = 0
    recent_papers: list[dict] = field(default_factory=list)
    # Each paper: {"title": str, "year": int, "citations": int, "venue": str}
    interests: list[str] = field(default_factory=list)
    scholar_url: str = ""                    # Link to scholar profile page


@dataclass
class SocialItem:
    """A social media item (WeChat article, Bilibili video, etc.)."""
    platform: str = ""                       # "wechat", "bilibili", "web"
    title: str = ""
    url: str = ""
    description: str = ""
    date: str = ""


@dataclass
class ProfessorFull:
    """Complete professor record with all data sources merged."""
    id: str = ""
    name: str = ""
    name_en: str = ""
    university: str = ""
    department: str = ""
    title: str = ""
    research_areas: list[str] = field(default_factory=list)
    email: str = ""
    phone: str = ""
    homepage_url: str = ""
    profile_url: str = ""
    bio: str = ""
    ai_relevance_score: int = 0              # 0-100
    scholar: Optional[ScholarProfile] = None
    social: list[SocialItem] = field(default_factory=list)

    @classmethod
    def from_professor(cls, prof: Professor) -> ProfessorFull:
        """Create a ProfessorFull from a basic Professor."""
        return cls(
            id=prof.generate_id(),
            name=prof.name,
            name_en=prof.name_en,
            university=prof.university,
            department=prof.department,
            title=prof.title,
            research_areas=prof.research_areas,
            email=prof.email,
            phone=prof.phone,
            homepage_url=prof.homepage_url,
            profile_url=prof.profile_url,
            bio=prof.bio,
        )

    def to_dict(self) -> dict:
        """Convert to JSON-serializable dict."""
        d = {
            "id": self.id,
            "name": self.name,
            "name_en": self.name_en,
            "university": self.university,
            "department": self.department,
            "title": self.title,
            "research_areas": self.research_areas,
            "email": self.email,
            "phone": self.phone,
            "homepage_url": self.homepage_url,
            "profile_url": self.profile_url,
            "bio": self.bio,
            "ai_relevance_score": self.ai_relevance_score,
            "scholar": asdict(self.scholar) if self.scholar else None,
            "social": [asdict(s) for s in self.social] if self.social else [],
        }
        return d

    @classmethod
    def from_dict(cls, d: dict) -> ProfessorFull:
        """Create from a dict (e.g., loaded from JSON)."""
        scholar_data = d.get("scholar")
        scholar = ScholarProfile(**scholar_data) if scholar_data else None
        social_data = d.get("social", [])
        social = [SocialItem(**s) for s in social_data] if social_data else []
        return cls(
            id=d.get("id", ""),
            name=d.get("name", ""),
            name_en=d.get("name_en", ""),
            university=d.get("university", ""),
            department=d.get("department", ""),
            title=d.get("title", ""),
            research_areas=d.get("research_areas", []),
            email=d.get("email", ""),
            phone=d.get("phone", ""),
            homepage_url=d.get("homepage_url", ""),
            profile_url=d.get("profile_url", ""),
            bio=d.get("bio", ""),
            ai_relevance_score=d.get("ai_relevance_score", 0),
            scholar=scholar,
            social=social,
        )

    def to_csv_row(self) -> dict:
        """Flatten to a single-row dict for CSV export."""
        scholar = self.scholar or ScholarProfile()
        top_papers = "; ".join(
            f"{p.get('title', '')} ({p.get('year', '')})"
            for p in (scholar.recent_papers or [])[:5]
        )
        return {
            "大学": self.university,
            "院系": self.department,
            "姓名": self.name,
            "英文名": self.name_en,
            "职称": self.title,
            "研究方向": " | ".join(self.research_areas),
            "邮箱": self.email,
            "个人主页": self.homepage_url,
            "官网链接": self.profile_url,
            "h-index": scholar.h_index,
            "总引用": scholar.citation_count,
            "论文数": scholar.paper_count,
            "近5年h-index": scholar.h_index_5y,
            "代表论文": top_papers,
            "AI相关度": self.ai_relevance_score,
            "Bilibili": sum(1 for s in self.social if s.platform == "bilibili"),
            "微信文章": sum(1 for s in self.social if s.platform == "wechat"),
        }
