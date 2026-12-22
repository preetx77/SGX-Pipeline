"""Test database migration for trans_seq column."""

import sqlite3
import tempfile
from pathlib import Path
from database.database import DatabaseManager


def test_migration_rebuilds_table_with_trans_seq():
    """Test that migration rebuilds insider_signals with (announcement_id, trans_seq) UNIQUE constraint."""
    
    # Create a temporary database with OLD schema (column-level UNIQUE on announcement_id)
    with tempfile.TemporaryDirectory() as tmpdir:
        old_db_path = Path(tmpdir) / "old_database.db"
        
        # Create old schema database (from git commit 79faa30)
        conn = sqlite3.connect(old_db_path)
        cursor = conn.cursor()
        
        # Create announcements table (required for FK)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS announcements (
                announcement_id TEXT PRIMARY KEY
            )
        """)
        
        # Old schema: insider_signals with column-level UNIQUE(announcement_id), no trans_seq
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS insider_signals (
                signal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                announcement_id TEXT NOT NULL UNIQUE,
                company_name TEXT,
                stock_code TEXT,
                director_name TEXT,
                filer_type TEXT DEFAULT 'DIRECTOR',
                is_corporate_entity INTEGER DEFAULT 0,
                signal INTEGER,
                signal_type TEXT,
                direction TEXT,
                decision TEXT,
                confidence REAL,
                shares INTEGER,
                price REAL,
                value REAL,
                direct_interest_before INTEGER,
                direct_interest_after INTEGER,
                created_at TEXT
            )
        """)
        
        # Insert test announcement
        cursor.execute("INSERT INTO announcements VALUES ('TEST001')")
        
        # Insert old test data (no trans_seq)
        cursor.execute("""
            INSERT INTO insider_signals (announcement_id, company_name, stock_code, director_name, signal, signal_type, direction, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ('TEST001', 'TEST CORP', 'TST', 'John Doe', 1, 'INSIDER_BUY', 'BULLISH', 95.0))
        
        conn.commit()
        conn.close()
        
        # Patch DatabaseManager to use our temp database
        original_init = DatabaseManager.__init__
        
        def patched_init(self):
            self.db_path = old_db_path
            self.connection = sqlite3.connect(
                self.db_path,
                timeout=10.0,
                check_same_thread=False
            )
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.cursor = self.connection.cursor()
            # Skip schema init since DB already exists with old schema
            self._run_migrations()
        
        DatabaseManager.__init__ = patched_init
        
        try:
            # Create database manager - this should run migration
            db = DatabaseManager()
            
            # Verify trans_seq column exists
            cursor = db.connection.cursor()
            cursor.execute("PRAGMA table_info(insider_signals)")
            columns = [row[1] for row in cursor.fetchall()]
            
            assert 'trans_seq' in columns, "trans_seq column not added by migration"
            
            # Verify unique index exists
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type='index' AND name='idx_announcement_trans_seq'
            """)
            index_row = cursor.fetchone()
            assert index_row is not None, "Unique index not created"
            
            # Verify old data migrated with trans_seq='A'
            cursor.execute("SELECT trans_seq, company_name FROM insider_signals WHERE announcement_id = 'TEST001'")
            row = cursor.fetchone()
            assert row is not None, "Old data lost during migration"
            assert row['trans_seq'] == 'A', f"Expected trans_seq='A', got {row['trans_seq']}"
            assert row['company_name'] == 'TEST CORP', "Data corrupted during migration"
            
            db.close()
            
        finally:
            DatabaseManager.__init__ = original_init


def test_migration_allows_multiple_trans_seq_per_announcement():
    """Test that after migration, we can insert multiple transactions per announcement."""
    
    with tempfile.TemporaryDirectory() as tmpdir:
        old_db_path = Path(tmpdir) / "multi_db.db"
        
        # Create old schema database
        conn = sqlite3.connect(old_db_path)
        cursor = conn.cursor()
        
        # Create announcements table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS announcements (
                announcement_id TEXT PRIMARY KEY
            )
        """)
        
        # Old schema
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS insider_signals (
                signal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                announcement_id TEXT NOT NULL UNIQUE,
                company_name TEXT,
                stock_code TEXT,
                director_name TEXT,
                filer_type TEXT DEFAULT 'DIRECTOR',
                is_corporate_entity INTEGER DEFAULT 0,
                signal INTEGER,
                signal_type TEXT,
                direction TEXT,
                decision TEXT,
                confidence REAL,
                shares INTEGER,
                price REAL,
                value REAL,
                direct_interest_before INTEGER,
                direct_interest_after INTEGER,
                created_at TEXT
            )
        """)
        
        # Insert test data
        cursor.execute("INSERT INTO announcements VALUES ('MULTI001')")
        cursor.execute("""
            INSERT INTO insider_signals (announcement_id, company_name, stock_code, director_name, signal, signal_type, direction, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ('MULTI001', 'MULTI CORP', 'MUL', 'Director A', 1, 'INSIDER_BUY', 'BULLISH', 95.0))
        
        conn.commit()
        conn.close()
        
        # Patch and migrate
        original_init = DatabaseManager.__init__
        
        def patched_init(self):
            self.db_path = old_db_path
            self.connection = sqlite3.connect(
                self.db_path,
                timeout=10.0,
                check_same_thread=False
            )
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.cursor = self.connection.cursor()
            self._run_migrations()
        
        DatabaseManager.__init__ = patched_init
        
        try:
            db = DatabaseManager()
            
            # Insert second transaction with same announcement_id but different trans_seq
            db.execute("""
                INSERT INTO insider_signals (announcement_id, trans_seq, company_name, stock_code, director_name, signal, signal_type, direction, confidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, ('MULTI001', 'B', 'MULTI CORP', 'MUL', 'Director B', 1, 'INSIDER_SELL', 'BEARISH', 95.0))
            
            # Verify both rows exist
            cursor = db.connection.cursor()
            cursor.execute("SELECT trans_seq FROM insider_signals WHERE announcement_id = 'MULTI001' ORDER BY trans_seq")
            rows = cursor.fetchall()
            
            assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
            assert rows[0]['trans_seq'] == 'A', "First row should be trans_seq='A'"
            assert rows[1]['trans_seq'] == 'B', "Second row should be trans_seq='B'"
            
            db.close()
            
        finally:
            DatabaseManager.__init__ = original_init


if __name__ == "__main__":
    test_migration_rebuilds_table_with_trans_seq()
    print("✓ Migration rebuilds table with trans_seq")
    
    test_migration_allows_multiple_trans_seq_per_announcement()
    print("✓ Can insert multiple trans_seq per announcement after migration")
