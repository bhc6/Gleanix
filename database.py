# -*- coding: utf-8 -*-
"""
Gleanix - SQLite Database Manager
"""
from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Optional

from models import ProfessorFull, ScholarProfile, SocialItem
from config import DB_PATH, JSON_OUTPUT, CSV_OUTPUT


class Database:
    """SQLite database for storing professor data."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS professors (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                name_en TEXT DEFAULT '',
                university TEXT NOT NULL,
                department TEXT NOT NULL,
                title TEXT DEFAULT '',
                research_areas TEXT DEFAULT '[]',
                email TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                homepage_url TEXT DEFAULT '',
                profile_url TEXT DEFAULT '',
                bio TEXT DEFAULT '',
                ai_relevance_score INTEGER DEFAULT 0,
                -- Scholar data (embedded)
                scholar_source TEXT DEFAULT '',
                h_index INTEGER DEFAULT 0,
                citation_count INTEGER DEFAULT 0,
                paper_count INTEGER DEFAULT 0,
                h_index_5y INTEGER DEFAULT 0,
                recent_papers TEXT DEFAULT '[]',
                scholar_interests TEXT DEFAULT '[]',
                scholar_url TEXT DEFAULT '',
                -- Timestamps
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS social_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                professor_id TEXT NOT NULL,
                platform TEXT NOT NULL,
                title TEXT DEFAULT '',
                url TEXT DEFAULT '',
                description TEXT DEFAULT '',
                date TEXT DEFAULT '',
                FOREIGN KEY (professor_id) REFERENCES professors(id),
                UNIQUE(professor_id, url)
            );

            CREATE INDEX IF NOT EXISTS idx_prof_university ON professors(university);
            CREATE INDEX IF NOT EXISTS idx_prof_department ON professors(department);
            CREATE INDEX IF NOT EXISTS idx_prof_relevance ON professors(ai_relevance_score);
            CREATE INDEX IF NOT EXISTS idx_social_prof ON social_items(professor_id);
        """)
        self.conn.commit()

    def upsert_professor(self, prof: ProfessorFull):
        """Insert or update a professor record."""
        scholar = prof.scholar or ScholarProfile()
        self.conn.execute("""
            INSERT INTO professors (
                id, name, name_en, university, department, title,
                research_areas, email, phone, homepage_url, profile_url, bio,
                ai_relevance_score,
                scholar_source, h_index, citation_count, paper_count, h_index_5y,
                recent_papers, scholar_interests, scholar_url,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                name_en = COALESCE(NULLIF(excluded.name_en, ''), name_en),
                title = COALESCE(NULLIF(excluded.title, ''), title),
                research_areas = excluded.research_areas,
                email = COALESCE(NULLIF(excluded.email, ''), email),
                phone = COALESCE(NULLIF(excluded.phone, ''), phone),
                homepage_url = COALESCE(NULLIF(excluded.homepage_url, ''), homepage_url),
                profile_url = COALESCE(NULLIF(excluded.profile_url, ''), profile_url),
                bio = COALESCE(NULLIF(excluded.bio, ''), bio),
                ai_relevance_score = excluded.ai_relevance_score,
                scholar_source = COALESCE(NULLIF(excluded.scholar_source, ''), scholar_source),
                h_index = CASE WHEN excluded.h_index > 0 THEN excluded.h_index ELSE h_index END,
                citation_count = CASE WHEN excluded.citation_count > 0 THEN excluded.citation_count ELSE citation_count END,
                paper_count = CASE WHEN excluded.paper_count > 0 THEN excluded.paper_count ELSE paper_count END,
                h_index_5y = CASE WHEN excluded.h_index_5y > 0 THEN excluded.h_index_5y ELSE h_index_5y END,
                recent_papers = CASE WHEN excluded.recent_papers != '[]' THEN excluded.recent_papers ELSE recent_papers END,
                scholar_interests = CASE WHEN excluded.scholar_interests != '[]' THEN excluded.scholar_interests ELSE scholar_interests END,
                scholar_url = COALESCE(NULLIF(excluded.scholar_url, ''), scholar_url),
                updated_at = CURRENT_TIMESTAMP
        """, (
            prof.id, prof.name, prof.name_en, prof.university, prof.department, prof.title,
            json.dumps(prof.research_areas, ensure_ascii=False),
            prof.email, prof.phone, prof.homepage_url, prof.profile_url, prof.bio,
            prof.ai_relevance_score,
            scholar.source, scholar.h_index, scholar.citation_count,
            scholar.paper_count, scholar.h_index_5y,
            json.dumps(scholar.recent_papers, ensure_ascii=False),
            json.dumps(scholar.interests, ensure_ascii=False),
            scholar.scholar_url,
        ))
        self.conn.commit()

    def upsert_social_item(self, professor_id: str, item: SocialItem):
        """Insert or update a social media item."""
        if not item.url:
            return
        self.conn.execute("""
            INSERT INTO social_items (professor_id, platform, title, url, description, date)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(professor_id, url) DO UPDATE SET
                title = excluded.title,
                description = excluded.description,
                date = COALESCE(NULLIF(excluded.date, ''), date)
        """, (professor_id, item.platform, item.title, item.url, item.description, item.date))
        self.conn.commit()

    def get_professor(self, prof_id: str) -> Optional[ProfessorFull]:
        """Get a single professor by ID."""
        row = self.conn.execute("SELECT * FROM professors WHERE id = ?", (prof_id,)).fetchone()
        if not row:
            return None
        return self._row_to_professor_full(row)

    def get_all_professors(self) -> list[ProfessorFull]:
        """Get all professors."""
        rows = self.conn.execute(
            "SELECT * FROM professors ORDER BY ai_relevance_score DESC, h_index DESC"
        ).fetchall()
        return [self._row_to_professor_full(row) for row in rows]

    def get_professors_by_university(self, university: str) -> list[ProfessorFull]:
        """Get professors filtered by university name."""
        rows = self.conn.execute(
            "SELECT * FROM professors WHERE university = ? ORDER BY ai_relevance_score DESC",
            (university,)
        ).fetchall()
        return [self._row_to_professor_full(row) for row in rows]

    def get_professor_ids(self) -> set[str]:
        """Get all existing professor IDs (for skip-if-exists logic)."""
        rows = self.conn.execute("SELECT id FROM professors").fetchall()
        return {row["id"] for row in rows}

    def count(self) -> int:
        """Count total professors."""
        return self.conn.execute("SELECT COUNT(*) FROM professors").fetchone()[0]

    def _row_to_professor_full(self, row: sqlite3.Row) -> ProfessorFull:
        """Convert a DB row to ProfessorFull."""
        social_rows = self.conn.execute(
            "SELECT * FROM social_items WHERE professor_id = ?", (row["id"],)
        ).fetchall()
        social = [
            SocialItem(
                platform=sr["platform"],
                title=sr["title"],
                url=sr["url"],
                description=sr["description"],
                date=sr["date"],
            )
            for sr in social_rows
        ]
        scholar = ScholarProfile(
            source=row["scholar_source"],
            h_index=row["h_index"],
            citation_count=row["citation_count"],
            paper_count=row["paper_count"],
            h_index_5y=row["h_index_5y"],
            recent_papers=json.loads(row["recent_papers"]),
            interests=json.loads(row["scholar_interests"]),
            scholar_url=row["scholar_url"],
        )
        return ProfessorFull(
            id=row["id"],
            name=row["name"],
            name_en=row["name_en"],
            university=row["university"],
            department=row["department"],
            title=row["title"],
            research_areas=json.loads(row["research_areas"]),
            email=row["email"],
            phone=row["phone"],
            homepage_url=row["homepage_url"],
            profile_url=row["profile_url"],
            bio=row["bio"],
            ai_relevance_score=row["ai_relevance_score"],
            scholar=scholar,
            social=social,
        )

    def export_json(self, output_path: Path = JSON_OUTPUT):
        """Export all data to JSON for the dashboard."""
        professors = self.get_all_professors()
        data = [p.to_dict() for p in professors]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return len(data)

    def export_csv(self, output_path: Path = CSV_OUTPUT):
        """Export all data to CSV for Excel analysis."""
        professors = self.get_all_professors()
        if not professors:
            return 0
        rows = [p.to_csv_row() for p in professors]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    def close(self):
        self.conn.close()
