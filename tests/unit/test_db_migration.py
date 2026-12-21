"""Test database migration for trans_seq column."""

import sqlite3
import tempfile
import shutil
from pathlib import Path
from database.database import DatabaseManager


def test_migration_adds_trans_seq_column():
    """Test that migration adds trans_seq column to old-schema database."""
    
    # Create a temporary database with OLD schema (no trans_seq)
    with tempfile.TemporaryDirectory() as tmpdir:
        old_db_path = Path(tmpdir) / "old_database.db"
        
        # Create old schema database
        conn = sqlite3.connect(old_db_path)
        cursor = conn.cursor()
        
        # Old schema: insider_signals WITHOUT trans_seq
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
            # Skip schema init since DB already exists
            self._run_migrations()
        
        DatabaseManager.__init__ = patched_init
        
        try:
            # Create database manager - this should run migration
            db = DatabaseManager()
            
            # Verify trans_seq column now exists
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
            
            # Verify old data still exists
            cursor.execute("SELECT * FROM insider_signals WHERE announcement_id = 'TEST001'")
            row = cursor.fetchone()
            assert row is not None, "Old data lost during migration"
            assert row['company_name'] == 'TEST CORP', "Data corrupted during migration"
            
            db.close()
            
        finally:
            DatabaseManager.__init__ = original_init


if __name__ == "__main__":
    test_migration_adds_trans_seq_column()
    print("Migration test passed!")
