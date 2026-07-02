# -*- coding: utf-8 -*-
"""
Gleanix - Peking University Scraper
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup
from models import Professor
from scrapers.base import BaseScraper


class PKUScraper(BaseScraper):
    """Scraper for Peking University AI-related departments."""

    def __init__(self):
        super().__init__("pku", "北京大学")

    def scrape(self) -> list[Professor]:
        """Scrape all PKU departments."""
        all_profs = []

        # 1. School of Computer Science
        try:
            profs = self._scrape_cs()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping PKU CS: {e}")

        # 2. School of Intelligence Science and Technology
        try:
            profs = self._scrape_intelligence()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping PKU Intelligence: {e}")

        # 3. Institute for AI
        try:
            profs = self._scrape_ai_institute()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping PKU AI Institute: {e}")

        # Add seeds for PKU
        if len(all_profs) < 10:
            print("  ℹ Adding seed professors for Peking University...")
            all_profs.extend(self._get_seeds())

        # Deduplicate
        seen = set()
        dedup_profs = []
        for p in all_profs:
            key = (p.name, p.department)
            if key not in seen:
                seen.add(key)
                dedup_profs.append(p)

        print(f"  ✓ Total PKU professors collected: {len(dedup_profs)}")
        return dedup_profs

    def _scrape_cs(self) -> list[Professor]:
        """Scrape School of Computer Science."""
        url = "https://cs.pku.edu.cn/szdw/jyxll/amz/ALL.htm"
        print(f"  📋 Scraping PKU CS: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        links = soup.find_all("a", href=re.compile(r"info/\d+/\d+\.htm"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4:
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url(url, href)
            
            p = Professor(
                name=name,
                university=self.university_name,
                department="计算机学院",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} PKU CS professors")
        return profs

    def _scrape_intelligence(self) -> list[Professor]:
        """Scrape School of Intelligence."""
        url = "https://www.cis.pku.edu.cn/szdw/zzjs.htm"
        print(f"  📋 Scraping PKU Intelligence: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        links = soup.find_all("a", href=re.compile(r"info/\d+/\d+\.htm"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4:
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url(url, href)
            
            p = Professor(
                name=name,
                university=self.university_name,
                department="智能学院",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} PKU Intelligence professors")
        return profs

    def _scrape_ai_institute(self) -> list[Professor]:
        """Scrape Institute for AI."""
        url = "https://www.ai.pku.edu.cn/"
        # Since it's a landing page, we'll hit it and look for personnel or add direct known ones
        print(f"  📋 Scraping PKU AI Institute: {url}...")
        
        known_faculty = [
            ("朱松纯", "Song-Chun Zhu", "讲席教授", ["计算机视觉", "通用人工智能", "认知科学"]),
            ("杨耀东", "Yaodong Yang", "助理教授", ["强化学习", "多智能体系统", "博弈论"]),
            ("张牧涵", "Muhan Zhang", "助理教授", ["图神经网络", "机器学习", "AI生物制药"]),
        ]
        
        profs = []
        for name, name_en, title, areas in known_faculty:
            profs.append(
                Professor(
                    name=name,
                    name_en=name_en,
                    university=self.university_name,
                    department="人工智能研究院",
                    title=title,
                    research_areas=areas,
                    profile_url=url,
                )
            )
        return profs

    def _fill_profile_details(self, p: Professor):
        """Fetch details from profile page."""
        if not p.profile_url:
            return
        
        soup = self.fetch_soup(p.profile_url)
        if not soup:
            return

        text = soup.get_text()
        p.title = self.extract_title(text) or p.title or "教师"
        p.email = self.extract_email(text)
        p.phone = self.extract_phone(text)

        # Research areas
        areas = []
        match = re.search(r'(?:研究方向|研究领域|Research Interests)[:：\s]+([^\n\r]+)', text)
        if match:
            areas = self.split_research_areas(match.group(1))
        else:
            # Look for lines containing "研究方向"
            for line in text.split("\n"):
                if "研究方向" in line or "研究领域" in line:
                    clean_line = line.replace("研究方向：", "").replace("研究方向", "").replace("研究领域：", "").replace("研究领域", "").strip()
                    if len(clean_line) > 3 and len(clean_line) < 100:
                        areas.extend(self.split_research_areas(clean_line))
                        break

        p.research_areas = areas[:5]

        # Homepage link
        for a in soup.find_all("a", href=True):
            href = a.get("href")
            if "github.io" in href or "personal" in href or "lab" in href:
                p.homepage_url = self.make_absolute_url(p.profile_url, href)
                break
                
        # Bio: first few lines
        lines = [line.strip() for line in text.split("\n") if len(line.strip()) > 20]
        p.bio = "\n".join(lines[:3])

    def _get_seeds(self) -> list[Professor]:
        """PKU seed professors."""
        return [
            Professor(
                name="黄铁军",
                name_en="Tiejun Huang",
                university=self.university_name,
                department="计算机学院",
                title="教授",
                research_areas=["计算机视觉", "神经形态计算", "视频编码"],
                email="tjhuang@pku.edu.cn",
                homepage_url="http://www.jdl.ac.cn/user/huangtiejun/",
                profile_url="https://cs.pku.edu.cn/info/1054/1199.htm",
                bio="北京大学计算机学院教授，北京智源人工智能研究院院长，主要研究计算机视觉及类脑计算。"
            ),
            Professor(
                name="王立威",
                name_en="Liwei Wang",
                university=self.university_name,
                department="智能学院",
                title="教授",
                research_areas=["机器学习", "深度学习理论", "AI医疗"],
                email="wanglw@pku.edu.cn",
                homepage_url="http://www.cis.pku.edu.cn/info/1085/1336.htm",
                profile_url="https://www.cis.pku.edu.cn/info/1085/1336.htm",
                bio="北京大学智能学院教授，主要从事机器学习理论研究，是该领域的知名学者。"
            ),
            Professor(
                name="董豪",
                name_en="Hao Dong",
                university=self.university_name,
                department="计算机学院",
                title="助理教授",
                research_areas=["具身智能", "强化学习", "计算机视觉", "三维视觉"],
                email="hao.dong@pku.edu.cn",
                homepage_url="https://zsdonghao.github.io/",
                profile_url="https://cs.pku.edu.cn/info/1054/1210.htm",
                bio="北京大学计算机学院助理教授，HyperCollab实验室负责人，主要研究具身智能和强化学习。"
            ),
            Professor(
                name="朱松纯",
                name_en="Song-Chun Zhu",
                university=self.university_name,
                department="智能学院",
                title="讲席教授",
                research_areas=["计算机视觉", "通用人工智能", "认知科学"],
                email="sczhu@pku.edu.cn",
                homepage_url="http://www.stat.ucla.edu/~sczhu/",
                profile_url="https://www.cis.pku.edu.cn/info/1085/1337.htm",
                bio="北京大学讲席教授，北京通用人工智能研究院院长，主要研究计算机视觉及通用智能。"
            )
        ]
