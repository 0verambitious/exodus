"""CLI interface for the ChatGPT exporter."""

import click
from rich.console import Console

from .config import ScraperConfig
from .scraper import run_scraper

console = Console()

TOKEN_HELP = """
To get your token:
  1. Open https://chatgpt.com and log in
  2. Press F12 to open DevTools > Network tab
  3. Filter by "conversation" and click any chat in the sidebar
  4. Click a request starting with "conversation" (not "conversations")
  5. In the Headers tab, scroll to Request Headers
  6. Copy the value after "authorization: Bearer " (starts with eyJ...)
  7. Optionally copy "chatgpt-account-id" and "oai-device-id" too

Header names appear in lowercase in most browsers.
"""


@click.command()
@click.option(
    "--token",
    envvar="CHATGPT_TOKEN",
    default=None,
    help="Bearer token from DevTools (or set CHATGPT_TOKEN env var)",
)
@click.option(
    "--account-id",
    envvar="CHATGPT_ACCOUNT_ID",
    default="",
    help="ChatGPT-Account-ID header value",
)
@click.option(
    "--device-id",
    envvar="CHATGPT_DEVICE_ID",
    default="",
    help="OAI-Device-Id header value",
)
@click.option(
    "--output-dir",
    default="output",
    help="Output directory (default: ./output)",
)
@click.option(
    "--no-attachments",
    is_flag=True,
    default=False,
    help="Skip downloading attachments/images",
)
@click.option(
    "--archived-only",
    is_flag=True,
    default=False,
    help="Only export archived conversations",
)
@click.option(
    "--active-only",
    is_flag=True,
    default=False,
    help="Only export active conversations",
)
@click.option(
    "--fresh",
    is_flag=True,
    default=False,
    help="Start fresh (ignore existing checkpoint)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="List conversations without downloading them",
)
def main(
    token,
    account_id,
    device_id,
    output_dir,
    no_attachments,
    archived_only,
    active_only,
    fresh,
    dry_run,
):
    """Export ALL your ChatGPT conversations (active + archived)."""
    console.print("[bold]exodus - ChatGPT Conversation Exporter[/bold]\n")

    # Get token
    if token is None:
        console.print(TOKEN_HELP)
        token = click.prompt(
            "Paste your Bearer token",
            hide_input=True,
        )

    # Clean up token (user might paste "Bearer eyJ..." instead of just the token)
    token = token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    if not token.startswith("eyJ"):
        console.print(
            "[bold red]Token doesn't look like a JWT "
            "(should start with 'eyJ').[/bold red]\n"
            "Make sure you copied just the token value, "
            "not the full header line."
        )
        raise click.Abort()

    # Build config
    config = ScraperConfig(
        bearer_token=token,
        account_id=account_id,
        device_id=device_id,
        output_dir=output_dir,
        download_attachments=not no_attachments,
    )

    # Run
    run_scraper(
        config=config,
        active_only=active_only,
        archived_only=archived_only,
        dry_run=dry_run,
        fresh=fresh,
    )


if __name__ == "__main__":
    main()
