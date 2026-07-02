# -*- coding: utf-8 -*-
"""
Gleanix - AI Relevance Scoring Engine
"""
from __future__ import annotations

import re
from config import AI_KEYWORDS_HIGH, AI_KEYWORDS_MED, AI_KEYWORDS_LOW
from models import ProfessorFull


def compute_relevance_score(prof: ProfessorFull) -> int:
    """
    Compute an AI relevance score (0-100) for a professor.
    
    Scoring based on keyword matches in:
    - research_areas (highest weight)
    - bio / biography
    - recent paper titles
    - scholar interests
    
    Returns an integer 0-100.
    """
    # Build the text corpus for this professor
    texts = []
    
    # Research areas (most important)
    for area in prof.research_areas:
        texts.append(("area", area.lower()))
    
    # Biography
    if prof.bio:
        texts.append(("bio", prof.bio.lower()))
    
    # Scholar interests
    if prof.scholar and prof.scholar.interests:
        for interest in prof.scholar.interests:
            texts.append(("interest", interest.lower()))
    
    # Recent paper titles
    if prof.scholar and prof.scholar.recent_papers:
        for paper in prof.scholar.recent_papers[:10]:
            title = paper.get("title", "")
            if title:
                texts.append(("paper", title.lower()))
    
    # Department name as weak signal
    texts.append(("dept", prof.department.lower()))
    
    if not texts:
        return 0
    
    # Count keyword matches with weights
    high_matches = 0
    med_matches = 0
    low_matches = 0
    
    # Weight multipliers by source
    source_weights = {
        "area": 3.0,
        "interest": 2.5,
        "bio": 1.5,
        "paper": 1.0,
        "dept": 0.5,
    }
    
    for source, text in texts:
        w = source_weights.get(source, 1.0)
        
        for kw in AI_KEYWORDS_HIGH:
            if kw.lower() in text:
                high_matches += w
        
        for kw in AI_KEYWORDS_MED:
            if kw.lower() in text:
                med_matches += w
        
        for kw in AI_KEYWORDS_LOW:
            if kw.lower() in text:
                low_matches += w
    
    # Compute raw score
    # High keywords: 5 points each, Med: 3 points, Low: 1 point
    raw_score = high_matches * 5.0 + med_matches * 3.0 + low_matches * 1.0
    
    # Normalize to 0-100 (sigmoid-like scaling)
    # A professor with 3+ high keyword matches in research areas should score ~90+
    # A professor with only low matches should score ~10-30
    if raw_score <= 0:
        return 0
    
    # Use a log-based scaling that saturates around 100
    import math
    score = min(100, int(100 * (1 - math.exp(-raw_score / 30.0))))
    
    # Bonus: if the department name contains strong AI signals
    dept_lower = prof.department.lower()
    ai_dept_keywords = ["人工智能", "智能", "计算机", "自动化", "ai", "intelligence"]
    for dk in ai_dept_keywords:
        if dk in dept_lower:
            score = min(100, score + 5)
            break
    
    return score


def batch_score(professors: list[ProfessorFull]) -> list[ProfessorFull]:
    """Score a batch of professors and update their ai_relevance_score."""
    for prof in professors:
        prof.ai_relevance_score = compute_relevance_score(prof)
    return professors
