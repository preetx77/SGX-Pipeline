"""Lightweight real-time health monitoring for SGX Pipeline."""

import os
import psutil
import sqlite3
from pathlib import Path
from datetime import datetime
from collections import deque


class HealthMonitor:
    """Efficient real-time system health tracking."""
    
    def __init__(self):
        self.db_path = Path("database/database.db")
        self.process = psutil.Process()
        self.start_time = datetime.now()
        
        # Rolling window of last 20 events
        self.events = deque(maxlen=20)
        self.last_alert_count = 0
        self.last_error_count = 0
    
    def get_process_stats(self):
        """Get current process memory and status."""
        try:
            mem_info = self.process.memory_info()
            return {
                'memory_mb': mem_info.rss / (1024 * 1024),
                'cpu_percent': self.process.cpu_percent(interval=0.1),
                'running': self.process.status() == 'running'
            }
        except Exception:
            return None
    
    def get_disk_stats(self):
        """Get disk usage efficiently."""
        try:
            stat = os.statvfs('/')
            total = stat.f_blocks * stat.f_frsize
            used = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
            percent = (used / total * 100) if total > 0 else 0
            return {
                'used_percent': percent,
                'used_gb': used / (1024**3),
                'free_gb': (stat.f_bavail * stat.f_frsize) / (1024**3)
            }
        except Exception:
            return None
    
    def get_db_stats(self):
        """Get database stats without expensive queries."""
        try:
            if not self.db_path.exists():
                return None
            
            db_size_mb = self.db_path.stat().st_size / (1024 * 1024)
            
            conn = sqlite3.connect(str(self.db_path), timeout=2)
            cursor = conn.cursor()
            
            # Fast count queries
            cursor.execute("SELECT COUNT(*) FROM announcements")
            total_ann = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM signals")
            total_signals = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM documents")
            total_docs = cursor.fetchone()[0]
            
            conn.close()
            
            return {
                'size_mb': db_size_mb,
                'announcements': total_ann,
                'signals': total_signals,
                'documents': total_docs
            }
        except Exception:
            return None
    
    def get_log_tail(self, lines=5):
        """Get last N log lines efficiently."""
        try:
            log_file = Path("logs/sgx_pipeline.log")
            if not log_file.exists():
                return []
            
            # Read last 2KB to get recent lines
            with open(log_file, 'rb') as f:
                f.seek(0, 2)
                file_size = f.tell()
                read_size = min(2048, file_size)
                f.seek(file_size - read_size)
                content = f.read().decode('utf-8', errors='ignore')
                
            last_lines = content.split('\n')[-lines:]
            return [line for line in last_lines if line.strip()]
        except Exception:
            return []
    
    def get_realtime_stats(self):
        """Efficiently get all health stats for display."""
        return {
            'timestamp': datetime.now().isoformat(),
            'uptime_hours': (datetime.now() - self.start_time).total_seconds() / 3600,
            'process': self.get_process_stats(),
            'disk': self.get_disk_stats(),
            'database': self.get_db_stats(),
            'recent_logs': self.get_log_tail(3)
        }


def format_health_display(stats):
    """Format stats for terminal display."""
    if not stats:
        return "Unable to retrieve stats"
    
    lines = []
    lines.append("╔" + "═" * 78 + "╗")
    lines.append("║" + f" SGX PIPELINE REAL-TIME HEALTH MONITOR".ljust(78) + "║")
    lines.append("║" + f" {stats['timestamp']}".ljust(78) + "║")
    lines.append("╠" + "═" * 78 + "╣")
    
    # Process stats
    if stats['process']:
        p = stats['process']
        status_icon = "✓" if p['running'] else "✗"
        lines.append("║" + f" {status_icon} PROCESS | Memory: {p['memory_mb']:.1f}MB | CPU: {p['cpu_percent']:.1f}%".ljust(78) + "║")
    
    # Disk stats
    if stats['disk']:
        d = stats['disk']
        disk_icon = "⚠" if d['used_percent'] > 85 else "✓"
        lines.append("║" + f" {disk_icon} DISK | {d['used_percent']:.1f}% used ({d['used_gb']:.1f}GB) | Free: {d['free_gb']:.1f}GB".ljust(78) + "║")
    
    # Database stats
    if stats['database']:
        db = stats['database']
        lines.append("║" + f" 📊 DATABASE | Size: {db['size_mb']:.1f}MB | Announcements: {db['announcements']} | Signals: {db['signals']}".ljust(78) + "║")
    
    lines.append("╠" + "═" * 78 + "╣")
    
    # Recent logs
    if stats['recent_logs']:
        lines.append("║" + " RECENT LOGS (last 3):".ljust(78) + "║")
        for log in stats['recent_logs'][-3:]:
            truncated = log[:76] if len(log) > 76 else log
            lines.append("║ " + truncated.ljust(76) + " ║")
    
    lines.append("║" + f" Uptime: {stats['uptime_hours']:.1f}h".ljust(78) + "║")
    lines.append("╚" + "═" * 78 + "╝")
    
    return "\n".join(lines)
