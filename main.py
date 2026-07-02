# -*- coding: utf-8 -*-
"""
Gleanix - Main Entry Point
"""
from __future__ import annotations

import os
import sys
import webbrowser
import http.server
import socketserver
import threading
import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from config import TARGETS, PROJECT_ROOT, DB_PATH
from models import ProfessorFull
from database import Database
from relevance import compute_relevance_score
from scrapers.tsinghua import TsinghuaScraper
from scrapers.pku import PKUScraper
from scrapers.ucas import UCASScraper
from scrapers.bupt import BUPTScraper
from scholars.aggregator import ScholarAggregator
from social.brave_search import BraveSearchClient

console = Console()


def run_dashboard_server():
    """Run a local HTTP server for the dashboard."""
    PORT = 8000
    # Cwd change to dashboard folder
    os.chdir(str(PROJECT_ROOT / "dashboard"))
    
    Handler = http.server.SimpleHTTPRequestHandler
    # Allow address reuse
    socketserver.TCPServer.allow_reuse_address = True
    
    try:
        with socketserver.TCPServer(("", PORT), Handler) as httpd:
            console.print(f"[bold green]✓ 本地 Dashboard 服务器已启动于: http://localhost:{PORT}[/bold green]")
            console.print("[dim]按 Ctrl+C 可以停止服务器[/dim]")
            webbrowser.open(f"http://localhost:{PORT}")
            httpd.serve_forever()
    except Exception as e:
        console.print(f"[red]❌ 启动服务器失败: {e}[/red]")


@click.command()
@click.option(
    "--step",
    type=click.Choice(["scrape", "scholar", "social", "all", "export", "dashboard"]),
    default="all",
    help="执行的步骤",
)
@click.option(
    "--university",
    type=click.Choice(["all", "tsinghua", "pku", "ucas", "bupt"]),
    default="all",
    help="特定的目标院校",
)
@click.option(
    "--limit",
    type=int,
    default=0,
    help="限制学术与社交媒体查询的导师数量（用于测试）",
)
def main(step: str, university: str, limit: int):
    """Gleanix - AI 研究生导师情报采集与分析系统"""
    console.print("[bold purple]========================================[/bold purple]")
    console.print("[bold white]   Gleanix - AI 导师智能采集系统   [/bold white]")
    console.print("[bold purple]========================================[/bold purple]")

    db = Database()

    # Step 1: Scrape university websites
    if step in ["scrape", "all"]:
        console.print("\n[bold blue]🚀 阶段 1: 爬取院校官网师资队伍信息...[/bold blue]")
        
        scrapers = []
        if university in ["all", "tsinghua"]:
            scrapers.append(TsinghuaScraper())
        if university in ["all", "pku"]:
            scrapers.append(PKUScraper())
        if university in ["all", "ucas"]:
            scrapers.append(UCASScraper())
        if university in ["all", "bupt"]:
            scrapers.append(BUPTScraper())

        raw_professors = []
        for scraper in scrapers:
            try:
                profs = scraper.scrape()
                raw_professors.extend(profs)
            except Exception as e:
                console.print(f"[red]❌ {scraper.university_name} 爬取失败: {e}[/red]")

        console.print(f"\n[green]✓ 官网爬取完成，共发现 {len(raw_professors)} 位导师[/green]")
        
        # Save basic profiles to DB and compute base relevance score
        for p in raw_professors:
            prof_full = ProfessorFull.from_professor(p)
            prof_full.ai_relevance_score = compute_relevance_score(prof_full)
            db.upsert_professor(prof_full)
            
        console.print(f"[green]✓ 已将所有基础数据导入本地 SQLite 数据库[/green]")

    # Step 2: Query Academic metrics (OpenAlex & Semantic Scholar)
    if step in ["scholar", "all"]:
        console.print("\n[bold blue]🚀 阶段 2: 采集导师学术画像 (h-index, citations, papers)...[/bold blue]")
        aggregator = ScholarAggregator()
        
        # Get professors who need scholar updates (either not queried yet or h_index is 0)
        professors = db.get_all_professors()
        
        # If university filter is specified, filter list
        if university != "all":
            uni_map = {"tsinghua": "清华大学", "pku": "北京大学", "ucas": "中国科学院大学", "bupt": "北京邮电大学"}
            professors = [p for p in professors if p.university == uni_map[university]]
            
        # Apply testing limit
        if limit > 0:
            professors = professors[:limit]

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("[cyan]正在更新学术画像...", total=len(professors))
            
            for prof in professors:
                progress.update(task, description=f"[cyan]查询学术画像: {prof.name} ({prof.university})")
                try:
                    profile = aggregator.get_profile(prof.name, prof.university, prof.name_en)
                    if profile:
                        prof.scholar = profile
                        # Re-calculate relevance with paper titles included
                        prof.ai_relevance_score = compute_relevance_score(prof)
                        db.upsert_professor(prof)
                except Exception as e:
                    console.print(f"      [red]⚠ {prof.name} 学术画像查询异常: {e}[/red]")
                
                progress.advance(task)

        console.print("[green]✓ 学术画像采集阶段完成[/green]")

    # Step 3: Brave Search for WeChat & Bilibili
    if step in ["social", "all"]:
        console.print("\n[bold blue]🚀 阶段 3: 使用 Brave Search API 采集网络舆情与招生信息...[/bold blue]")
        brave = BraveSearchClient()
        
        professors = db.get_all_professors()
        if university != "all":
            uni_map = {"tsinghua": "清华大学", "pku": "北京大学", "ucas": "中国科学院大学", "bupt": "北京邮电大学"}
            professors = [p for p in professors if p.university == uni_map[university]]

        # Limit to top relevant professors to save search API credits
        # Only query for professors with AI relevance > 40
        relevant_profs = [p for p in professors if p.ai_relevance_score >= 40]
        
        if limit > 0:
            relevant_profs = relevant_profs[:limit]

        if not relevant_profs:
            console.print("[yellow]⚠ 没有符合条件 (AI相关度 >= 40) 的导师需要查询舆情。[/yellow]")
        else:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                console=console,
            ) as progress:
                task = progress.add_task("[cyan]正在查询社交网络...", total=len(relevant_profs))
                
                for prof in relevant_profs:
                    progress.update(task, description=f"[cyan]查询社交信息: {prof.name} ({prof.university})")
                    try:
                        # WeChat
                        wechat_items = brave.search_wechat_articles(prof.name, prof.university)
                        for item in wechat_items:
                            db.upsert_social_item(prof.id, item)
                            
                        # Bilibili
                        bilibili_items = brave.search_bilibili_videos(prof.name, prof.university)
                        for item in bilibili_items:
                            db.upsert_social_item(prof.id, item)
                    except Exception as e:
                        console.print(f"      [red]⚠ {prof.name} 社交信息查询异常: {e}[/red]")
                    
                    progress.advance(task)

            console.print("[green]✓ 社交网络及招生数据采集阶段完成[/green]")

    # Step 4: Export to JSON/CSV
    if step in ["export", "all"]:
        console.print("\n[bold blue]🚀 阶段 4: 导出最终分析数据...[/bold blue]")
        num_json = db.export_json()
        num_csv = db.export_csv()
        console.print(f"[green]✓ 已成功导出 {num_json} 条数据至 JSON Dashboard (data/professors.json)[/green]")
        console.print(f"[green]✓ 已成功导出 {num_csv} 条数据至 CSV 表格 (data/professors.csv)[/green]")

    # Step 5: Start local Web Dashboard server
    if step in ["dashboard", "all"]:
        console.print("\n[bold blue]🚀 阶段 5: 启动本地可视化控制台...[/bold blue]")
        # Run in a separate thread so it doesn't block the exit message, or run blockingly
        run_dashboard_server()

    db.close()
    console.print("\n[bold green]🎉 Gleanix 流程执行完成！[/bold green]")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠ 用户取消操作[/yellow]")
        sys.exit(0)
