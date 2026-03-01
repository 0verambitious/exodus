"""Core export orchestrator - coordinates the full export flow."""

import os
import signal
import sys
from typing import List, Set

from rich.console import Console
from rich.progress import (
    Progress,
    SpinnerColumn,
    BarColumn,
    TextColumn,
    TimeRemainingColumn,
)

from .client import ChatGPTClient
from .config import ScraperConfig
from .conversation import parse_conversation
from .errors import AuthenticationError, ExodusError
from .models import ConversationSummary, Checkpoint
from .storage import Storage

console = Console()


def list_all_conversations(
    client: ChatGPTClient,
    page_size: int = 100,
    is_archived: bool = False,
) -> List[ConversationSummary]:
    """Paginate through ALL conversations of a given type."""
    label = "archived" if is_archived else "active"
    all_convos: List[ConversationSummary] = []
    offset = 0
    total_reported = None

    with Progress(
        SpinnerColumn(),
        TextColumn(f"[bold blue]Listing {label} conversations..."),
        TextColumn("{task.completed} found"),
        transient=True,
    ) as progress:
        task = progress.add_task("listing", total=None)

        while True:
            data = client.list_conversations(
                offset=offset,
                limit=page_size,
                is_archived=is_archived,
            )
            items = data.get("items", [])
            if total_reported is None:
                total_reported = data.get("total")

            for item in items:
                summary = ConversationSummary(
                    id=item["id"],
                    title=item.get("title"),
                    create_time=item.get("create_time"),
                    update_time=item.get("update_time"),
                    is_archived=is_archived,
                )
                all_convos.append(summary)

            progress.update(task, completed=len(all_convos))

            # Only stop when API returns empty page -- don't trust 'total'
            if len(items) == 0:
                break
            if len(items) < page_size:
                # Got a partial page = last page
                break
            offset += len(items)

    console.print(
        f"  Found [bold]{len(all_convos)}[/bold] {label} conversations"
    )
    return all_convos


def run_scraper(
    config: ScraperConfig,
    active_only: bool = False,
    archived_only: bool = False,
    dry_run: bool = False,
    fresh: bool = False,
) -> None:
    """Run the full scrape process."""
    client = ChatGPTClient(config)
    storage = Storage(output_dir=config.output_dir)

    # -- Verify token --
    console.print("[bold]Verifying token...[/bold]")
    if not client.verify_token():
        console.print(
            "[bold red]Token is invalid or expired.[/bold red]\n"
            "Get a fresh token from DevTools:\n"
            "  1. Open chatgpt.com in your browser\n"
            "  2. Press F12 > Network tab\n"
            "  3. Click any conversation\n"
            '  4. Copy the "Authorization: Bearer eyJ..." header value'
        )
        sys.exit(1)
    console.print("[green]Token verified.[/green]\n")

    # -- Load or reset checkpoint --
    if fresh:
        checkpoint = Checkpoint()
        console.print("[dim]Starting fresh (ignoring any checkpoint).[/dim]")
    else:
        checkpoint = storage.load_checkpoint()
        if checkpoint.completed_ids:
            console.print(
                f"[dim]Resuming: {len(checkpoint.completed_ids)} "
                f"conversations already done.[/dim]"
            )

    completed_set: Set[str] = set(checkpoint.completed_ids)

    # -- List all conversations --
    all_convos: List[ConversationSummary] = []

    if not archived_only:
        active = list_all_conversations(
            client, page_size=config.page_size, is_archived=False
        )
        checkpoint.total_active = len(active)
        all_convos.extend(active)

    if not active_only:
        archived = list_all_conversations(
            client, page_size=config.page_size, is_archived=True
        )
        checkpoint.total_archived = len(archived)
        all_convos.extend(archived)

    # Deduplicate by ID
    seen_ids: Set[str] = set()
    unique_convos: List[ConversationSummary] = []
    for c in all_convos:
        if c.id not in seen_ids:
            seen_ids.add(c.id)
            unique_convos.append(c)

    # Filter out already completed
    remaining = [c for c in unique_convos if c.id not in completed_set]

    console.print(
        f"\n[bold]Total: {len(unique_convos)} unique conversations[/bold]"
    )
    if completed_set:
        console.print(
            f"[dim]Skipping {len(completed_set)} already exported.[/dim]"
        )
    console.print(
        f"[bold]Remaining: {len(remaining)} to export[/bold]\n"
    )

    if dry_run:
        console.print("[bold yellow]DRY RUN - not downloading.[/bold yellow]")
        for c in remaining:
            label = "[archived]" if c.is_archived else "[active]"
            title = (c.title or "(untitled)").encode(
                "ascii", errors="replace"
            ).decode("ascii")
            print(f"  {label} {title} ({c.id})")
        return

    if len(remaining) == 0:
        console.print("[green]Nothing new to export.[/green]")
        storage.save_index()
        return

    # -- Set up Ctrl+C handler --
    interrupted = False

    def handle_interrupt(sig, frame):
        nonlocal interrupted
        interrupted = True
        console.print(
            "\n[yellow]Interrupted. Saving progress...[/yellow]"
        )

    original_handler = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, handle_interrupt)

    # -- Scrape loop --
    failed_this_run = 0
    exported_this_run = 0

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeRemainingColumn(),
        ) as progress:
            task = progress.add_task(
                "Exporting conversations", total=len(remaining)
            )

            for summary in remaining:
                if interrupted:
                    break

                try:
                    raw = client.get_conversation(summary.id)
                    convo = parse_conversation(
                        raw,
                        conversation_id=summary.id,
                        is_archived=summary.is_archived,
                    )
                    storage.save_conversation(convo)

                    # Download attachments
                    if config.download_attachments and convo.attachments:
                        att_dir = storage.get_attachment_dir(summary.id)
                        for att in convo.attachments:
                            save_path = os.path.join(
                                att_dir, att.name or att.file_id
                            )
                            client.download_file(att.file_id, save_path)

                    checkpoint.completed_ids.append(summary.id)
                    exported_this_run += 1

                    # Remove from failed if it was there
                    if summary.id in checkpoint.failed_ids:
                        checkpoint.failed_ids.remove(summary.id)

                except AuthenticationError:
                    console.print(
                        "\n[bold red]Token expired mid-export.[/bold red]"
                        " Get a fresh token and run again to resume."
                    )
                    storage.save_checkpoint(checkpoint)
                    signal.signal(signal.SIGINT, original_handler)
                    sys.exit(1)

                except ExodusError as e:
                    failed_this_run += 1
                    if summary.id not in checkpoint.failed_ids:
                        checkpoint.failed_ids.append(summary.id)
                    console.print(
                        f"\n[red]Failed: {summary.title or summary.id}"
                        f" - {type(e).__name__}: {e}[/red]"
                    )

                except Exception as e:
                    failed_this_run += 1
                    if summary.id not in checkpoint.failed_ids:
                        checkpoint.failed_ids.append(summary.id)
                    console.print(
                        f"\n[red]Unexpected error on {summary.id}: "
                        f"{type(e).__name__}: {e}[/red]"
                    )

                # Save checkpoint after every conversation
                storage.save_checkpoint(checkpoint)
                progress.advance(task)

    finally:
        signal.signal(signal.SIGINT, original_handler)

    # -- Save index and print summary --
    storage.save_index()

    console.print(f"\n[bold green]Done![/bold green]")
    console.print(f"  Exported: {exported_this_run}")
    console.print(
        f"  Total completed: {len(checkpoint.completed_ids)}"
    )
    if checkpoint.failed_ids:
        console.print(
            f"  [red]Failed: {len(checkpoint.failed_ids)}[/red]"
        )
    console.print(f"  Output: {os.path.abspath(config.output_dir)}")

    if interrupted:
        console.print(
            "\n[yellow]Export was interrupted. "
            "Run again to continue from where you left off.[/yellow]"
        )
