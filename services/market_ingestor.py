import logging
import time

from services.announcement_service import AnnouncementService
from utils.progress_display import ProgressDisplay


class MarketIngestor:

    def __init__(self):
        self.service = AnnouncementService()

    def run_once(self, watchlist):

        cycle_start = time.time()
        
        logging.info("Starting market synchronization...")

        summary = self.service.sync_watchlist(watchlist)

        cycle_elapsed = time.time() - cycle_start
        
        # Format and display progress summary
        progress_line = ProgressDisplay.format_ingestor_summary(summary, cycle_elapsed)
        print(progress_line)  # Direct console output for real-time visibility
        
        # Also log to file for record-keeping
        logging.info(
            "Companies=%s | Fetched=%s | Inserted=%s | Skipped=%s | Time=%.1fs",
            summary["total_companies"],
            summary["total_fetched"],
            summary["total_inserted"],
            summary["total_skipped"],
            cycle_elapsed
        )

        return summary

    def close(self):
        self.service.close()
