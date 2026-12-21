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

        # Process ALL documents in the announcement
        all_signals = []
        for doc_idx, document in enumerate(documents):
            logging.info(f"Processing document {doc_idx + 1}/{len(documents)}: {document.filename}")

            try:
                # Extract ALL transactions (not just first)
                dealings = self.extractor.extract_all(announcement, document)
            except Exception as e:
                logging.error(f"Failed to extract dealings from {document.filename}: {e}")
                continue  # Skip this document, process next one
            
            if not dealings:
                logging.warning(f"No dealings extracted from {document.filename}")
                continue

            logging.info(f"Extracted {len(dealings)} dealing(s)")

            # Process each dealing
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
                            all_signals.append(signal)
                    except Exception as e:
                        logging.error(f"Failed to store signal: {e}")
                        continue
                        
                except Exception as e:
                    logging.error(f"Failed to generate signal for dealing: {e}")
                    continue

        if not all_signals:
            logging.debug("No actionable signals generated")
            return False
        
        # Aggregate and notify
        return self._aggregate_and_notify(all_signals, announcement)
    
    def _aggregate_and_notify(self, signals, announcement):
        """
        Aggregate signals from one filing into a single notification.
        
        Business rules:
        - Net shares = sum(buys) - sum(sells) across ACTIONABLE market transactions
        - Show buys and sells separately: "Bought 181,100 @ avg SGD 0.31 | Sold 0"
        - Overall direction = sign of net VALUE (SGD), not count of transactions
        - Net zero VALUE -> NEUTRAL
        - Single transaction sends normal single message (not "Multiple...")
        
        Returns:
            True if notification sent, False otherwise
        """
        if not signals:
            return False
        
        # Separate buys and sells
        buy_signals = [s for s in signals if s.direction == "BULLISH" and s.shares]
        sell_signals = [s for s in signals if s.direction == "BEARISH" and s.shares]
        
        # Calculate totals for buys
        total_buy_shares = sum(s.shares for s in buy_signals)
        total_buy_value = sum(s.value for s in buy_signals if s.value)
        avg_buy_price = total_buy_value / total_buy_shares if total_buy_shares > 0 else 0.0
        
        # Calculate totals for sells
        total_sell_shares = sum(s.shares for s in sell_signals)
        total_sell_value = sum(s.value for s in sell_signals if s.value)
        avg_sell_price = total_sell_value / total_sell_shares if total_sell_shares > 0 else 0.0
        
        # Net values
        net_shares = total_buy_shares - total_sell_shares
        net_value = total_buy_value - total_sell_value
        
        # Overall direction based on net VALUE sign
        if net_value > 0:
            overall_direction = "BULLISH"
        elif net_value < 0:
            overall_direction = "BEARISH"
        else:
            overall_direction = "NEUTRAL"
        
        # Build message
        signal_count = len(signals)
        
        if signal_count == 1:
            # Single transaction: use normal single message, not "Multiple..."
            signal = signals[0]
            message = (
                f"Insider transaction detected:\n"
                f"Company: {announcement.company_name}\n"
                f"Stock: {announcement.stock_code}\n"
                f"Director: {signal.director_name}\n"
                f"Type: {signal.signal_type}\n"
                f"Shares: {signal.shares:,}\n"
                f"Price: SGD {signal.price:.4f}\n" if signal.price else f"Value: SGD {signal.value:,.2f}\n"
                f"Direction: {signal.direction}\n"
            )
        else:
            # Multiple transactions: show aggregated buys and sells
            buy_str = f"Bought {total_buy_shares:,} @ avg SGD {avg_buy_price:.4f}" if total_buy_shares > 0 else "Bought 0"
            sell_str = f"Sold {total_sell_shares:,} @ avg SGD {avg_sell_price:.4f}" if total_sell_shares > 0 else "Sold 0"
            
            message = (
                f"Multiple insider transactions detected:\n"
                f"Company: {announcement.company_name}\n"
                f"Stock: {announcement.stock_code}\n"
                f"Transactions: {signal_count}\n"
                f"{buy_str} | {sell_str}\n"
                f"Net shares: {net_shares:+,}\n"
                f"Direction: {overall_direction}\n"
            )
        
        logging.info(f"Aggregated notification: {signal_count} transactions, net SGD {net_value:,.2f}")
        
        if self.notifier:
            try:
                # Create a summary signal for notification
                summary_signal = signals[0]  # Use first signal as template
                summary_signal.shares = net_shares
                summary_signal.price = avg_buy_price if total_buy_shares > 0 else (avg_sell_price if total_sell_shares > 0 else 0.0)
                summary_signal.value = net_value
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
