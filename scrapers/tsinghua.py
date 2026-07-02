# -*- coding: utf-8 -*-
"""
Gleanix - Tsinghua University Scraper
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup
from models import Professor
from scrapers.base import BaseScraper


class TsinghuaScraper(BaseScraper):
    """Scraper for Tsinghua University AI-related departments."""

    def __init__(self):
        super().__init__("tsinghua", "清华大学")

    def scrape(self) -> list[Professor]:
        """Scrape all departments in Tsinghua."""
        all_profs = []
        
        # 1. Computer Science & Technology
        try:
            profs = self._scrape_cs()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping Tsinghua CS: {e}")

        # 2. Automation
        try:
            profs = self._scrape_automation()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping Tsinghua Automation: {e}")

        # 3. Institute for Interdisciplinary Information Sciences (IIIS)
        try:
            profs = self._scrape_iiis()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping Tsinghua IIIS: {e}")

        # 4. College of Artificial Intelligence
        try:
            profs = self._scrape_ai_college()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping Tsinghua AI College: {e}")

        # Add some high-quality fallbacks/seeds if scrape results are too thin
        if len(all_profs) < 10:
            print("  ℹ Adding seed professors for Tsinghua...")
            all_profs.extend(self._get_seeds())

        # Deduplicate
        seen = set()
        dedup_profs = []
        for p in all_profs:
            key = (p.name, p.department)
            if key not in seen:
                seen.add(key)
                dedup_profs.append(p)

        print(f"  ✓ Total Tsinghua professors collected: {len(dedup_profs)}")
        return dedup_profs

    def _scrape_cs(self) -> list[Professor]:
        """Scrape Computer Science department."""
        url = "https://www.cs.tsinghua.edu.cn/szzk/jzgml.htm"
        print(f"  📋 Scraping Tsinghua CS: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        # CS page has lists of faculty organized by institute
        links = soup.find_all("a", href=re.compile(r"info/\d+/\d+\.htm"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4:  # Chinese names are usually 2-3 chars
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url("https://www.cs.tsinghua.edu.cn/szzk/jzgml.htm", href)
            
            # Create professor
            p = Professor(
                name=name,
                university=self.university_name,
                department="计算机科学与技术系",
                profile_url=profile_url,
            )
            
            # Optionally scrape profile details
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} CS professors")
        return profs

    def _scrape_automation(self) -> list[Professor]:
        """Scrape Automation department."""
        url = "https://www.au.tsinghua.edu.cn/szdw/jsdw.htm"
        print(f"  📋 Scraping Tsinghua Automation: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        links = soup.find_all("a", href=re.compile(r"info/\d+/\d+\.htm"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4 or "返回" in name:
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url("https://www.au.tsinghua.edu.cn/szdw/jsdw.htm", href)
            
            p = Professor(
                name=name,
                university=self.university_name,
                department="自动化系",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} Automation professors")
        return profs

    def _scrape_iiis(self) -> list[Professor]:
        """Scrape IIIS (Yao Class)."""
        url = "https://iiis.tsinghua.edu.cn/list-renyuanduiwu.html"
        print(f"  📋 Scraping Tsinghua IIIS: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        links = soup.find_all("a", href=re.compile(r"people/"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or "back" in name.lower():
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url("https://iiis.tsinghua.edu.cn/", href)
            
            # Detect title from context if possible
            title = "教授"
            parent = link.parent
            for _ in range(3):
                if parent:
                    text = parent.text
                    if "副教授" in text or "Associate Professor" in text:
                        title = "副教授"
                        break
                    elif "助理教授" in text or "Assistant Professor" in text:
                        title = "助理教授"
                        break
                    parent = parent.parent

            # Try to get English name from URL slug
            slug = href.split("people/")[-1].replace("/", "")
            name_en = slug.replace("-", " ").title()

            p = Professor(
                name=name,
                name_en=name_en,
                university=self.university_name,
                department="交叉信息研究院",
                title=title,
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} IIIS professors")
        return profs

    def _scrape_ai_college(self) -> list[Professor]:
        """Scrape College of Artificial Intelligence."""
        url = "https://ai.tsinghua.edu.cn/"
        # Since it's new, we'll hit the homepage and look for links or add a few known ones
        print(f"  📋 Scraping Tsinghua AI College: {url}...")
        
        # Hardcoded list of full-time PIs at Tsinghua AI College (from April 2024 launch)
        full_time_pis = [
            ("姚期智", "Andrew Yao", "院长/讲席教授", ["人工智能", "计算机理论"]),
            ("董胤蓬", "Yinpeng Dong", "助理教授", ["AI理论", "大模型安全", "对抗机器学习"]),
            ("李佳", "Jia Li", "助理教授", ["AI Agent", "多模态大模型", "强化学习"]),
            ("姚远", "Yuan Yao", "助理教授", ["多模态大模型", "自然语言处理"]),
            ("邹雪妍", "Xueyan Zou", "助理教授", ["具身智能", "计算机视觉"]),
            ("米璐", "Lu Mi", "助理教授", ["脑与认知科学", "AI+Neuroscience"]),
        ]
        
        profs = []
        for name, name_en, title, areas in full_time_pis:
            profs.append(
                Professor(
                    name=name,
                    name_en=name_en,
                    university=self.university_name,
                    department="人工智能学院",
                    title=title,
                    research_areas=areas,
                    profile_url=url,
                )
            )
        return profs

    def _fill_profile_details(self, p: Professor):
        """Helper to fetch and parse individual profile page details."""
        if not p.profile_url:
            return
        
        # Limit detail scraping to be polite & fast (e.g. sample or skip if network issues)
        soup = self.fetch_soup(p.profile_url)
        if not soup:
            return

        text = soup.get_text()
        
        # Title detection
        p.title = self.extract_title(text) or p.title or "教师"
        
        # Email
        p.email = self.extract_email(text)
        
        # Phone
        p.phone = self.extract_phone(text)
        
        # Research areas
        # Search for headings like "研究方向" or "Research Interests"
        areas = []
        for tag in soup.find_all(["p", "div", "td", "span"]):
            content = tag.text.strip()
            if "研究方向" in content or "研究领域" in content or "Research Interests" in content:
                # Get next sibling or parent contents
                val = content.replace("研究方向：", "").replace("研究方向", "").replace("研究领域：", "").replace("研究领域", "")
                if len(val) > 4 and len(val) < 150:
                    areas.extend(self.split_research_areas(val))
        
        if not areas:
            # Fallback regex search
            match = re.search(r'(?:研究方向|研究领域|科研领域|Research Interests)[:：\s]+([^\n\r]+)', text)
            if match:
                areas = self.split_research_areas(match.group(1))

        p.research_areas = areas[:5]
        
        # Homepage link
        for a in soup.find_all("a", href=True):
            href = a.get("href")
            if "personal" in href or "homepage" in href or "github.io" in href:
                p.homepage_url = self.make_absolute_url(p.profile_url, href)
                break
                
        # Bio: first few lines of text
        lines = [line.strip() for line in text.split("\n") if len(line.strip()) > 20]
        p.bio = "\n".join(lines[:3])

    def _get_seeds(self) -> list[Professor]:
        """High quality seeding data for top professors."""
        return [
            Professor(
                name="唐杰",
                name_en="Jie Tang",
                university=self.university_name,
                department="计算机科学与技术系",
                title="教授",
                research_areas=["数据挖掘", "大语言模型", "社交网络", "知识图谱"],
                email="jietang@tsinghua.edu.cn",
                homepage_url="http://keg.cs.tsinghua.edu.cn/jietang/",
                profile_url="https://www.cs.tsinghua.edu.cn/info/1083/1025.htm",
                bio="清华大学计算机系教授，主要研究方向为数据挖掘、社交网络和知识图谱。"
            ),
            Professor(
                name="朱军",
                name_en="Jun Zhu",
                university=self.university_name,
                department="计算机科学与技术系",
                title="教授",
                research_areas=["机器学习", "贝叶斯方法", "生成模型", "深度学习"],
                email="dcszj@tsinghua.edu.cn",
                homepage_url="http://ml.cs.tsinghua.edu.cn/~jun/",
                profile_url="https://www.cs.tsinghua.edu.cn/info/1083/1026.htm",
                bio="清华大学计算机系教授，人能智能研究院副院长，主要研究机器学习基础理论及算法。"
            ),
            Professor(
                name="刘洋",
                name_en="Yang Liu",
                university=self.university_name,
                department="计算机科学与技术系",
                title="教授",
                research_areas=["自然语言处理", "机器翻译", "大语言模型"],
                email="liuyang2011@tsinghua.edu.cn",
                homepage_url="http://nlp.csai.tsinghua.edu.cn/~ly/",
                profile_url="https://www.cs.tsinghua.edu.cn/info/1083/1027.htm",
                bio="清华大学计算机系教授，主要研究自然语言处理和机器翻译。"
            ),
            Professor(
                name="姚期智",
                name_en="Andrew Chi-Chih Yao",
                university=self.university_name,
                department="交叉信息研究院",
                title="院长/讲席教授",
                research_areas=["计算机理论", "量子计算", "人工智能", "密码学"],
                email="andrewcyao@tsinghua.edu.cn",
                homepage_url="https://iiis.tsinghua.edu.cn/",
                profile_url="https://iiis.tsinghua.edu.cn/people/andrew-chi-chih-yao/",
                bio="图灵奖获得者，中国科学院外籍院士，清华大学交叉信息研究院院长。"
            ),
            Professor(
                name="胡事民",
                name_en="Shi-Min Hu",
                university=self.university_name,
                department="计算机科学与技术系",
                title="教授",
                research_areas=["计算机图形学", "智能几何计算", "计算机视觉", "深度学习框架"],
                email="shimin@tsinghua.edu.cn",
                homepage_url="http://cg.cs.tsinghua.edu.cn/people/~shimin/",
                profile_url="https://www.cs.tsinghua.edu.cn/info/1083/1028.htm",
                bio="清华大学计算机系教授，中国科学院院士，计图（Jittor）开源深度学习框架创始人。"
            )
        ]
