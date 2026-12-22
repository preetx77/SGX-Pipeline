#!/usr/bin/env python3
"""
XFA Form Extractor - REAL STRUCTURE IMPLEMENTATION
Extracts from verified SGX Form 1/3 XFA datasets.

Navigation: root (datasets) -> data -> SFA289 -> Form1|Form3 -> Part1|Part2|Part3
"""

import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from pypdf import PdfReader
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass


@dataclass
class XFATransaction:
    """Represents one transaction from XFA."""
    trans_seq: Optional[str] = None
    date: Optional[str] = None
    num_shares: Optional[int] = None
    shares_source: Optional[str] = None  # "parsed" or "derived"
    amt_consideration: Optional[float] = None
    price_per_share: Optional[float] = None
    direction: Optional[str] = None  # BUY, SELL, or NONE
    security_type: Optional[str] = None  # ord, opt, etc
    holdings_before: Optional[int] = None
    holdings_after: Optional[int] = None
    circumstances_code: Optional[str] = None
    circumstances_others: Optional[str] = None  # "Others" text field if present
    remarks: Optional[str] = None  # Additional remarks field


class XFAExtractor:
    """Extract structured data from XFA Form 1/3 PDFs."""
    
    @staticmethod
    def extract_xfa_datasets(pdf_path: str) -> Optional[str]:
        """Extract XFA datasets XML from PDF."""
        try:
            reader = PdfReader(pdf_path)
            
            if not hasattr(reader, 'xfa') or not reader.xfa:
                return None
            
            if 'datasets' not in reader.xfa:
                return None
            
            datasets = reader.xfa['datasets']
            
            if isinstance(datasets, bytes):
                return datasets.decode('utf-8', errors='ignore')
            
            return str(datasets)
        
        except Exception as e:
            logging.debug(f"Error extracting XFA datasets: {e}")
            return None
    
    @staticmethod
    def parse_xfa_xml(xfa_text: str) -> Optional[ET.Element]:
        """Parse XFA XML, return root element (datasets)."""
        try:
            root = ET.fromstring(xfa_text)
            return root
        except ET.ParseError as e:
            logging.debug(f"XFA XML parse error: {e}")
            return None
    
    @staticmethod
    def extract_text(elem) -> Optional[str]:
        """Extract and strip text from XML element."""
        if elem is None or elem.text is None:
            return None
        text = elem.text.strip()
        return text if text else None
    
    @staticmethod
    def parse_shares(value: Optional[str]) -> Optional[int]:
        """Parse shares from various formats:
        - '4,380,000'
        - '3,800 ordinary shares'
        - '100,000 shares'
        - 'N.A.' / 'Not applicable' -> None
        """
        if not value:
            return None
        
        value = value.strip()
        
        # Handle N.A. / Not applicable
        if value.upper() in ('N.A.', 'NOT APPLICABLE'):
            return None
        
        # Remove common suffixes like "ordinary shares", "shares", "options", etc.
        value = re.sub(r'\s*(ordinary\s+)?shares?.*$', '', value, flags=re.IGNORECASE).strip()
        
        try:
            # Remove commas and convert to int
            return int(value.replace(',', ''))
        except:
            return None
    
    @staticmethod
    def parse_consideration(value: Optional[str]) -> Optional[float]:
        """Parse consideration from various formats:
        - 'S$30,000'
        - 'S$1,007.00'
        - '$569,400.00'
        - 'SGD 1,000'
        - 'N.A.' / 'Not applicable' -> None
        """
        if not value:
            return None
        
        value = value.strip()
        
        # Handle N.A. / Not applicable
        if value.upper() in ('N.A.', 'NOT APPLICABLE'):
            return None
        
        try:
            # Remove currency symbols and spaces: S$, $, SGD
            clean = re.sub(r'[S]?\$|\bSGD\b', '', value, flags=re.IGNORECASE).strip()
            # Remove commas
            clean = clean.replace(',', '')
            # Convert to float
            return float(clean)
        except:
            return None
    
    @staticmethod
    def calculate_direction(before: Optional[int], after: Optional[int]) -> Optional[str]:
        """Calculate transaction direction from holdings change.
        
        Returns: BUY if after > before, SELL if after < before, NONE if equal, None if data missing.
        """
        if before is None or after is None:
            return None
        
        change = after - before
        
        if change > 0:
            return "BUY"
        elif change < 0:
            return "SELL"
        else:
            return "NONE"
    
    @staticmethod
    def _get_data_element(root: ET.Element) -> Optional[ET.Element]:
        """Navigate from root (datasets) to data element, handling namespaces."""
        # Try with namespace first
        ns = {'xfa': 'http://www.xfa.org/schema/xfa-data/1.0/'}
        data = root.find('{http://www.xfa.org/schema/xfa-data/1.0/}data')
        
        if data is None:
            # Try without namespace
            for child in root:
                if 'data' in child.tag:
                    data = child
                    break
        
        return data
    
    @staticmethod
    def _get_sfa289_element(root: ET.Element) -> Optional[ET.Element]:
        """Navigate from root to SFA289 data element."""
        data = XFAExtractor._get_data_element(root)
        if data is None:
            return None
        
        # Find SFA289
        for child in data:
            if 'SFA289' in child.tag:
                return child
        
        return None
    
    @staticmethod
    def extract_form1(root: ET.Element) -> Dict:
        """Extract Form 1 director dealings data."""
        result = {
            'form_type': 'Form 1',
            'director_name': None,
            'issuer_name': None,
            'notification_date': None,
            'transactions': [],
            'extraction_source': 'xfa'
        }
        
        # Navigate to SFA289 -> Form1
        sfa289 = XFAExtractor._get_sfa289_element(root)
        if sfa289 is None:
            return result
        
        form1 = sfa289.find('Form1')
        if form1 is None:
            return result
        
        # Extract director info
        part1 = form1.find('Part1')
        if part1 is not None:
            # Director name
            dir_elem = part1.find('nameDirector')
            result['director_name'] = XFAExtractor.extract_text(dir_elem)
            
            # Issuer name
            issuer = part1.find('listedIssuer/name')
            result['issuer_name'] = XFAExtractor.extract_text(issuer)
            
            # Notification date
            date_elem = part1.find('listedIssuer/dateNotification')
            result['notification_date'] = XFAExtractor.extract_text(date_elem)
        
        # Extract transactions
        part3 = form1.find('Part3')
        if part3 is not None:
            transactions = part3.findall('Transaction')
            for trans_elem in transactions:
                trans = XFAExtractor._extract_transaction_form1(trans_elem)
                if trans:
                    result['transactions'].append(trans)
        
        return result
    
    @staticmethod
    def _extract_transaction_form1(trans_elem) -> Optional[XFATransaction]:
        """Extract one Form 1 transaction."""
        trans = XFATransaction()
        
        # Basic fields
        trans_seq = trans_elem.find('transSeq')
        trans.trans_seq = XFAExtractor.extract_text(trans_seq)
        
        date_elem = trans_elem.find('dateAquisition')  # Note: XFA has typo "Aquisition"
        trans.date = XFAExtractor.extract_text(date_elem)
        
        shares_elem = trans_elem.find('numShares')
        trans.num_shares = XFAExtractor.parse_shares(XFAExtractor.extract_text(shares_elem))
        trans.shares_source = "parsed" if trans.num_shares is not None else None
        
        cons_elem = trans_elem.find('amtConsideration')
        trans.amt_consideration = XFAExtractor.parse_consideration(XFAExtractor.extract_text(cons_elem))
        
        # Calculate price
        if trans.num_shares and trans.amt_consideration:
            if trans.num_shares > 0:
                trans.price_per_share = trans.amt_consideration / trans.num_shares
        
        # Circumstances code (transaction type)
        circ_elem = trans_elem.find('circumstances/selection')
        trans.circumstances_code = XFAExtractor.extract_text(circ_elem)
        
        # Circumstances "others" text
        circ_others_elem = trans_elem.find('circumstances/others')
        trans.circumstances_others = XFAExtractor.extract_text(circ_others_elem)
        
        # Remarks field (sibling of circumstances)
        remarks_elem = trans_elem.find('remarks')
        trans.remarks = XFAExtractor.extract_text(remarks_elem)
        
        # Determine security type (which T1Ord, T2Othx, etc. has data)
        for security_path, security_code in [('T1Ord', 'ord'), ('T2Othx', 'othx'), ('T3Opt', 'opt')]:
            holdings_elem = trans_elem.find(security_path)
            if holdings_elem is not None:
                before_elem = holdings_elem.find('before/num/tot')
                after_elem = holdings_elem.find('after/num/tot')
                
                before_text = XFAExtractor.extract_text(before_elem)
                after_text = XFAExtractor.extract_text(after_elem)
                
                if before_text or after_text:
                    trans.security_type = security_code
                    
                    try:
                        trans.holdings_before = int(before_text) if before_text else None
                    except:
                        trans.holdings_before = None
                    
                    try:
                        trans.holdings_after = int(after_text) if after_text else None
                    except:
                        trans.holdings_after = None
                    
                    # Calculate direction
                    trans.direction = XFAExtractor.calculate_direction(trans.holdings_before, trans.holdings_after)
                    
                    # Derive shares if numShares is N.A. but holdings exist
                    if trans.num_shares is None and trans.holdings_before is not None and trans.holdings_after is not None:
                        derived_shares = abs(trans.holdings_after - trans.holdings_before)
                        if derived_shares > 0:
                            trans.num_shares = derived_shares
                            trans.shares_source = "derived"
                    
                    break
        
        return trans if trans.date else None
    
    @staticmethod
    def extract_form3(root: ET.Element) -> Dict:
        """Extract Form 3 substantial shareholder dealings data."""
        result = {
            'form_type': 'Form 3',
            'shareholder_name': None,
            'issuer_name': None,
            'notification_date': None,
            'transactions': [],
            'extraction_source': 'xfa'
        }
        
        # Navigate to SFA289 -> Form3
        sfa289 = XFAExtractor._get_sfa289_element(root)
        if sfa289 is None:
            return result
        
        form3 = sfa289.find('Form3')
        if form3 is None:
            return result
        
        # Extract Part1 info
        part1 = form3.find('Part1')
        if part1 is not None:
            issuer = part1.find('listedIssuer/name')
            result['issuer_name'] = XFAExtractor.extract_text(issuer)
            
            date_elem = part1.find('listedIssuer/dateNotification')
            result['notification_date'] = XFAExtractor.extract_text(date_elem)
        
        # Extract transactions from Part2
        part2 = form3.find('Part2')
        if part2 is not None:
            # Shareholder name
            sh_elem = part2.find('nameSubstantialShareholder')
            result['shareholder_name'] = XFAExtractor.extract_text(sh_elem)
            
            # Transactions
            transactions = part2.findall('Transaction')
            for trans_elem in transactions:
                trans = XFAExtractor._extract_transaction_form3(trans_elem)
                if trans:
                    result['transactions'].append(trans)
        
        return result
    
    @staticmethod
    def _extract_transaction_form3(trans_elem) -> Optional[XFATransaction]:
        """Extract one Form 3 transaction."""
        trans = XFATransaction()
        
        # Basic fields (same as Form 1)
        trans_seq = trans_elem.find('transSeq')
        trans.trans_seq = XFAExtractor.extract_text(trans_seq)
        
        date_elem = trans_elem.find('dateAquisition')
        trans.date = XFAExtractor.extract_text(date_elem)
        
        shares_elem = trans_elem.find('numShares')
        trans.num_shares = XFAExtractor.parse_shares(XFAExtractor.extract_text(shares_elem))
        trans.shares_source = "parsed" if trans.num_shares is not None else None
        
        cons_elem = trans_elem.find('amtConsideration')
        trans.amt_consideration = XFAExtractor.parse_consideration(XFAExtractor.extract_text(cons_elem))
        
        # Calculate price
        if trans.num_shares and trans.amt_consideration:
            if trans.num_shares > 0:
                trans.price_per_share = trans.amt_consideration / trans.num_shares
        
        # Circumstances code
        circ_elem = trans_elem.find('circumstances/selection')
        trans.circumstances_code = XFAExtractor.extract_text(circ_elem)
        
        # Circumstances "others" text
        circ_others_elem = trans_elem.find('circumstances/others')
        trans.circumstances_others = XFAExtractor.extract_text(circ_others_elem)
        
        # Remarks field
        remarks_elem = trans_elem.find('remarks')
        trans.remarks = XFAExtractor.extract_text(remarks_elem)
        
        # Holdings (T1Ord for Form 3)
        holdings_elem = trans_elem.find('T1Ord')
        if holdings_elem is not None:
            before_elem = holdings_elem.find('before/num/tot')
            after_elem = holdings_elem.find('after/num/tot')
            
            before_text = XFAExtractor.extract_text(before_elem)
            after_text = XFAExtractor.extract_text(after_elem)
            
            trans.security_type = 'ord'
            
            try:
                trans.holdings_before = int(before_text) if before_text else None
            except:
                trans.holdings_before = None
            
            try:
                trans.holdings_after = int(after_text) if after_text else None
            except:
                trans.holdings_after = None
            
            # Calculate direction
            trans.direction = XFAExtractor.calculate_direction(trans.holdings_before, trans.holdings_after)
            
            # Derive shares if numShares is N.A. but holdings exist
            if trans.num_shares is None and trans.holdings_before is not None and trans.holdings_after is not None:
                derived_shares = abs(trans.holdings_after - trans.holdings_before)
                if derived_shares > 0:
                    trans.num_shares = derived_shares
                    trans.shares_source = "derived"
        
        return trans if trans.date else None
    
    @staticmethod
    def extract_from_pdf(pdf_path: str) -> Optional[Dict]:
        """Extract all data from PDF. Returns Form 1 or Form 3 data, whichever has content."""
        xfa_text = XFAExtractor.extract_xfa_datasets(pdf_path)
        if not xfa_text:
            return None
        
        root = XFAExtractor.parse_xfa_xml(xfa_text)
        if not root:
            return None
        
        # Try Form 1 first
        form1 = XFAExtractor.extract_form1(root)
        if form1 and (form1.get('director_name') or form1.get('transactions')):
            return form1
        
        # Try Form 3
        form3 = XFAExtractor.extract_form3(root)
        if form3 and (form3.get('shareholder_name') or form3.get('transactions')):
            return form3
        
        return None

