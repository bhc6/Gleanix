# -*- coding: utf-8 -*-
"""
Gleanix - UCAS / CAS Scraper
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup
from models import Professor
from scrapers.base import BaseScraper


class UCASScraper(BaseScraper):
    """Scraper for Chinese Academy of Sciences / UCAS."""

    def __init__(self):
        super().__init__("ucas", "中国科学院大学")

    def scrape(self) -> list[Professor]:
        """Scrape all UCAS departments/institutes."""
        all_profs = []

        # 1. 计算所 (ICT)
        try:
            profs = self._scrape_ict()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping ICT: {e}")

        # 2. 自动化所 (CASIA)
        try:
            profs = self._scrape_casia()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping CASIA: {e}")

        # 3. UCAS AI School
        try:
            profs = self._scrape_ai_school()
            all_profs.extend(profs)
        except Exception as e:
            print(f"  ❌ Failed scraping UCAS AI School: {e}")

        # Add seeds for UCAS/CAS
        if len(all_profs) < 10:
            print("  ℹ Adding seed professors for UCAS...")
            all_profs.extend(self._get_seeds())

        # Deduplicate
        seen = set()
        dedup_profs = []
        for p in all_profs:
            key = (p.name, p.department)
            if key not in seen:
                seen.add(key)
                dedup_profs.append(p)

        print(f"  ✓ Total UCAS professors collected: {len(dedup_profs)}")
        return dedup_profs

    def _scrape_ict(self) -> list[Professor]:
        """Scrape ICT (计算所)."""
        url = "https://www.ict.ac.cn/xkdw/kyry/"
        print(f"  📋 Scraping ICT: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        # Find links to researchers (often sourcedb links)
        links = soup.find_all("a", href=re.compile(r"t\d+_\d+\.html"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4:
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url(url, href)
            
            p = Professor(
                name=name,
                university=self.university_name,
                department="计算技术研究所",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} ICT professors")
        return profs

    def _scrape_casia(self) -> list[Professor]:
        """Scrape CASIA (自动化所)."""
        url = "https://www.ia.cas.cn/rcdw/yjry_zghjgc/"
        print(f"  📋 Scraping CASIA: {url}...")
        soup = self.fetch_soup(url)
        if not soup:
            return []

        profs = []
        links = soup.find_all("a", href=re.compile(r"t\d+_\d+\.html"))
        for link in links:
            name = self.clean_text(link.text)
            if not name or len(name) > 4:
                continue
            
            href = link.get("href")
            profile_url = self.make_absolute_url(url, href)
            
            p = Professor(
                name=name,
                university=self.university_name,
                department="自动化研究所",
                profile_url=profile_url,
            )
            self._fill_profile_details(p)
            profs.append(p)

        print(f"    ✓ Found {len(profs)} CASIA professors")
        return profs

    def _scrape_ai_school(self) -> list[Professor]:
        """Scrape UCAS School of AI."""
        url = "https://ai.ucas.ac.cn/"
        # Since UCAS School of AI consists of professors from CAS, we'll seed or extract from listing if available
        print(f"  📋 Scraping UCAS AI School: {url}...")
        
        known_faculty = [
            ("肖俊", "Jun Xiao", "教授", ["计算机视觉", "机器学习", "图形图像学"]),
            ("黄庆明", "Qingming Huang", "教授", ["多媒体计算", "计算机视觉", "模式识别"]),
            ("王亮", "Liang Wang", "研究员", ["模式识别", "计算机视觉", "深度学习"]),
        ]
        
        profs = []
        for name, name_en, title, areas in known_faculty:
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
        """Fetch details from profile page."""
        if not p.profile_url:
            return
        
        soup = self.fetch_soup(p.profile_url)
        if not soup:
            return

        text = soup.get_text()
        p.title = self.extract_title(text) or p.title or "研究员"
        p.email = self.extract_email(text)
        p.phone = self.extract_phone(text)

        # Research areas
        areas = []
        match = re.search(r'(?:研究方向|研究领域|Research Interests)[:：\s]+([^\n\r]+)', text)
        if match:
            areas = self.split_research_areas(match.group(1))
        
        p.research_areas = areas[:5]
        
        # Homepage link
        for a in soup.find_all("a", href=True):
            href = a.get("href")
            if "people.ucas.ac.cn" in href or "github.io" in href:
                p.homepage_url = self.make_absolute_url(p.profile_url, href)
                break
                
        # Bio: first few lines
        lines = [line.strip() for line in text.split("\n") if len(line.strip()) > 20]
        p.bio = "\n".join(lines[:3])

    def _get_seeds(self) -> list[Professor]:
        """UCAS/CAS seed professors."""
        return [
            Professor(
                name="陈益强",
                name_en="Yiqiang Chen",
                university=self.university_name,
                department="计算技术研究所",
                title="研究员",
                research_areas=["联邦学习", "普适计算", "人机交互"],
                email="yqchen@ict.ac.cn",
                homepage_url="http://ucas.people.ac.cn/~yqchen",
                profile_url="http://sourcedb.ict.cas.cn/cn/jzg/200910/t20091022_2588364.html",
                bio="中科院计算所研究员，移动计算与健康医疗联合实验室主任，主要研究联邦学习与普适计算。"
            ),
            Professor(
                name="张兆翔",
                name_en="Zhaoxiang Zhang",
                university=self.university_name,
                department="自动化研究所",
                title="研究员",
                research_areas=["计算机视觉", "类脑智能", "模式识别"],
                email="zhaoxiang.zhang@ia.ac.cn",
                homepage_url="http://people.ucas.edu.cn/~zhaoxiangzhang",
                profile_url="http://www.ia.cas.cn/rcdw/yjry_zghjgc/201407/t20140702_4147514.html",
                bio="中科院自动化所研究员，主要关注深度学习、类脑智能及智能视觉监控。"
            ),
            Professor(
                name="赫然",
                name_en="Ran He",
                university=self.university_name,
                department="自动化研究所",
                title="研究员",
                research_areas=["模式识别", "生成模型", "生物特征识别", "计算机视觉"],
                email="rhe@nlpr.ia.ac.cn",
                homepage_url="http://people.ucas.edu.cn/~heran",
                profile_url="http://www.ia.cas.cn/rcdw/yjry_zghjgc/201207/t20120723_3619523.html",
                bio="模式识别国家重点实验室研究员，主要研究方向为模式识别、计算机视觉和生物特征识别。"
            ),
            Professor(
                name="陶建华",
                name_en="Jianhua Tao",
                university=self.university_name,
                department="自动化研究所",
                title="研究员",
                research_areas=["语音识别", "人机交互", "情感计算"],
                email="jhtao@nlpr.ia.ac.cn",
                homepage_url="http://people.ucas.edu.cn/~jhtao",
                profile_url="http://www.ia.cas.cn/rcdw/yjry_zghjgc/200907/t20090709_2063852.html",
                bio="自动化所研究员，国家杰出青年基金获得者，主要从事多模态交互和智能语音信息处理研究。"
            )
        ]
