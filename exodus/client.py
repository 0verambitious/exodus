"""HTTP client for ChatGPT backend API with Cloudflare bypass."""

import random
import time
from typing import Dict, Any, Optional

from curl_cffi.requests import Session, Response
from rich.console import Console

from .config import ScraperConfig
from .errors import (
    AuthenticationError,
    RateLimitError,
    CloudflareBlockError,
    NetworkError,
)

console = Console()


class ChatGPTClient:
    """HTTP client that talks to ChatGPT's backend API.

    Uses curl_cffi for TLS fingerprint impersonation to bypass
    Cloudflare bot detection.
    """

    def _build_headers(self) -> Dict[str, str]:
        """Build request headers matching the ChatGPT web client."""
        headers = {
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Accept-Language": "en-US,en;q=0.9",
            "Alt-Used": "chatgpt.com",
            "Authorization": f"Bearer {self.config.bearer_token}",
            "Connection": "keep-alive",
            "Host": "chatgpt.com",
            "OAI-Language": self.config.oai_language,
            "Referer": "https://chatgpt.com/",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": self.config.user_agent,
        }

        if self.config.account_id:
            headers["ChatGPT-Account-ID"] = self.config.account_id

        if self.config.device_id:
            headers["OAI-Device-Id"] = self.config.device_id

        if self.config.oai_build_number:
            headers["OAI-Client-Build-Number"] = self.config.oai_build_number

        if self.config.oai_client_version:
            headers["OAI-Client-Version"] = self.config.oai_client_version

        return headers

    def __init__(self, config: ScraperConfig):
        self.config = config
        self._session = Session(impersonate=config.impersonate)
        self._last_request_time = 0.0
        self._request_count = 0
        self._consecutive_failures = 0
        # Randomize cooldown intervals so pattern isn't predictable
        self._next_small_cooldown = random.randint(20, 35)
        self._next_big_cooldown = random.randint(80, 130)

    def _rate_limit_delay(self) -> None:
        """Enforce minimum delay between requests with randomized pauses."""
        elapsed = time.time() - self._last_request_time
        min_delay = random.uniform(
            self.config.min_delay, self.config.max_delay
        )
        if elapsed < min_delay:
            time.sleep(min_delay - elapsed)

        if self._request_count <= 0:
            return

        # Big cooldown at randomized intervals (90-150s break)
        if self._request_count >= self._next_big_cooldown:
            wait = random.uniform(90.0, 150.0)
            console.print(
                f"[dim]Long cooldown after {self._request_count}"
                f" requests ({wait:.0f}s)...[/dim]"
            )
            time.sleep(wait)
            self._next_big_cooldown = (
                self._request_count + random.randint(80, 130)
            )
            # Also reset small cooldown so they don't stack
            self._next_small_cooldown = (
                self._request_count + random.randint(20, 35)
            )
        # Smaller cooldown at randomized intervals (20-45s break)
        elif self._request_count >= self._next_small_cooldown:
            wait = random.uniform(20.0, 45.0)
            console.print(
                f"[dim]Cooldown after {self._request_count}"
                f" requests ({wait:.0f}s)...[/dim]"
            )
            time.sleep(wait)
            self._next_small_cooldown = (
                self._request_count + random.randint(20, 35)
            )

    def _handle_response(self, response: Response, url: str) -> Dict:
        """Check response status and return JSON or raise."""
        status = response.status_code

        if status == 200:
            self._consecutive_failures = 0
            return response.json()

        if status == 401:
            raise AuthenticationError(
                "Token expired or invalid. Get a fresh token from DevTools."
            )

        if status == 403:
            self._consecutive_failures += 1
            raise CloudflareBlockError(
                f"403 Forbidden on {url} - Cloudflare may be blocking us."
            )

        if status == 429:
            retry_after = float(
                response.headers.get("Retry-After", "10")
            )
            self._consecutive_failures += 1
            raise RateLimitError(retry_after=retry_after)

        if status >= 500:
            self._consecutive_failures += 1
            raise NetworkError(
                f"Server error {status} on {url}: "
                f"{response.text[:200]}"
            )

        raise NetworkError(f"Unexpected status {status} on {url}")

    def _request(self, url: str, retries: int = 0) -> Dict:
        """Make a GET request with retry and backoff logic."""
        max_retries = self.config.max_retries

        for attempt in range(max_retries):
            self._rate_limit_delay()

            try:
                self._last_request_time = time.time()
                self._request_count += 1
                response = self._session.get(
                    url,
                    headers=self._build_headers(),
                    timeout=30,
                )
                return self._handle_response(response, url)

            except AuthenticationError:
                raise  # Don't retry auth errors

            except RateLimitError as e:
                wait = max(e.retry_after, 2 ** attempt * 2.0)
                wait = min(wait, 120.0)
                console.print(
                    f"[yellow]Rate limited. Waiting {wait:.0f}s "
                    f"(attempt {attempt + 1}/{max_retries})...[/yellow]"
                )
                time.sleep(wait)

            except CloudflareBlockError:
                wait = 30.0 * (attempt + 1)
                if attempt >= 2:
                    raise  # Give up after 3 Cloudflare blocks
                console.print(
                    f"[yellow]Cloudflare block. Waiting {wait:.0f}s "
                    f"(attempt {attempt + 1}/{max_retries})...[/yellow]"
                )
                time.sleep(wait)

            except NetworkError:
                wait = 2 ** attempt * self.config.backoff_factor
                wait = min(wait, 60.0)
                console.print(
                    f"[yellow]Network error. Waiting {wait:.0f}s "
                    f"(attempt {attempt + 1}/{max_retries})...[/yellow]"
                )
                time.sleep(wait)

            except Exception as e:
                wait = 2 ** attempt * self.config.backoff_factor
                console.print(
                    f"[red]Request error: {type(e).__name__}: {e}[/red]"
                )
                time.sleep(wait)

        raise NetworkError(
            f"Failed after {max_retries} attempts: {url}"
        )

    # -- Public API --

    def verify_token(self) -> bool:
        """Test if the bearer token works."""
        url = f"{self.config.base_url}/conversations?offset=0&limit=1"
        try:
            data = self._request(url)
            return "items" in data
        except AuthenticationError:
            return False

    def list_conversations(
        self,
        offset: int = 0,
        limit: int = 100,
        is_archived: bool = False,
    ) -> Dict[str, Any]:
        """Fetch a page of conversations."""
        url = (
            f"{self.config.base_url}/conversations"
            f"?offset={offset}&limit={limit}&order=updated"
        )
        if is_archived:
            url += "&is_archived=true"
        return self._request(url)

    def get_conversation(self, conversation_id: str) -> Dict[str, Any]:
        """Fetch a full conversation by ID."""
        url = f"{self.config.base_url}/conversation/{conversation_id}"
        return self._request(url)

    def download_file(self, file_id: str, save_path: str) -> bool:
        """Download a file/image attachment.

        Returns True if successful, False on failure.
        """
        url = f"{self.config.base_url}/files/{file_id}/download"
        try:
            # Get the signed download URL
            data = self._request(url)
            download_url = data.get("download_url", "")
            if not download_url:
                console.print(f"[red]No download URL for {file_id}[/red]")
                return False

            # Download the actual file (needs auth for chatgpt.com URLs)
            response = self._session.get(
                download_url,
                headers=self._build_headers(),
                timeout=60,
            )

            if response.status_code == 200:
                with open(save_path, "wb") as f:
                    f.write(response.content)
                return True

            console.print(
                f"[red]Download failed for {file_id}: "
                f"status {response.status_code}[/red]"
            )
            return False

        except Exception as e:
            console.print(
                f"[red]Download error for {file_id}: "
                f"{type(e).__name__}: {e}[/red]"
            )
            return False
