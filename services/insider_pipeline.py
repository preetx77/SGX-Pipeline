from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
from database.insider_signal_repository import InsiderSignalRepository
import logging

# Optional Telegram notifier - gracefully handle if not installed
try:
    from notifications.telegram_notifier import TelegramNotifier
    TELEGRAM_AVAILABLE = True
except (ImportError, ModuleNotFoundError):
    TELEGRAM_AVAILABLE = False
    TelegramNotifier = None
    logging.warning("Telegram module not available - notifications disabled")

class InsiderPipeline:

    def __init__(self):
        self.extractor = DirectorDealingsExtractor()
        self.generator = InsiderSignalGenerator()
        self.notifier = None
        self.repository = InsiderSignalRepository()
        
        # Try to initialize notifier if available
        if TELEGRAM_AVAILABLE:
            try:
                self.notifier = TelegramNotifier()
                logging.info("TelegramNotifier initialized")
            except Exception as e:
                logging.warning(f"Failed to initialize TelegramNotifier: {e} (notifications disabled)")

    def process(self, announcement, documents):
        """
        Process insider dealing announcement with multi-transaction support.
        
        Returns:
            True if successfully processed (at least one signal generated/stored)
            False otherwise (no documents, extraction failed, all not actionable, etc.)
        """

        if not documents:
            logging.warning(f"No documents provided for {announcement.announcement_id}")
            return False

        document = documents[0]
        logging.info(f"Processing director dealing document: {document.filename}")

        try:
            # Extract ALL transactions (not just first)
            dealings = self.extractor.extract_all(announcement, document)
        except Exception as e:
            logging.error(f"Failed to extract dealings from {document.filename}: {e}")
            return False
        
        if not dealings:
            logging.warning(f"No dealings extracted from {document.filename}")
            return False
        
        logging.info(f"Extracted {len(dealings)} dealing(s)")

        # Process each dealing
        signals = []
        for dealing in dealings:
            try:
                signal = self.generator.generate(dealing)
                logging.info(f"Signal generated: {signal.signal}, Type: {signal.signal_type}")
                
                # Check if signal already exists (prevent duplicates using announcement_id + trans_seq)
                if self.repository.exists_by_key(signal.announcement_id, signal.trans_seq):
                    logging.warning(f"Signal already exists for {signal.announcement_id}:{signal.trans_seq}, skipping")
                    continue
                
                try:
                    self.repository.insert(signal)
                    logging.info(f"Signal stored: {signal.announcement_id}:{signal.trans_seq}")
                    
                    # Only add to notification list if signal is actionable
                    if signal.signal:
                        signals.append(signal)
                except Exception as e:
                    logging.error(f"Failed to store signal: {e}")
                    continue
                    
            except Exception as e:
                logging.error(f"Failed to generate signal for dealing: {e}")
                continue

        if not signals:
            logging.debug("No actionable signals generated")
            return False
        
        # Aggregate and notify
        return self._aggregate_and_notify(signals, announcement)
    
    def _aggregate_and_notify(self, signals, announcement):
        """
        Aggregate signals from one filing into a single notification.
        
        Groups all signals from one announcement and calculates:
        - Net total shares (sum of all transactions)
        - Average price (weighted by shares)
        - Overall direction (BULLISH if majority buys, BEARISH if majority sells)
        
        Returns:
            True if notification sent, False otherwise
        """
        if not signals:
            return False
        
        # Calculate aggregates
        total_shares = 0
        total_value = 0.0
        buy_count = 0
        sell_count = 0
        
        for signal in signals:
            if signal.shares:
                total_shares += signal.shares
            if signal.value:
                total_value += signal.value
            
            if signal.direction == "BULLISH":
                buy_count += 1
            elif signal.direction == "BEARISH":
                sell_count += 1
        
        # Determine overall direction
        overall_direction = "BULLISH" if buy_count >= sell_count else "BEARISH" if sell_count > buy_count else "NEUTRAL"
        
        # Calculate average price
        avg_price = total_value / total_shares if total_shares > 0 else 0.0
        
        # Build notification message
        signal_count = len(signals)
        message = (
            f"Multiple insider transactions detected:\n"
            f"Announcement: {announcement.announcement_id}\n"
            f"Company: {announcement.company_name}\n"
            f"Stock: {announcement.stock_code}\n"
            f"Transactions: {signal_count}\n"
            f"Total shares: {total_shares:,}\n"
            f"Avg price: SGD {avg_price:.2f}\n"
            f"Direction: {overall_direction}\n"
        )
        
        logging.info(f"Aggregated notification: {signal_count} transactions, {total_shares:,} shares, avg SGD {avg_price:.2f}")
        
        if self.notifier:
            try:
                # Create a summary signal for notification
                summary_signal = signals[0]  # Use first signal as template
                summary_signal.shares = total_shares
                summary_signal.price = avg_price
                summary_signal.value = total_value
                summary_signal.direction = overall_direction
                summary_signal.reason = message
                
                self.notifier.notify(summary_signal)
                logging.info(f"Aggregated notification sent for {announcement.announcement_id}")
                return True
            except Exception as e:
                logging.error(f"Failed to send aggregated notification: {e}")
                return False
        else:
            logging.debug(f"Signals actionable but Telegram not available (skipping notification)")
            return True
