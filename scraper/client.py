
# SGX API Client : Responsible only for communicating with SGX APIs

import requests
import logging
import time
from datetime import datetime

from models.announcement import Announcement
from scraper.auth import AuthenticationManager
from config.settings import (
    ANNOUNCEMENT_API,
    USER_AGENT
)


class SGXClient:

    def __init__(self, throttle_delay=1.0):
        """
        Initialize SGX client with optional throttling.
        
        Args:
            throttle_delay: Delay (seconds) between consecutive API requests to avoid rate limiting.
                           Default 1.0 second for Stage 3+ testing.
        """
        self.auth = AuthenticationManager()
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Origin": "https://www.sgx.com",
            "Referer": "https://www.sgx.com/",
            # Akamai WAF bypass headers
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
            "Pragma": "no-cache",
        })

        self.base_url = ANNOUNCEMENT_API
        self.throttle_delay = throttle_delay
        self._last_request_time = 0
        self._authenticate()

    def _authenticate(self):
        token = self.auth.get_token()
        self.session.headers.update({
            "authorizationToken": token
        })

    def refresh_authentication(self):
        token = self.auth.refresh_tokens()
        self.session.headers.update({
            "authorizationToken": token
        })

    def _enforce_throttle(self):
        """Enforce delay between requests to avoid rate limiting."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.throttle_delay:
            delay = self.throttle_delay - elapsed
            time.sleep(delay)

    def _get(self, endpoint, params=None, retries=3):
        url = f"{self.base_url}/{endpoint}"
        
        # Log request with timestamp for correlation analysis
        request_ts = datetime.now().isoformat()
        company_code = params.get('value', 'unknown') if params else 'unknown'
        logging.info(f"REQUEST: {company_code} at {request_ts}")
        logging.debug(f"GET request to {url} with params: {params}")

        # Retry logic for transient network errors (DNS, connection timeouts)
        for attempt in range(retries):
            try:
                # Enforce throttle to avoid burst rate limiting
                self._enforce_throttle()
                self._last_request_time = time.time()
                
                response = self.session.get(
                    url,
                    params=params,
                    timeout=30
                )

                logging.debug(f"Response status: {response.status_code}")

                # Handle 403 Forbidden with token refresh retry
                if response.status_code == 403:
                    logging.warning(f"Received 403 Forbidden, attempting token refresh...")
                    try:
                        self.refresh_authentication()
                        logging.info(f"Token refreshed, retrying request...")
                        response = self.session.get(
                            url,
                            params=params,
                            timeout=30
                        )
                        logging.debug(f"Retry response status: {response.status_code}")
                    except Exception as e:
                        logging.error(f"Token refresh failed: {e}")
                        raise

                # Handle specific error codes
                if response.status_code == 404:
                    logging.error(f"Endpoint not found: {url}")
                    raise requests.HTTPError(f"404 Not Found: {url}", response=response)
                elif response.status_code == 429:
                    logging.warning(f"Rate limited (429) on {url}")
                    raise requests.HTTPError(f"429 Too Many Requests", response=response)
                elif response.status_code >= 500:
                    logging.error(f"Server error ({response.status_code}) on {url}")
                    raise requests.HTTPError(f"Server error {response.status_code}", response=response)

                response.raise_for_status()
                return response.json()

            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                # Transient network errors - retry with backoff
                is_last_attempt = attempt == retries - 1
                if is_last_attempt:
                    logging.error(f"Network error after {retries} attempts on {url}: {e}")
                    raise
                else:
                    backoff = 2 ** attempt  # Exponential backoff: 1s, 2s, 4s
                    logging.warning(f"Network error (attempt {attempt + 1}/{retries}), retrying in {backoff}s: {e}")
                    time.sleep(backoff)
                    continue

            except ValueError as e:
                logging.error(f"Failed to parse JSON response from {url}: {e}")
                raise
            except requests.RequestException as e:
                logging.error(f"Request failed for {url}: {e}")
                raise

        # Should not reach here, but just in case
        raise RuntimeError(f"Failed to get {url} after {retries} attempts")

        
    def get_company_list(self):
        # Fetch list of all companies
        return self._get("companylist")


# ----------------------------------------------------------------------

    def get_company_announcement(
        self,
        company_name,
        page_start=0,
        page_size=100,
        period_start=None,
        period_end=None
    ):

        params = {
            "startDate" : period_start,
            "endDate" : period_end,
            "value" : company_name,
            "pagestart" : page_start,
            "pagesize" : page_size
        }

        response = self._get(
            "company",
            params=params
        )

        data = response.get("data") or []

        announcements = []

        for item in data:
            try:
                announcements.append(
                    self._json_to_announcement(item)
                )
            except Exception:
                logging.exception(
                    "Failed parsing announcement."
                )

        return announcements
    # ----------------------------------------------------------------------------------------

    def get_company_announcement_page(
        self,
        company_name,
        page_start=0,
        page_size=100,
        period_start=None,
        period_end=None
    ):
        params = {
             "startDate": period_start,
            "endDate": period_end,
            "value": company_name,
            "pagestart": page_start,
            "pagesize": page_size
        }

        response = self._get("company", params = params)

        if response is None:
            return {"meta" : {}, "announcements" : []}

        raw_data = response.get("data") or []

        announcements = [
            self._json_to_announcement(item)
            for item in raw_data
        ]

        return {
            "meta": response.get("meta", {}),
            "announcement" : announcements
        }
    

    # --------------------------------------------------------------------------------------

    def iter_company_announcements(
        self,
        company_name,
        period_start=None,
        period_end=None,
        page_size=100,
        max_pages=200
    ):
        """
        Iterate through all company announcements, fetching page by page.
        
        Args:
            company_name: Company name to search
            period_start: Start date as UNIX timestamp (int) or None for all history
            period_end: End date as UNIX timestamp (int) or None for all history
            page_size: Items per page (default 100)
            max_pages: Safety cap on pages to fetch (default 200)
        
        Note: SGX API uses pagestart as a PAGE NUMBER (0, 1, 2, ...), not an offset.
        Note: Based on testing, SGX API may ignore date parameters and return all history.
        """
        page_num = 0
        
        while page_num < max_pages:
            result = self.get_company_announcement_page(
                company_name = company_name,
                page_start = page_num,
                page_size = page_size,
                period_start = period_start,
                period_end = period_end
            )
            announcements = result["announcement"]

            if not announcements:
                # Empty page - we've reached the end
                break
            
            for announcement in announcements:
                yield announcement

            if len(announcements) < page_size:
                # Partial page - this is the last page
                break
        
            page_num += 1
        
        if page_num >= max_pages:
            logging.warning(f"Hit max_pages cap ({max_pages}) for {company_name}. May be missing announcements.")


    # ------------------------------------------------------------------------------------

# Function would be the heart of client : every sgx json will pass through here exactly once
# Convert raw SGX API JSON into an Announcement object.
    
    def _json_to_announcement(self, item: dict) -> Announcement:

        issuers = item.get("issuers") or []
        issuer = issuers[0] if issuers else {}  # Get first issuer from list
        
        return Announcement(
            announcement_id=item.get("id"),
            ref_id=item.get("ref_id"),
            company_name=item.get("security_name"),
            stock_code=issuer.get("stock_code"),
            isin_code=issuer.get("isin_code"),
            title=item.get("title"),
            category=item.get("category_name"),
            category_code=item.get("cat"),
            subcategory_code=item.get("sub"),
            announcement_url=item.get("url"),
            submission_date=item.get("submission_date"),
            submission_timestamp=item.get("submission_date_time"),
            submitted_by=item.get("submitted_by"),
        )
