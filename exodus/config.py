"""Configuration for the ChatGPT exporter."""

from pydantic import BaseModel, Field


class ScraperConfig(BaseModel):
    """All scraper configuration in one place."""

    # Auth - user provides these
    bearer_token: str
    account_id: str = ""
    device_id: str = ""

    # API settings
    base_url: str = "https://chatgpt.com/backend-api"
    page_size: int = 100  # max allowed by API

    # Rate limiting - conservative to avoid bans
    min_delay: float = 3.0       # minimum seconds between requests
    max_delay: float = 6.0       # random jitter upper bound
    backoff_factor: float = 3.0  # exponential backoff multiplier
    max_retries: int = 5
    cooldown_every: int = 25     # pause every N conversations
    cooldown_seconds: float = 30.0  # 30s cooldown pause
    big_cooldown_every: int = 100   # longer pause every N conversations
    big_cooldown_seconds: float = 120.0  # 2 min cooldown

    # Output
    output_dir: str = "output"
    download_attachments: bool = True

    # Resume
    checkpoint_file: str = "checkpoint.json"

    # Request impersonation
    impersonate: str = "firefox135"
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) "
        "Gecko/20100101 Firefox/147.0"
    )
    oai_build_number: str = "4672992"
    oai_client_version: str = (
        "prod-b04a51d4edc023d540ee00b9564409f921095c8a"
    )
    oai_language: str = "en-US"
