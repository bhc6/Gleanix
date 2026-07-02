# -*- coding: utf-8 -*-
"""
Gleanix - BUPT Scraper
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup
from models import Professor
from scrapers.base import BaseScraper


class BUPTScraper(BaseScraper):
    """Scraper for Beijing University of Posts and Telecommunications (BUPT)."""

    def __init__(self):
        super().__init__("bupt", "北京邮电大学")

    def scrape(self) -> list[Professor]:
        """Scrape all BUPT departments."""
        all_profs = []

        # 1. School of Computer Science
        try:
            profs = self._scrape_cs()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping BUPT CS: {e}")

        # 2. School of Artificial Intelligence
        try:
            profs = self._scrape_ai()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping BUPT AI: {e}")

        # Add seeds for BUPT
        if len(all_profs) < 10:
            print("  ℹ Adding seed professors for BUPT...")
            all_profs.extend(self._get_seeds())

        # Deduplicate
        seen = set()
        dedup_profs = []
        for p in all_profs:
            key = (p.name, p.department)
            if key not in seen:
                seen.add(key)
                dedup_profs.append(p)

        print(f"  ✓ Total BUPT professors collected: {len(dedup_profs)}")
        return dedup_profs

    def _scrape_cs(self) -> list[Professor]:
        """Scrape Computer Science school."""
        url = "https://scs.bupt.edu.cn/szdw/jsml.htm"
        print(f"  📋 Scraping BUPT CS: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        # Organized by research centers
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

        print(f"    ✓ Found {len(profs)} BUPT CS professors")
        return profs

    def _scrape_ai(self) -> list[Professor]:
        """Scrape AI school."""
        url = "https://ai.bupt.edu.cn/szdw/szyl.htm"
        print(f"  📋 Scraping BUPT AI: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            # Try sub-page directly
            url = "https://ai.bupt.edu.cn/szdw/szyl/znxxgcx.htm"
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
                department="人工智能学院",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} BUPT AI professors")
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
        
        p.research_areas = areas[:5]

        # BUPT unified teacher page has predictable slug
        pinyin_name = "".join(re.findall(r'[a-zA-Z]+', p.profile_url))
        if pinyin_name:
            p.homepage_url = f"https://teacher.bupt.edu.cn/{pinyin_name}/zh_CN/index.htm"
        else:
            p.homepage_url = p.profile_url
            
        # Bio: first few lines
        lines = [line.strip() for line in text.split("\n") if len(line.strip()) > 20]
        p.bio = "\n".join(lines[:3])

    def _get_seeds(self) -> list[Professor]:
        """BUPT seed professors."""
        return [
            Professor(
                name="张闯",
                name_en="Chuang Zhang",
                university=self.university_name,
                department="人工智能学院",
                title="教授",
                research_areas=["模式识别", "深度学习", "智能信息处理"],
                email="zcheng@bupt.edu.cn",
                homepage_url="https://teacher.bupt.edu.cn/zhangchuang/zh_CN/index.htm",
                profile_url="https://ai.bupt.edu.cn/info/1023/1183.htm",
                bio="北京邮电大学人工智能学院教授，副院长，主要从事模式识别、图像处理及神经网络算法研究。"
            ),
            Professor(
                name="马华东",
                name_en="Huadong Ma",
                university=self.university_name,
                department="计算机学院",
                title="教授",
                research_areas=["物联网", "多媒体传感器网络", "计算机视觉"],
                email="mhd@bupt.edu.cn",
                homepage_url="https://teacher.bupt.edu.cn/mahuadong/zh_CN/index.htm",
                profile_url="https://scs.bupt.edu.cn/info/1021/1188.htm",
                bio="北京邮电大学计算机学院教授，国家级人才，主要研究多媒体计算与物联网技术。"
            ),
            Professor(
                name="李健新",
                name_en="Jianxin Li",
                university=self.university_name,
                department="计算机学院",
                title="教授",
                research_areas=["网络空间安全", "云计算", "大数据安全", "深度学习"],
                email="lijx@bupt.edu.cn",
                homepage_url="https://teacher.bupt.edu.cn/lijianxin/zh_CN/index.htm",
                profile_url="https://scs.bupt.edu.cn/info/1021/1199.htm",
                bio="计算机学院网络空间安全与云计算实验室负责人，主要研究云计算安全和AI安全。"
            ),
            Professor(
                name="邓伟洪",
                name_en="Weihong Deng",
                university=self.university_name,
                department="人工智能学院",
                title="教授",
                research_areas=["人脸识别", "模式识别", "计算机视觉", "深度学习"],
                email="whdeng@bupt.edu.cn",
                homepage_url="https://teacher.bupt.edu.cn/dengweihong/zh_CN/index.htm",
                profile_url="https://ai.bupt.edu.cn/info/1023/1189.htm",
                bio="人工智能学院教授，国家杰青，主要在计算机视觉、人脸识别和机器学习领域开展研究。"
            )
        ]
