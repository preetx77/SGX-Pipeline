#!/usr/bin/env python3
"""
XFA Form Extractor Module - REFACTORED
Extracts director transaction data from Adobe-wrapped XFA Form 1/3 PDFs.
Provides structured field extraction with XFA-first approach.
"""

import os
import xml.etree.ElementTree as ET
from pathlib import Path
from pypdf import PdfReader
from typing import Dict, List, Optional
import logging


class XFAExtractor:
    """Extract structured data from XFA PDF forms - XFA First"""
    
    # Possible field names discovered in SGX PDFs (see docs/xfa_field_map.md)
    DIRECTOR_NAME_FIELDS = ['nameDirector', 'directorName', 'name']
    SHAREHOLDER_NAME_FIELDS = ['nameShareholder', 'shareholderName', 'nameIndividual']
    DATE_FIELDS = ['dateTransaction', 'dateNotification', 'date']
    TRANSACTION_TYPE_FIELDS = ['acquisitionOrDisposal', 'transactionType', 'type']
    SHARES_FIELDS = ['numberSharesAcquired', 'numberSharesDisposed', 'numberShares', 'shares']
    PRICE_FIELDS = ['pricePerShare', 'price', 'unitPrice']
    MARKET_TYPE_FIELDS = ['marketType', 'onMarket', 'marketTypeOnMarket']
    HOLDINGS_BEFORE_FIELDS = ['holdingsNumberOfShares', 'numberSharesBefore', 'holdingsBefore']
    HOLDINGS_AFTER_FIELDS = ['afterNumberOfShares', 'numberSharesAfter', 'holdingsAfter']
    
    @staticmethod
    def extract_xfa_datasets(pdf_path: str) -> Optional[Dict]:
        """
        Extract XFA datasets from PDF.
        Returns raw XFA field data or None if no XFA found.
        """
        try:
            reader = PdfReader(pdf_path)
            
            # Try pypdf's built-in xfa property first
            if hasattr(reader, 'xfa') and reader.xfa:
                if 'datasets' in reader.xfa:
                    datasets = reader.xfa['datasets']
                    if isinstance(datasets, bytes):
                        return datasets.decode('utf-8', errors='ignore')
                    return str(datasets)
            
            # Fallback: check for XFA in AcroForm
            if "/AcroForm" not in reader.trailer.get("/Root", {}):
                return None
            
            acro = reader.trailer["/Root"]["/AcroForm"]
            if "/XFA" not in acro:
                return None
            
            xfa = acro["/XFA"]
            for i in range(0, len(xfa), 2):
                if i+1 < len(xfa):
                    stream = xfa[i+1]
                    if hasattr(stream, 'get_data'):
                        data = stream.get_data()
                        try:
                            return data.decode('utf-8', errors='ignore')
                        except:
                            return data.decode('latin-1', errors='ignore')
            
            return None
        
        except Exception as e:
            logging.debug(f"Error extracting XFA from {pdf_path}: {e}")
            return None
    
    @staticmethod
    def parse_xfa_xml(xfa_text: str) -> Dict[str, str]:
        """
        Parse XFA XML and extract all field values.
        Returns dict of {field_name: field_value}
        """
        fields = {}
        try:
            root = ET.fromstring(xfa_text)
            
            # Extract all leaf element text values
            for elem in root.iter():
                tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
                text = (elem.text or '').strip()
                
                if text and len(text) < 500:  # Skip very long values
                    # Store by tag name for lookup
                    if tag not in fields:
                        fields[tag] = text
        
        except ET.ParseError as e:
            logging.debug(f"Could not parse XFA XML: {e}")
        
        return fields
    
    @staticmethod
    def extract_field(fields: Dict, field_names: List[str]) -> Optional[str]:
        """
        Try to extract a field value using multiple possible field names.
        Returns first found value or None.
        """
        for name in field_names:
            if name in fields and fields[name]:
                return fields[name]
        return None
    
    @staticmethod
    def extract_from_pdf(pdf_path: str) -> Optional[Dict]:
        """
        Extract structured XFA data from a PDF file.
        Returns dict with extracted fields or None if no XFA.
        """
        # First, try to extract XFA datasets
        xfa_text = XFAExtractor.extract_xfa_datasets(pdf_path)
        if not xfa_text:
            return None
        
        # Parse XML
        fields = XFAExtractor.parse_xfa_xml(xfa_text)
        if not fields:
            return None
        
        # Extract specific fields
        result = {
            'filename': os.path.basename(pdf_path),
            'filepath': pdf_path,
            'has_xfa': True,
            'extraction_source': 'xfa',
        }
        
        # Director/Shareholder name
        director = XFAExtractor.extract_field(fields, XFAExtractor.DIRECTOR_NAME_FIELDS)
        shareholder = XFAExtractor.extract_field(fields, XFAExtractor.SHAREHOLDER_NAME_FIELDS)
        
        result['director_name'] = director
        result['shareholder_name'] = shareholder
        result['form_type'] = 'Form 3' if shareholder else 'Form 1'
        
        # Transaction details
        result['date'] = XFAExtractor.extract_field(fields, XFAExtractor.DATE_FIELDS)
        result['transaction_type'] = XFAExtractor.extract_field(fields, XFAExtractor.TRANSACTION_TYPE_FIELDS)
        result['shares'] = XFAExtractor.extract_field(fields, XFAExtractor.SHARES_FIELDS)
        result['price'] = XFAExtractor.extract_field(fields, XFAExtractor.PRICE_FIELDS)
        result['market_type'] = XFAExtractor.extract_field(fields, XFAExtractor.MARKET_TYPE_FIELDS)
        
        # Holdings
        result['holdings_before'] = XFAExtractor.extract_field(fields, XFAExtractor.HOLDINGS_BEFORE_FIELDS)
        result['holdings_after'] = XFAExtractor.extract_field(fields, XFAExtractor.HOLDINGS_AFTER_FIELDS)
        
        return result
    
    @staticmethod
    def extract_batch(directory: str, pattern: str = '*Form*.pdf') -> List[Dict]:
        """Extract XFA data from all matching PDFs"""
        results = []
        pdf_files = list(Path(directory).rglob(pattern))
        
        logging.info(f"Extracting XFA from {len(pdf_files)} files")
        
        for i, pdf_file in enumerate(pdf_files, 1):
            result = XFAExtractor.extract_from_pdf(str(pdf_file))
            if result:
                results.append(result)
                if i % 10 == 0:
                    logging.info(f"  Processed {i} files, extracted {len(results)} records")
        
        return results

