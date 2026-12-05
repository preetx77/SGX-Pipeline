"""Smart progress display for console output during system operation."""

import time
from datetime import datetime


class ProgressDisplay:
    """Format and display real-time progress for ingestor and watcher cycles."""
    
    @staticmethod
    def format_ingestor_summary(summary, elapsed_seconds):
        """
        Format market ingestor cycle summary for console output.
        
        Args:
            summary: dict with keys: total_companies, total_fetched, total_inserted, total_skipped
            elapsed_seconds: float, cycle duration in seconds
        
        Returns:
            Formatted string for console output
        """
        total = summary["total_companies"]
        fetched = summary["total_fetched"]
        inserted = summary["total_inserted"]
        skipped = summary["total_skipped"]
        
        # Calculate percentages
        fetch_pct = (fetched / total * 100) if total > 0 else 0
        insert_pct = (inserted / fetched * 100) if fetched > 0 else 0
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        return (
            f"[{timestamp}] ✓ MARKET SYNC | "
            f"Companies: {total} | "
            f"Fetched: {fetched} ({fetch_pct:.1f}%) | "
            f"New: {inserted} | "
            f"Skipped: {skipped} | "
            f"Time: {elapsed_seconds:.1f}s"
        )
    
    @staticmethod
    def format_watcher_summary(announcements_found, signals_sent, alerts_sent, elapsed_seconds):
        """
        Format watcher cycle summary for console output.
        
        Args:
            announcements_found: int, new announcements found
            signals_sent: int, insider trading signals generated
            alerts_sent: int, alerts sent via Telegram
            elapsed_seconds: float, cycle duration in seconds
        
        Returns:
            Formatted string for console output
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if announcements_found == 0:
            return (
                f"[{timestamp}] ○ WATCHER | "
                f"No new announcements | "
                f"Time: {elapsed_seconds:.1f}s"
            )
        
        return (
            f"[{timestamp}] ◆ WATCHER | "
            f"Announcements: {announcements_found} | "
            f"Signals: {signals_sent} | "
            f"Alerts: {alerts_sent} | "
            f"Time: {elapsed_seconds:.1f}s"
        )
    
    @staticmethod
    def startup_banner(watchlist_size):
        """
        Display startup banner with system configuration.
        
        Args:
            watchlist_size: int, number of companies in watchlist
        """
        banner = f"""
╔═══════════════════════════════════════════════════════════╗
║          SGX INSIDER TRADING MONITORING SYSTEM            ║
╠═══════════════════════════════════════════════════════════╣
║  Watchlist: {watchlist_size} companies                             ║
║  Mode: Continuous monitoring with smart progress display ║
║  Intervals: Market sync every 60s | Watcher every 5s     ║
╚═══════════════════════════════════════════════════════════╝
"""
        return banner
