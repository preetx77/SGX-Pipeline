from database.announcement_repository import AnnouncementRepository
from database.document_repository import DocumentRepository
from notifications.telegram_notifier import TelegramNotifier
from services.insider_pipeline import InsiderPipeline
from events.event_engine import EventEngine
from state.state_manager import StateManager
from core.classifier import classify
from core.event_type import EventType
from utils.progress_display import ProgressDisplay

import logging
import time

class SGXWatcher:

    def __init__(self):

        self.repo = AnnouncementRepository()
        self.doc_repo = DocumentRepository()
        self.insider_pipeline = InsiderPipeline()
        self.event_engine = EventEngine()
        self.state = StateManager()
        self.notifier = TelegramNotifier()

    def run_once(self):

        cycle_start = time.time()
        
        logging.info("Checking for new announcements...")

        last_processed = self.state.get_last_id()

        logging.info(
            "Last checkpoint: %s",
            last_processed or "None (first run)"
        )

        announcements = self.repo.get_after(last_processed)

        if not announcements:

            logging.info("No new announcements.")
            # Update checkpoint even if no new announcements (for heartbeat tracking)
            if last_processed:
                self.state.save_last_id(last_processed)
                logging.debug("Checkpoint refreshed (no new announcements).")

            cycle_elapsed = time.time() - cycle_start
            progress_line = ProgressDisplay.format_watcher_summary(0, 0, 0, cycle_elapsed)
            print(progress_line)
            
            return

        logging.info(
            "Found %d new announcement(s)",
            len(announcements)
        )

        newest_id = last_processed
        signals_sent = 0
        alerts_sent = 0

        for announcement in announcements:

            logging.info(
                "Processing [%s] %s",
                announcement.stock_code,
                announcement.company_name
            )

            # Classify announcement
            classification = classify(announcement)
            logging.info(
                f"Classification: {classification.event_type.value} | "
                f"Priority: {classification.priority.label}"
            )

            # Process insider dealings with documents
            signal_sent = False
            documents = self.doc_repo.get_documents_by_announcement(
                announcement.announcement_id
            )
            
            if documents:
                try:
                    signal_sent = self.insider_pipeline.process(announcement, documents)
                    if signal_sent:
                        signals_sent += 1
                except Exception as e:
                    logging.error(
                        f"Failed to process insider pipeline for {announcement.announcement_id}: {e}"
                    )

            # Process corporate events
            events = self.event_engine.process(announcement)

            for event in events:
                logging.info(
                    f"Corporate event detected: {event.event_type} - {event.title}"
                )

            # Notify based on classification priority
            # Fallback: send generic notification if insider signal wasn't sent
            if classification.priority.notify and not signal_sent:
                try:
                    # Simple direct notification for non-insider high-priority events
                    message = (
                        f"[{classification.event_type.value.upper()}] "
                        f"{announcement.stock_code}\n\n"
                        f"Company: {announcement.company_name}\n"
                        f"Title: {announcement.title}\n"
                        f"Priority: {classification.priority.label}\n"
                        f"Date: {announcement.submission_date}"
                    )
                    self.notifier.loop.run_until_complete(
                        self.notifier._send(message)
                    )
                    alerts_sent += 1
                    logging.info(
                        f"Generic notification sent for {announcement.announcement_id} "
                        f"({classification.event_type.value})"
                    )
                except Exception as e:
                    logging.error(
                        f"Failed to send generic notification for {announcement.announcement_id}: {e}"
                    )

            newest_id = announcement.announcement_id

        if newest_id is not None:
            self.state.save_last_id(newest_id)
            logging.info("Checkpoint updated.")

        # Display progress summary
        cycle_elapsed = time.time() - cycle_start
        progress_line = ProgressDisplay.format_watcher_summary(
            len(announcements), 
            signals_sent, 
            alerts_sent, 
            cycle_elapsed
        )
        print(progress_line)
