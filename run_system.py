import logging
import threading
import time
import atexit
from pathlib import Path

from config.watchlist import WATCHLIST
from services.market_ingestor import MarketIngestor
from utils.logger import setup_logger
from utils.progress_display import ProgressDisplay
from utils.storage_manager import StorageManager
from watchers.sgx_watcher import SGXWatcher


INGEST_INTERVAL = 60
WATCH_INTERVAL = 5
STORAGE_CHECK_INTERVAL = 3600  # Check every hour

ingestor = None
watcher = None
storage_manager = None


def cleanup():
    """Clean up resources on shutdown"""
    global ingestor, watcher
    
    logging.info("Cleaning up resources...")
    
    # Remove process start file on clean shutdown
    try:
        Path("state/process_started.txt").unlink()
    except:
        pass


def validate_startup(watchlist):
    """Validate that watchlist was loaded with minimum required companies.
    
    Raises:
        ValueError: If fewer than expected companies loaded or duplicates found.
    """
    MIN_COMPANIES = len(watchlist)
    codes = [c.code for c in watchlist]
    unique_codes = set(codes)
    
    logging.info(f"WATCHLIST Configured: {len(watchlist)} Loaded: {len(codes)}")
    
    if len(codes) < MIN_COMPANIES:
        raise ValueError(
            f"STARTUP VALIDATION FAILED: "
            f"Configured {MIN_COMPANIES} companies but only loaded {len(codes)}"
        )
    
    if len(codes) != len(unique_codes):
        duplicates = [c for c in unique_codes if codes.count(c) > 1]
        raise ValueError(
            f"STARTUP VALIDATION FAILED: "
            f"Duplicate company codes detected: {duplicates}"
        )
    
    logging.info(f"Watchlist validation PASSED: {len(unique_codes)} unique codes")


def ingestor_loop():

    global ingestor
    ingestor = MarketIngestor()

    while True:

        try:
            cycle_start = time.time()
            ingestor.run_once(WATCHLIST)
            cycle_elapsed = time.time() - cycle_start
            
        except Exception:
            logging.exception("Market ingestor failed.")

        time.sleep(INGEST_INTERVAL)


def watcher_loop():

    global watcher
    watcher = SGXWatcher()

    while True:

        try:
            cycle_start = time.time()
            watcher.run_once()
            cycle_elapsed = time.time() - cycle_start
            
        except Exception:
            logging.exception("Watcher failed.")

        time.sleep(WATCH_INTERVAL)


def storage_loop():
    """Periodically archive old PDFs and check disk space."""
    global storage_manager
    
    while True:
        try:
            # Archive PDFs older than 7 days
            storage_manager.archive_old_pdfs()
            
            # Cleanup logs older than 7 days (beyond RotatingFileHandler rotation)
            storage_manager.cleanup_old_logs(keep_days=7)
            
            # Check disk space
            storage_manager.check_disk_space(threshold_percent=85)
            
        except Exception:
            logging.exception("Storage management failed.")
        
        time.sleep(STORAGE_CHECK_INTERVAL)


def main():

    global storage_manager
    
    setup_logger()
    
    # Initialize storage manager
    storage_manager = StorageManager(archive_days=7)
    
    # Display startup banner
    print(ProgressDisplay.startup_banner(len(WATCHLIST)))
    
    # Write process start time immediately
    from datetime import datetime
    process_start_file = Path("state/process_started.txt")
    process_start_file.parent.mkdir(parents=True, exist_ok=True)
    process_start_file.write_text(datetime.now().isoformat())
    
    # Register cleanup function
    atexit.register(cleanup)

    logging.info("Starting SGX Monitoring System...")
    
    # Validate watchlist on startup
    try:
        validate_startup(WATCHLIST)
    except ValueError as e:
        logging.error(str(e))
        raise
    
    # Log instrumentation startup message
    logging.info(
        "Comprehensive monitoring enabled: "
        "request counts, cache metrics, HTTP status distribution, "
        "error classification (DNS, timeout, connection drop, DB), "
        "company query coverage tracking"
    )

    threading.Thread(
        target=ingestor_loop,
        daemon=True
    ).start()

    threading.Thread(
        target=watcher_loop,
        daemon=True
    ).start()

    threading.Thread(
        target=storage_loop,
        daemon=True
    ).start()

    try:

        while True:
            time.sleep(1)

    except KeyboardInterrupt:

        logging.info("Stopping system...")
        cleanup()


if __name__ == "__main__":
    main()
