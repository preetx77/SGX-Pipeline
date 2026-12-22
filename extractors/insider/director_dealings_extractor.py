import re
import logging

from models.director_dealing import DirectorDealing
from classifiers.director_dealings_classifier import DirectorDealingsClassifier
from modules.xfa_extractor import XFAExtractor


class DirectorDealingsExtractor:

    def __init__(self):
        """Initialize with classifier for transaction type detection."""
        self.classifier = DirectorDealingsClassifier()

    def extract(self, announcement, document):
        """
        Extract director dealing information from announcement and document.
        XFA FIRST: Try XFA extraction, fall back to text extraction if no XFA.
        
        Returns a DirectorDealing object (or list for future multi-transaction support).
        If XFA has multiple transactions, extract returns ONE dealing for the first transaction.
        (Caller should use extract_all() to get all transactions.)
        """
        
        dealing = self._extract_first(announcement, document)
        return dealing
    
    def extract_all(self, announcement, document):
        """Extract ALL transactions from a filing (multi-trans support).
        
        Returns a list of DirectorDealing objects, one per transaction.
        If only one transaction, returns a list with one element.
        """
        text = document.text if document else ""
        pdf_path = document.local_path if hasattr(document, 'local_path') and document.local_path else None

        logging.debug("\n" + "=" * 100)
        logging.debug("DIRECTOR DEALINGS PDF EXTRACTION (ALL TRANSACTIONS)")
        
        # Try XFA extraction first
        xfa_data = None
        extraction_source = "text"  # default
        
        if pdf_path:
            xfa_data = XFAExtractor.extract_from_pdf(pdf_path)
            if xfa_data:
                extraction_source = "xfa"
                logging.info(f"XFA extraction successful for {pdf_path}")
        
        if xfa_data and xfa_data.get('transactions'):
            # XFA: Return one dealing per transaction
            dealings = []
            for trans in xfa_data['transactions']:
                dealing = self._extract_from_xfa_transaction(announcement, xfa_data, trans, extraction_source)
                dealings.append(dealing)
            return dealings
        elif xfa_data:
            # XFA but no transactions
            dealing = self._extract_first(announcement, document)
            return [dealing] if dealing else []
        else:
            # Fall back to text extraction (single dealing)
            dealing = self._extract_from_text(announcement, text, extraction_source)
            return [dealing] if dealing else []
    
    def _extract_first(self, announcement, document):
        """Extract first transaction only (backward compatible)."""
        text = document.text if document else ""
        pdf_path = document.local_path if hasattr(document, 'local_path') and document.local_path else None

        logging.debug("\n" + "=" * 100)
        logging.debug("DIRECTOR DEALINGS PDF EXTRACTION")
        
        # Try XFA extraction first
        xfa_data = None
        extraction_source = "text"  # default
        
        if pdf_path:
            xfa_data = XFAExtractor.extract_from_pdf(pdf_path)
            if xfa_data:
                extraction_source = "xfa"
                logging.info(f"XFA extraction successful for {pdf_path}")
        
        if xfa_data:
            # Use XFA data - more reliable
            dealing = self._extract_from_xfa(announcement, xfa_data, extraction_source)
        else:
            # Fall back to text extraction
            dealing = self._extract_from_text(announcement, text, extraction_source)
        
        return dealing
    
    def _extract_from_xfa(self, announcement, xfa_data, extraction_source):
        """Extract from XFA data, returning first transaction only."""
        
        # Get director/shareholder name
        director_name = xfa_data.get('director_name') or xfa_data.get('shareholder_name')
        
        # If no transactions, return empty dealing
        if not xfa_data.get('transactions'):
            return DirectorDealing(
                announcement_id=announcement.announcement_id,
                company_name=announcement.company_name,
                stock_code=announcement.stock_code,
                director_name=director_name,
                extraction_source=extraction_source
            )
        
        # Get first transaction only
        trans = xfa_data['transactions'][0]
        return self._extract_from_xfa_transaction(announcement, xfa_data, trans, extraction_source)
    
    def _extract_from_xfa_transaction(self, announcement, xfa_data, trans, extraction_source):
        """Extract one XFATransaction into a DirectorDealing.
        
        Args:
            announcement: Announcement object
            xfa_data: Dict from XFAExtractor (contains form_type, director/shareholder name, etc.)
            trans: XFATransaction object (one transaction from the filing)
            extraction_source: "xfa" or "text"
        """
        
        # Get director/shareholder name
        director_name = xfa_data.get('director_name') or xfa_data.get('shareholder_name')
        
        # Map XFA direction to transaction_type
        transaction_type = self._map_xfa_direction_to_transaction_type(
            trans.direction,
            trans.num_shares,
            trans.amt_consideration,
            trans.circumstances_code
        )
        
        # Calculate value
        value = None
        if trans.num_shares and trans.price_per_share:
            value = trans.num_shares * trans.price_per_share
        elif trans.amt_consideration:
            value = trans.amt_consideration
        
        return DirectorDealing(
            announcement_id=announcement.announcement_id,
            company_name=announcement.company_name,
            stock_code=announcement.stock_code,
            director_name=director_name,
            transaction_type=transaction_type,
            action=self.classifier.action(transaction_type),
            importance=self.classifier.importance(transaction_type),
            shares=trans.num_shares,
            price=trans.price_per_share,
            value=value,
            currency="SGD",
            dealing_date=trans.date,
            direct_interest_before=trans.holdings_before,
            direct_interest_after=trans.holdings_after,
            extraction_source=extraction_source,
            trans_seq=trans.trans_seq,
            circumstances_others=trans.circumstances_others
        )
    
    def _map_xfa_direction_to_transaction_type(self, direction, shares, consideration, circumstances_code):
        """Map XFA circumstances code and direction to transaction_type.
        
        Uses REAL circumstances table from Form 1/3 XFA templates:
          1 = Market acquisition
          2 = Off-market (married deals)
          3,5 = Physical settlement, Placement -> UNKNOWN (not actionable)
          4 = Rights issue
          6, 12 = Exercise of options -> OPTION_EXERCISE
          8 = Market disposal
          9 = Off-market disposal
          10, 11 = Employee awards -> SHARE_AWARD (not actionable)
          13, 14, 15 = Take-over, corporate action, others -> UNKNOWN (not actionable)
          
        Rules:
        1. If direction=NONE (no holdings change), always return UNKNOWN
        2. Check direction matches code (code 1 must have increase, code 8 must have decrease)
        3. Map using the table above
        4. Direction/code mismatches -> UNKNOWN
        5. Non-actionable codes -> UNKNOWN (never create signals)
        """
        
        # Rule 1: No holdings change
        if direction == "NONE":
            return "UNKNOWN"
        
        if not circumstances_code:
            return "UNKNOWN"
        
        try:
            code = int(circumstances_code)
        except (ValueError, TypeError):
            return "UNKNOWN"
        
        # Rule 2 & 3: Map code to transaction type, checking direction consistency
        
        # Market transactions
        if code == 1:
            # Code 1: Market acquisition
            if direction == "BUY":
                return "MARKET_PURCHASE"
            else:
                # Direction/code mismatch
                return "UNKNOWN"
        
        elif code == 8:
            # Code 8: Market disposal
            if direction == "SELL":
                return "MARKET_SELL"
            else:
                # Direction/code mismatch
                return "UNKNOWN"
        
        # Off-market transactions
        elif code == 2:
            # Code 2: Off-market (married deals)
            if direction == "BUY":
                return "OFF_MARKET_PURCHASE"
            else:
                return "UNKNOWN"
        
        elif code == 9:
            # Code 9: Off-market disposal
            if direction == "SELL":
                return "OFF_MARKET_SELL"
            else:
                return "UNKNOWN"
        
        # Employee options/awards
        elif code == 6 or code == 12:
            # Code 6, 12: Exercise of options
            return "OPTION_EXERCISE"
        
        elif code == 10 or code == 11:
            # Code 10, 11: Employee share awards (non-actionable)
            return "SHARE_AWARD"
        
        elif code == 4:
            # Code 4: Rights issue
            return "RIGHTS_ISSUE"
        
        # Non-actionable codes
        elif code in (3, 5, 13, 14, 15):
            # Physical settlement, Placement, Take-over, Corporate action, Others
            return "UNKNOWN"
        
        else:
            # Unknown code
            return "UNKNOWN"
    
    def _extract_from_text(self, announcement, text, extraction_source):
        """Extract from text using existing regex-based logic."""
        
        # Classify transaction type
        transaction_type = self.classifier.classify(text)
        
        # Extract fields
        shares = self.extract_shares(text)
        price = self.extract_price(text)
        
        # Calculate value
        value = None
        if shares is not None and price is not None:
            value = shares * price
        elif shares is not None:
            consideration = self.extract_consideration_amount(text)
            if consideration is not None:
                value = consideration
        
        return DirectorDealing(
            announcement_id=announcement.announcement_id,
            company_name=announcement.company_name,
            stock_code=announcement.stock_code,
            director_name=self.extract_director(text),
            transaction_type=transaction_type,
            action=self.classifier.action(transaction_type),
            importance=self.classifier.importance(transaction_type),
            shares=shares,
            price=price,
            value=value,
            currency="SGD",
            dealing_date=self.extract_date(text),
            direct_interest_before=self.extract_direct_interest_before(text),
            direct_interest_after=self.extract_direct_interest_after(text),
            extraction_source=extraction_source
        )
    
    @staticmethod
    def _parse_int(value):
        """Helper to parse int from string, return None if fails."""
        if not value:
            return None
        try:
            return int(str(value).replace(',', ''))
        except:
            return None


    def _extract_after_label(self, text: str, label: str):
        """
        Extract the first non-empty, non-numeric line after a label.
        
        Handles formats like:
            Name of Director/CEO:
            3.
            Yong Khai Weng
            4.
        """
        pattern = rf"{re.escape(label)}(.*?)(?:\n\n|\Z)"

        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE | re.DOTALL
        )

        if not match:
            return None

        block = match.group(1)
        lines = []

        for line in block.splitlines():
            line = line.strip()

            if not line:
                continue

            # Ignore numbering like "3." or "10."
            if re.fullmatch(r"\d+\.", line):
                continue

            lines.append(line)

        if not lines:
            return None

        return lines[0]


    def extract_direct_interest_after(self, text):

        match = re.search(

            r"Immediately after.*?No\. of ordinary voting shares/units held:\s*([\d,]+)",

            text,

            flags=re.DOTALL | re.IGNORECASE

        )

        if not match:
            return None

        return int(
            match.group(1).replace(",", "")
        )

    def extract_director(self, text):
        """
        Extract director name from Form 1/eFORM1.
        Returns the director name if found, None otherwise.
        """
        return self._extract_after_label(
            text , "Name of Director/CEO:"
        )

    def extract_substantial_shareholder(self, text):
        """
        Extract substantial shareholder name from Form 3/eFORM3.
        
        Tries patterns in order:
        1. "Name of Individual:" (submitter, often the actual person/entity)
        2. Name on separate line immediately before "Name of Substantial Shareholder" (form variant, less common)
        3. "Name of Substantial Shareholder/Unitholder:" with actual name (primary pattern)
        
        Returns the name if found, None otherwise.
        """
        # Pattern 1 (PRIMARY): Fall back to Individual submitter name first (most reliable)
        match = re.search(
            r"Name of Individual:\s*\n\s*(.+?)(?:\n|$)",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )
        
        if match:
            name = match.group(1).strip()
            if name and not name.startswith("(") and len(name) > 2:
                return name
        
        # Pattern 2 (VARIANT): Form variant where shareholder name appears on its own line right before the label
        # But only try this if Pattern 1 returned nothing (i.e., name field is empty)
        # This catches cases like "Lim Sok Cheng Julie" or "Messiah Limited" on their own line
        match = re.search(
            r"\n([A-Za-z][^\n]*(?:Limited|Ltd|Fund|Corporation|Company)?)\nName of Substantial Shareholder/Unitholder:",
            text,
            flags=re.DOTALL
        )
        
        if match:
            name = match.group(1).strip()
            # Validate it's a real name, not form instruction
            if 3 < len(name) < 120 and not any(x in name.lower() for x in ['part', 'general', 'form', 'please', 'effective date', 'version']):
                return name
        
        # Pattern 3: Try to extract actual shareholder name with the primary pattern
        # Look for the label and then the first real name-like line (skip checkboxes)
        match = re.search(
            r"Name of Substantial Shareholder/Unitholder:\s*\n\s*\d+\.\s*\n\s*(.+?)(?:\n|$)",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )
        
        if match:
            name = match.group(1).strip()
            # Skip if it's a checkbox/form instruction, not a real name
            if name and not name.startswith("Is ") and len(name) > 3:
                return name
        
        return None

    def extract_date(self, text):

        return self._extract_after_label(
        text,   
        "Date of acquisition of or change in interest:"
        )

    def extract_action(self, text):

        return None


    def extract_shares(self, text):
        """
        Extract number of shares from Form 1/Form 3.
        
        The form structure shows:
          5. Number of shares, units, rights, options, warrants...
             Exercise of 1,019,337 warrants to ordinary shares
          6. Amount of consideration...
        
        The actual count is in the description line, not the immediate next line.
        Need to extract the largest number in the "Number of shares" section.
        """
        import re
        
        # Find the "Number of shares" section, up to the next clause (e.g., "6. Amount")
        match = re.search(
            r"5\.\s*Number of shares.*?(?=\n\s*6\.|$)",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )
        
        if not match:
            return None
        
        section = match.group(0)
        
        # Find all numbers in this section (must have at least one digit, not just commas)
        # Pattern: one or more digits, optionally followed by comma-digit groups
        numbers = re.findall(r'\d{1,3}(?:,\d{3})*|\d+', section)
        
        if not numbers:
            return None
        
        # Filter: skip single/double digit numbers (clause numbers), 
        # return the first substantial number (100+)
        for num_str in numbers:
            try:
                num = int(num_str.replace(",", ""))
                if num >= 100:  # Likely a real count, not a clause number
                    return num
            except ValueError:
                # Skip malformed numbers
                continue
        
        # Fallback: if no large number found, return largest number found
        if numbers:
            try:
                return int(numbers[-1].replace(",", ""))
            except ValueError:
                pass
        
        return None

        

    def extract_price(self, text):
        """
        Extract transaction price per share from Form 1/Form 3.
        
        IMPORTANT: Only extracts UNIT PRICE (per-share prices).
        Total consideration amounts are NOT extracted here.
        
        Looks for patterns like:
        - "Price per share: SGD 0.50"
        - "Amount of consideration: S$1.31 per share"
        
        Note: "Amount of consideration: S$697,248.42" (without "per share") is NOT a unit price
        and should NOT be returned here. That value will be used directly as transaction value
        in the business logic, not multiplied by shares.
        """
        # Pattern 1: "Transaction price per share (SGD): X.XX" or "Price per share: ..."
        match = re.search(
            r"(?:Transaction price|Price).*?per share.*?:\s*(?:SGD|S\$)?\s*([\d.]+)",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )
        
        if match:
            try:
                return float(match.group(1))
            except (ValueError, IndexError):
                pass
        
        # Pattern 2: "Amount of consideration: S$X.XX per share" (explicit per-share indicator)
        match = re.search(
            r"Amount of consideration.*?(?:S\$|SGD)\s*([\d.]+)\s*per share",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )
        
        if match:
            try:
                return float(match.group(1))
            except (ValueError, IndexError):
                pass
        
        # NOTE: Deliberately NOT including Pattern 3 that was matching bare S$ amounts
        # because that would capture total consideration (S$697,248.42) and treat it as a per-share price
        
        return None

    def extract_consideration_amount(self, text):
        """
        Extract total consideration amount (not per-share).
        
        This extracts total transaction amounts like:
        - "Amount of consideration: S$697,248.42" (total, not per-share)
        - Used when price per share is not available
        
        Returns the total amount if found, None otherwise.
        """
        # Match "Amount of consideration: S$XXX,XXX.XX" where it's NOT followed by "per share"
        # Can span multiple lines
        lines = text.split('\n')
        for i, line in enumerate(lines):
            if 'Amount of consideration' in line:
                # Look ahead up to 3 lines to find the amount
                search_text = '\n'.join(lines[i:min(i+4, len(lines))])
                
                # Check if "per share" is present - if so, skip this
                if 'per share' in search_text.lower():
                    continue
                
                # Find currency amount
                match = re.search(
                    r"(?:S\$|SGD)\s*([\d,]+(?:\.\d{2})?)",
                    search_text,
                    flags=re.IGNORECASE
                )
                
                if match:
                    try:
                        return float(match.group(1).replace(",", ""))
                    except (ValueError, IndexError):
                        pass
        
        return None


    def extract_direct_interest_before(self, text):

        match = re.search(

            r"Immediately before.*?No\. of ordinary voting shares/units held:\s*([\d,]+)",

            text,

            flags=re.DOTALL | re.IGNORECASE

        )

        if not match:
            return None

        return int(
            match.group(1).replace(",", "")
        )
