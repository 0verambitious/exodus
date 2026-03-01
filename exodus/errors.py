"""Custom exceptions for the exporter."""


class ExodusError(Exception):
    """Base exception."""
    pass


class AuthenticationError(ExodusError):
    """Token expired or invalid (401)."""
    pass


class RateLimitError(ExodusError):
    """Hit rate limit (429)."""

    def __init__(self, retry_after: float = 0, message: str = ""):
        self.retry_after = retry_after
        super().__init__(message or f"Rate limited, retry after {retry_after}s")


class CloudflareBlockError(ExodusError):
    """Cloudflare is blocking requests (403)."""
    pass


class ConversationParseError(ExodusError):
    """Failed to parse conversation data."""
    pass


class NetworkError(ExodusError):
    """Connection or timeout error."""
    pass
