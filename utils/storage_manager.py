"""Storage management: PDF archival and disk space monitoring."""

import logging
import shutil
import os
from pathlib import Path
from datetime import datetime, timedelta


class StorageManager:
    """Manages disk space by archiving old PDFs and monitoring usage."""
    
    def __init__(self, archive_days=7):
        """
        Args:
            archive_days: Move PDFs older than this many days to archive
        """
        self.raw_pdf_dir = Path("data/raw")
        self.archive_dir = Path("data/archive")
        self.archive_days = archive_days
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        
    def archive_old_pdfs(self):
        """Move PDFs older than archive_days to archive directory."""
        if not self.raw_pdf_dir.exists():
            return 0
        
        cutoff_time = datetime.now() - timedelta(days=self.archive_days)
        archived_count = 0
        archived_size = 0
        
        for pdf_file in self.raw_pdf_dir.glob('**/*.pdf'):
            # Check file age
            file_mtime = datetime.fromtimestamp(pdf_file.stat().st_mtime)
            
            if file_mtime < cutoff_time:
                try:
                    # Create archive structure
                    relative_path = pdf_file.relative_to(self.raw_pdf_dir)
                    archive_path = self.archive_dir / relative_path
                    archive_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Move file
                    shutil.move(str(pdf_file), str(archive_path))
                    archived_count += 1
                    archived_size += archive_path.stat().st_size
                    
                except Exception as e:
                    logging.warning(f"Failed to archive {pdf_file}: {e}")
        
        if archived_count > 0:
            size_mb = archived_size / (1024 * 1024)
            logging.info(
                f"Archived {archived_count} PDFs ({size_mb:.1f} MB) "
                f"older than {self.archive_days} days"
            )
        
        return archived_count
    
    def get_disk_usage(self):
        """Get current disk usage percentage."""
        try:
            stat = shutil.disk_usage('/')
            used_percent = (stat.used / stat.total) * 100
            return {
                'total_gb': stat.total / (1024**3),
                'used_gb': stat.used / (1024**3),
                'free_gb': stat.free / (1024**3),
                'used_percent': used_percent
            }
        except Exception as e:
            logging.error(f"Failed to get disk usage: {e}")
            return None
    
    def check_disk_space(self, threshold_percent=80):
        """Check if disk usage exceeds threshold and log warning."""
        usage = self.get_disk_usage()
        if not usage:
            return False
        
        if usage['used_percent'] >= threshold_percent:
            logging.warning(
                f"Disk space critical: {usage['used_percent']:.1f}% used "
                f"({usage['used_gb']:.1f} GB / {usage['total_gb']:.1f} GB). "
                f"Free: {usage['free_gb']:.1f} GB"
            )
            return True
        
        return False
    
    def cleanup_old_logs(self, keep_days=7):
        """Delete log files older than keep_days (RotatingFileHandler keeps only 3)."""
        log_dir = Path("logs")
        if not log_dir.exists():
            return 0
        
        cutoff_time = datetime.now() - timedelta(days=keep_days)
        deleted_count = 0
        freed_size = 0
        
        for log_file in log_dir.glob('*.log*'):
            # Skip currently active log
            if log_file.name == 'sgx_pipeline.log':
                continue
            
            try:
                file_mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
                if file_mtime < cutoff_time:
                    freed_size += log_file.stat().st_size
                    log_file.unlink()
                    deleted_count += 1
            except Exception as e:
                logging.warning(f"Failed to delete {log_file}: {e}")
        
        if deleted_count > 0:
            size_mb = freed_size / (1024 * 1024)
            logging.info(
                f"Cleaned up {deleted_count} old log files, freed {size_mb:.1f} MB"
            )
        
        return deleted_count
