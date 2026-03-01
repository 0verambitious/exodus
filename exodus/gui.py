"""Retro-styled GUI for the ChatGPT exporter."""

import base64
import json as json_mod
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import scrolledtext, filedialog
from datetime import datetime

from .config import ScraperConfig
from .client import ChatGPTClient
from .conversation import parse_conversation
from .errors import AuthenticationError, ExodusError
from .models import ConversationSummary, Checkpoint
from .storage import Storage

# -- Color scheme: 90s retro aesthetic --
BG = "#0a0a0a"
FG = "#00ff41"
FG_DIM = "#00aa2a"
FG_CYAN = "#00e5ff"
FG_RED = "#ff2040"
FG_YELLOW = "#ffcc00"
ENTRY_BG = "#111111"
ENTRY_FG = "#00ff41"
BTN_BG = "#1a1a1a"
BTN_ACTIVE = "#002200"
BORDER_COLOR = "#00ff41"
FONT = ("Courier New", 10)
FONT_BOLD = ("Courier New", 10, "bold")
FONT_TITLE = ("Courier New", 14, "bold")
FONT_SMALL = ("Courier New", 8)
FONT_LOG = ("Courier New", 9)


_pygame_mixer = None


def _start_music():
    """Play music.wav on loop via pygame. Returns True on success."""
    global _pygame_mixer
    wav_path = os.path.join(os.path.dirname(__file__), "music.wav")
    if not os.path.isfile(wav_path):
        return False
    try:
        import pygame
        pygame.mixer.init(frequency=22050)
        pygame.mixer.music.load(wav_path)
        pygame.mixer.music.set_volume(0.6)
        pygame.mixer.music.play(-1)  # loop forever
        _pygame_mixer = pygame.mixer.music
        return True
    except ImportError:
        return False
    except Exception:
        return False


def _pause_music():
    if _pygame_mixer:
        try:
            _pygame_mixer.pause()
        except Exception:
            pass


def _resume_music():
    if _pygame_mixer:
        try:
            _pygame_mixer.unpause()
        except Exception:
            pass


# -- Block-art banner rendered as a single bitmap --
# Using the heavy box-drawing style from the README
_BANNER_LINES = [
    " ███████╗██╗  ██╗ ██████╗ ██████╗ ██╗   ██╗███████╗",
    " ██╔════╝╚██╗██╔╝██╔═══██╗██╔══██╗██║   ██║██╔════╝",
    " █████╗   ╚███╔╝ ██║   ██║██║  ██║██║   ██║███████╗",
    " ██╔══╝   ██╔██╗ ██║   ██║██║  ██║██║   ██║╚════██║",
    " ███████╗██╔╝ ██╗╚██████╔╝██████╔╝╚██████╔╝███████║",
    " ╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═════╝  ╚═════╝ ╚══════╝",
]


class ScraperGUI:
    """Retro-styled Tkinter GUI for the ChatGPT conversation exporter."""

    CONFIG_FILE = "config.json"

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("EXODUS v1.0 - ChatGPT Export Tool")
        self.root.geometry("750x820")
        self.root.resizable(True, True)
        self.root.configure(bg=BG)

        self._running = False
        self._stop_requested = False
        self._thread = None
        self._music_playing = True
        self._anim_offset = 0  # for color cycling animation

        self._build_ui()
        self._load_config()
        self._animate_banner()
        if not _start_music():
            wav_path = os.path.join(os.path.dirname(__file__), "music.wav")
            if not os.path.isfile(wav_path):
                self._log(f"music.wav not found at: {wav_path}")
            else:
                self._log("No music: pip install pygame")

    def _load_config(self):
        """Load saved credentials from config.json."""
        if not os.path.isfile(self.CONFIG_FILE):
            return
        try:
            with open(self.CONFIG_FILE, "r") as f:
                data = json_mod.load(f)
            token = data.get("bearer_token", "")
            if token:
                self.token_entry.insert(0, token)
            account = data.get("account_id", "")
            if account:
                self.account_entry.insert(0, account)
            device = data.get("device_id", "")
            if device:
                self.device_entry.insert(0, device)
        except Exception:
            pass

    def _save_config(self):
        """Save current credentials to config.json."""
        data = {
            "bearer_token": self.token_entry.get().strip(),
            "account_id": self.account_entry.get().strip(),
            "device_id": self.device_entry.get().strip(),
        }
        try:
            with open(self.CONFIG_FILE, "w") as f:
                json_mod.dump(data, f, indent=2)
        except Exception:
            pass

    def _make_label(self, parent, text, **kwargs):
        """Create a styled label."""
        opts = dict(bg=BG, fg=FG, font=FONT)
        opts.update(kwargs)
        return tk.Label(parent, text=text, **opts)

    def _make_entry(self, parent, show=None, **kwargs):
        """Create a styled entry."""
        e = tk.Entry(
            parent, bg=ENTRY_BG, fg=ENTRY_FG, font=FONT,
            insertbackground=FG, relief="flat", highlightthickness=1,
            highlightcolor=FG, highlightbackground=FG_DIM,
            show=show, **kwargs,
        )
        return e

    def _make_button(self, parent, text, command, **kwargs):
        """Create a styled button."""
        b = tk.Button(
            parent, text=text, command=command,
            bg=BTN_BG, fg=FG, font=FONT_BOLD,
            activebackground=BTN_ACTIVE, activeforeground=FG,
            relief="flat", highlightthickness=1,
            highlightcolor=FG, highlightbackground=FG_DIM,
            cursor="hand2", padx=12, pady=4, **kwargs,
        )
        return b

    def _make_section(self, parent, title):
        """Create a section frame with a keygen-style border."""
        frame = tk.Frame(parent, bg=BG, highlightthickness=1,
                         highlightbackground=FG_DIM, padx=10, pady=8)
        # Title label pinned to top-left
        lbl = tk.Label(
            frame, text=f" [ {title} ] ", bg=BG, fg=FG_CYAN,
            font=FONT_BOLD,
        )
        lbl.pack(anchor="w")
        return frame

    def _animate_banner(self):
        """Animate the banner -- color cycling + sine wave motion."""
        self._anim_offset += 1
        self._draw_banner()
        self.root.after(60, self._animate_banner)  # ~16fps

    def _draw_banner(self):
        """Render the EXODUS block-art banner with wave motion and color cycling."""
        import math
        c = self._banner_canvas
        c.delete("all")
        cw = c.winfo_width()
        ch = c.winfo_height()
        if cw <= 1:
            return

        off = self._anim_offset
        num_rows = len(_BANNER_LINES)
        line_h = 13  # vertical spacing per row
        total_h = num_rows * line_h
        y_base = 10

        for row_i, line in enumerate(_BANNER_LINES):
            # Sine wave: each row shifts horizontally + vertically
            wave_x = math.sin((off * 0.08) + row_i * 0.5) * 8
            wave_y = math.sin((off * 0.06) + row_i * 0.7) * 3

            # Color cycling per row -- phase shifts over time
            phase = (off * 0.05) + row_i * 0.4
            t = (math.sin(phase) + 1) / 2
            r = 0
            g = int(255 - t * 30)
            b = int(65 + t * 190)
            color = f"#{r:02x}{g:02x}{b:02x}"

            x = cw // 2 + wave_x
            y = y_base + row_i * line_h + wave_y

            c.create_text(
                x, y, text=line,
                fill=color,
                font=("Courier New", 10, "bold"),
                anchor="n",
            )

        # Subtitle below the banner
        sub_y = y_base + total_h + 8
        # Subtle pulse on subtitle
        sub_t = (math.sin(off * 0.1) + 1) / 2
        sub_g = int(170 + sub_t * 60)
        sub_color = f"#00{sub_g:02x}ff"
        c.create_text(
            cw // 2, sub_y,
            text="EXPORT TOOL v1.0",
            fill=sub_color,
            font=("Courier New", 8, "bold"),
        )
        c.create_text(
            cw // 2, sub_y + 16,
            text="provided by 0verambitious",
            fill=FG_DIM, font=("Courier New", 8),
        )

    def _build_ui(self):
        """Build the keygen-style GUI layout."""
        # -- Animated block-art banner --
        self._banner_canvas = tk.Canvas(
            self.root, bg=BG, height=140, highlightthickness=0,
        )
        self._banner_canvas.pack(fill="x", padx=10, pady=(10, 0))

        # Separator
        tk.Frame(self.root, bg=FG_DIM, height=1).pack(
            fill="x", padx=10, pady=5
        )

        # -- Authentication section --
        auth_frame = self._make_section(self.root, "AUTHENTICATION")
        auth_frame.pack(fill="x", padx=10, pady=(5, 3))

        row = tk.Frame(auth_frame, bg=BG)
        row.pack(fill="x", pady=2)
        self._make_label(row, "Bearer Token :").pack(side="left")
        self.token_entry = self._make_entry(row, show="*")
        self.token_entry.pack(side="left", fill="x", expand=True, padx=(5, 0))

        row2 = tk.Frame(auth_frame, bg=BG)
        row2.pack(fill="x", pady=2)
        self._make_label(row2, "Account ID   :").pack(side="left")
        self.account_entry = self._make_entry(row2)
        self.account_entry.pack(side="left", fill="x", expand=True, padx=(5, 0))

        row3 = tk.Frame(auth_frame, bg=BG)
        row3.pack(fill="x", pady=2)
        self._make_label(row3, "Device ID    :").pack(side="left")
        self.device_entry = self._make_entry(row3)
        self.device_entry.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # -- Options section --
        opts_frame = self._make_section(self.root, "OPTIONS")
        opts_frame.pack(fill="x", padx=10, pady=3)

        out_row = tk.Frame(opts_frame, bg=BG)
        out_row.pack(fill="x", pady=2)
        self._make_label(out_row, "Output Dir   :").pack(side="left")
        self.output_var = tk.StringVar(value="output")
        out_entry = self._make_entry(out_row, textvariable=self.output_var)
        out_entry.pack(side="left", fill="x", expand=True, padx=(5, 5))
        self._make_button(out_row, "...", self._browse_output).pack(side="left")

        # Mode
        mode_row = tk.Frame(opts_frame, bg=BG)
        mode_row.pack(fill="x", pady=(5, 2))
        self._make_label(mode_row, "Mode:").pack(side="left")
        self.mode_var = tk.StringVar(value="conversations")
        for text, val in [("Export Convos", "conversations"),
                          ("Download Attachments", "attachments")]:
            rb = tk.Radiobutton(
                mode_row, text=text, variable=self.mode_var, value=val,
                bg=BG, fg=FG, selectcolor=ENTRY_BG, font=FONT,
                activebackground=BG, activeforeground=FG_CYAN,
                highlightthickness=0,
            )
            rb.pack(side="left", padx=(10, 0))

        # Scope
        scope_row = tk.Frame(opts_frame, bg=BG)
        scope_row.pack(fill="x", pady=2)
        self._make_label(scope_row, "Scope:").pack(side="left")
        self.scope_var = tk.StringVar(value="both")
        for text, val in [("All", "both"), ("Active", "active"),
                          ("Archived", "archived")]:
            rb = tk.Radiobutton(
                scope_row, text=text, variable=self.scope_var, value=val,
                bg=BG, fg=FG, selectcolor=ENTRY_BG, font=FONT,
                activebackground=BG, activeforeground=FG_CYAN,
                highlightthickness=0,
            )
            rb.pack(side="left", padx=(10, 0))

        # -- Progress section --
        prog_frame = self._make_section(self.root, "STATUS")
        prog_frame.pack(fill="x", padx=10, pady=3)

        self.status_var = tk.StringVar(value="> Ready.")
        tk.Label(
            prog_frame, textvariable=self.status_var,
            bg=BG, fg=FG_CYAN, font=FONT_BOLD, anchor="w",
        ).pack(fill="x")

        # Custom progress bar (canvas-drawn)
        self._prog_canvas = tk.Canvas(
            prog_frame, bg=ENTRY_BG, height=16, highlightthickness=1,
            highlightbackground=FG_DIM,
        )
        self._prog_canvas.pack(fill="x", pady=(5, 2))
        self._prog_value = 0.0
        self._prog_max = 1.0

        self.stats_var = tk.StringVar(value="")
        tk.Label(
            prog_frame, textvariable=self.stats_var,
            bg=BG, fg=FG_DIM, font=FONT_SMALL, anchor="w",
        ).pack(fill="x")

        # -- Log section --
        log_frame = self._make_section(self.root, "LOG")
        log_frame.pack(fill="both", expand=True, padx=10, pady=3)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=10, state="disabled",
            bg="#050505", fg=FG, font=FONT_LOG,
            insertbackground=FG, relief="flat",
            highlightthickness=1, highlightbackground=FG_DIM,
            selectbackground=FG_DIM, selectforeground=FG,
        )
        self.log_text.pack(fill="both", expand=True)

        # -- Buttons --
        tk.Frame(self.root, bg=FG_DIM, height=1).pack(
            fill="x", padx=10, pady=(5, 0)
        )
        btn_frame = tk.Frame(self.root, bg=BG, padx=10, pady=8)
        btn_frame.pack(fill="x")

        self.start_btn = self._make_button(
            btn_frame, "[ START EXPORT ]", self._start
        )
        self.start_btn.pack(side="left", padx=(0, 5))

        self.stop_btn = self._make_button(
            btn_frame, "[ STOP ]", self._stop
        )
        self.stop_btn.pack(side="left", padx=(0, 5))
        self.stop_btn.config(state="disabled", fg=FG_DIM)

        self.open_btn = self._make_button(
            btn_frame, "[ OPEN OUTPUT ]", self._open_output
        )
        self.open_btn.pack(side="right")
        self.open_btn.config(state="disabled", fg=FG_DIM)

        self.music_btn = self._make_button(
            btn_frame, "[ MUTE ]", self._toggle_music
        )
        self.music_btn.pack(side="right", padx=(0, 5))

        # -- Footer --
        footer = tk.Label(
            self.root,
            text="GPL-3.0",
            bg=BG, fg=FG_DIM, font=FONT_SMALL,
        )
        footer.pack(pady=(0, 5))

    def _draw_progress(self):
        """Redraw the keygen-style progress bar."""
        c = self._prog_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w <= 1:
            return
        if self._prog_max > 0:
            pct = min(self._prog_value / self._prog_max, 1.0)
        else:
            pct = 0.0
        fill_w = int(w * pct)

        # Draw filled blocks
        block_w = 8
        x = 0
        while x + block_w <= fill_w:
            c.create_rectangle(
                x + 1, 1, x + block_w - 1, h - 1,
                fill=FG, outline="",
            )
            x += block_w

        # Percentage text
        pct_text = f"{pct * 100:.0f}%"
        c.create_text(
            w // 2, h // 2, text=pct_text,
            fill=FG_CYAN if pct < 1.0 else FG_YELLOW,
            font=FONT_SMALL,
        )

    def _browse_output(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_var.set(folder)

    def _open_output(self):
        path = os.path.abspath(self.output_var.get())
        if os.path.isdir(path):
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                os.system(f'open "{path}"')
            else:
                os.system(f'xdg-open "{path}"')

    def _toggle_music(self):
        """Mute/unmute the keygen music."""
        if self._music_playing:
            _pause_music()
            self._music_playing = False
            self.music_btn.config(text="[ UNMUTE ]")
        else:
            _resume_music()
            self._music_playing = True
            self.music_btn.config(text="[ MUTE ]")

    def _log(self, msg: str):
        """Append a message to the log (thread-safe)."""
        def _append():
            self.log_text.config(state="normal")
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.log_text.insert("end", f"[{timestamp}] {msg}\n")
            self.log_text.see("end")
            self.log_text.config(state="disabled")
        self.root.after(0, _append)

    def _set_status(self, text: str):
        self.root.after(0, lambda: self.status_var.set(f"> {text}"))

    def _set_stats(self, text: str):
        self.root.after(0, lambda: self.stats_var.set(text))

    def _set_progress(self, value: float, maximum: float):
        def _update():
            self._prog_value = value
            self._prog_max = maximum
            self._draw_progress()
        self.root.after(0, _update)

    def _check_token_expiry(self, token: str):
        """Check JWT expiry and warn if close to expiring."""
        try:
            payload = token.split(".")[1]
            payload += "=" * (4 - len(payload) % 4)
            data = json_mod.loads(base64.urlsafe_b64decode(payload))
            exp = data.get("exp", 0)
            hours_left = (exp - time.time()) / 3600
            if hours_left <= 0:
                self._log("WARNING: Token is EXPIRED! Get a fresh one.")
                return False
            elif hours_left < 1:
                self._log(
                    f"WARNING: Token expires in {hours_left * 60:.0f} "
                    f"minutes. You may need to refresh it."
                )
            else:
                self._log(
                    f"Token valid for {hours_left:.1f} more hours."
                )
            return True
        except Exception:
            self._log("Could not check token expiry (non-fatal).")
            return True

    def _start(self):
        """Start the scrape in a background thread."""
        token = self.token_entry.get().strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()

        if not token:
            self._log("ERROR: Please paste your Bearer token.")
            return

        if not token.startswith("eyJ"):
            self._log(
                "ERROR: Token doesn't look right "
                "(should start with 'eyJ')."
            )
            return

        if not self._check_token_expiry(token):
            return

        self._save_config()

        self._running = True
        self._stop_requested = False
        self.start_btn.config(state="disabled", fg=FG_DIM)
        self.stop_btn.config(state="normal", fg=FG_RED)
        self.open_btn.config(state="disabled", fg=FG_DIM)

        config = ScraperConfig(
            bearer_token=token,
            account_id=self.account_entry.get().strip(),
            device_id=self.device_entry.get().strip(),
            output_dir=self.output_var.get(),
            download_attachments=False,
        )

        mode = self.mode_var.get()
        if mode == "attachments":
            self._thread = threading.Thread(
                target=self._run_attachment_download,
                args=(config,), daemon=True,
            )
        else:
            self._thread = threading.Thread(
                target=self._run_scraper, args=(config,), daemon=True,
            )
        self._thread.start()

    def _stop(self):
        """Request the scraper to stop."""
        self._stop_requested = True
        self._log("Stop requested. Finishing current conversation...")
        self.stop_btn.config(state="disabled", fg=FG_DIM)

    def _run_scraper(self, config: ScraperConfig):
        """The actual scrape logic (runs in background thread)."""
        try:
            client = ChatGPTClient(config)
            storage = Storage(output_dir=config.output_dir)

            # Verify token
            self._set_status("Verifying token...")
            self._log("Verifying token...")
            if not client.verify_token():
                self._log(
                    "ERROR: Token is invalid or expired. "
                    "Get a fresh one from DevTools."
                )
                self._finish()
                return
            self._log("Token verified!")

            # Load checkpoint
            checkpoint = storage.load_checkpoint()
            completed_set = set(checkpoint.completed_ids)
            if completed_set:
                self._log(
                    f"Resuming: {len(completed_set)} already exported."
                )

            # List conversations
            all_convos = []
            scope = self.scope_var.get()

            if scope in ("both", "active"):
                self._set_status("Listing active conversations...")
                self._log("Listing active conversations...")
                active = self._list_all(client, config, is_archived=False)
                checkpoint.total_active = len(active)
                all_convos.extend(active)
                self._log(f"Found {len(active)} active conversations.")

            if scope in ("both", "archived"):
                self._set_status("Listing archived conversations...")
                self._log("Listing archived conversations...")
                archived = self._list_all(client, config, is_archived=True)
                checkpoint.total_archived = len(archived)
                all_convos.extend(archived)
                self._log(f"Found {len(archived)} archived conversations.")

            # Deduplicate
            seen = set()
            unique = []
            for c in all_convos:
                if c.id not in seen:
                    seen.add(c.id)
                    unique.append(c)

            remaining = [c for c in unique if c.id not in completed_set]
            total = len(remaining)

            self._log(
                f"Total: {len(unique)} unique, "
                f"{len(completed_set)} already done, "
                f"{total} remaining."
            )

            if total == 0:
                self._log("Nothing new to export!")
                storage.save_index()
                self._finish()
                return

            # Scrape loop
            exported = 0
            failed = 0

            for i, summary in enumerate(remaining):
                if self._stop_requested:
                    self._log("Stopped by user.")
                    break

                title = (summary.title or "(untitled)")
                self._set_status(
                    f"Exporting: {title[:50]}"
                )
                self._set_progress(i, total)
                self._set_stats(
                    f"{i}/{total} done | "
                    f"{exported} exported | {failed} failed"
                )

                try:
                    raw = client.get_conversation(summary.id)
                    convo = parse_conversation(
                        raw,
                        conversation_id=summary.id,
                        is_archived=summary.is_archived,
                    )
                    storage.save_conversation(convo)

                    if config.download_attachments and convo.attachments:
                        att_dir = storage.get_attachment_dir(summary.id)
                        for att in convo.attachments:
                            save_path = os.path.join(
                                att_dir, att.name or att.file_id
                            )
                            client.download_file(att.file_id, save_path)

                    checkpoint.completed_ids.append(summary.id)
                    if summary.id in checkpoint.failed_ids:
                        checkpoint.failed_ids.remove(summary.id)
                    exported += 1
                    self._log(f"OK: {title[:60]}")

                except AuthenticationError:
                    self._log(
                        "ERROR: Token expired! "
                        "Get a fresh token and click Start again."
                    )
                    storage.save_checkpoint(checkpoint)
                    self._finish()
                    return

                except (ExodusError, Exception) as e:
                    failed += 1
                    if summary.id not in checkpoint.failed_ids:
                        checkpoint.failed_ids.append(summary.id)
                    self._log(
                        f"FAILED: {title[:40]} - "
                        f"{type(e).__name__}: {e}"
                    )

                storage.save_checkpoint(checkpoint)

            # Done
            self._set_progress(total, total)
            storage.save_index()
            self._log(
                f"Finished! Exported: {exported}, "
                f"Failed: {failed}, "
                f"Total completed: {len(checkpoint.completed_ids)}"
            )
            self._log(
                f"Output: {os.path.abspath(config.output_dir)}"
            )

        except Exception as e:
            self._log(f"FATAL ERROR: {type(e).__name__}: {e}")

        self._finish()

    def _list_all(
        self,
        client: ChatGPTClient,
        config: ScraperConfig,
        is_archived: bool,
    ) -> list:
        """Paginate through all conversations."""
        all_convos = []
        offset = 0

        while True:
            if self._stop_requested:
                break
            data = client.list_conversations(
                offset=offset,
                limit=config.page_size,
                is_archived=is_archived,
            )
            items = data.get("items", [])
            for item in items:
                all_convos.append(ConversationSummary(
                    id=item["id"],
                    title=item.get("title"),
                    create_time=item.get("create_time"),
                    update_time=item.get("update_time"),
                    is_archived=is_archived,
                ))
            if len(items) == 0 or len(items) < config.page_size:
                break
            offset += len(items)

        return all_convos

    def _run_attachment_download(self, config: ScraperConfig):
        """Scan saved conversations and download all attachments."""
        import glob

        try:
            client = ChatGPTClient(config)
            self._log("Scanning saved conversations for attachments...")

            # Find all saved conversation JSONs
            conv_dir = os.path.join(config.output_dir, "conversations")
            json_files = glob.glob(
                os.path.join(conv_dir, "**", "*.json"), recursive=True
            )
            self._log(f"Found {len(json_files)} saved conversations.")

            # Scan for all file references, separated by type
            fs_refs = []       # file-service:// (downloadable)
            sed_refs = []      # sediment:// (not yet downloadable)

            for jf in json_files:
                try:
                    with open(jf, "r", encoding="utf-8") as f:
                        data = json_mod.load(f)
                except Exception:
                    continue

                convo_id = data.get("id", os.path.basename(jf))
                title = data.get("title", "(untitled)")
                raw = data.get("raw_json", {})
                mapping = raw.get("mapping", {})

                for node in mapping.values():
                    msg = node.get("message")
                    if not msg:
                        continue
                    content = msg.get("content", {})
                    parts = content.get("parts", [])
                    for p in parts:
                        if not isinstance(p, dict):
                            continue
                        ptr = p.get("asset_pointer", "")
                        if not ptr:
                            continue
                        ct = p.get("content_type", "")
                        name = p.get("name", "")
                        if "file-service://" in ptr:
                            fid = ptr.replace("file-service://", "")
                            if not name:
                                ext = ".png" if "image" in ct else ""
                                name = f"{fid}{ext}"
                            fs_refs.append((fid, convo_id, name))
                        elif "sediment://" in ptr:
                            fid = ptr.replace("sediment://", "")
                            if not name:
                                ext = ".png" if "image" in ct else ""
                                name = f"{fid}{ext}"
                            sed_refs.append((fid, convo_id, name, title, ct))

            self._log(
                f"Found {len(fs_refs)} downloadable (file-service) + "
                f"{len(sed_refs)} sediment (skipped for now)."
            )

            # Save sediment refs to a log file for later
            if sed_refs:
                sed_log = os.path.join(config.output_dir, "sediment_files.json")
                sed_data = []
                for fid, cid, name, title, ct in sed_refs:
                    sed_data.append({
                        "file_id": fid,
                        "conversation_id": cid,
                        "conversation_title": title,
                        "name": name,
                        "content_type": ct,
                    })
                with open(sed_log, "w", encoding="utf-8") as f:
                    json_mod.dump(sed_data, f, indent=2, ensure_ascii=False)
                self._log(
                    f"Saved {len(sed_refs)} sediment file refs to "
                    f"sediment_files.json for later."
                )

            if not fs_refs:
                self._log("No downloadable attachments found.")
                self._finish()
                return

            # Check which are already downloaded
            att_base = os.path.join(config.output_dir, "attachments")
            already = set()
            if os.path.isdir(att_base):
                for root, dirs, files in os.walk(att_base):
                    for fn in files:
                        already.add(fn)

            to_download = []
            for fid, cid, name in fs_refs:
                if name not in already and fid not in already:
                    to_download.append((fid, cid, name))

            self._log(
                f"{len(already)} already downloaded, "
                f"{len(to_download)} remaining."
            )

            if not to_download:
                self._log("All downloadable attachments already saved!")
                self._finish()
                return

            total = len(to_download)
            downloaded = 0
            failed = 0

            for i, (fid, cid, name) in enumerate(to_download):
                if self._stop_requested:
                    self._log("Stopped by user.")
                    break

                self._set_progress(i, total)
                self._set_status(f"Downloading: {name[:50]}")
                self._set_stats(
                    f"{i}/{total} done | "
                    f"{downloaded} saved | {failed} failed"
                )

                att_dir = os.path.join(att_base, cid)
                os.makedirs(att_dir, exist_ok=True)
                save_path = os.path.join(att_dir, name)

                ok = client.download_file(fid, save_path)
                if ok:
                    downloaded += 1
                    self._log(f"OK: {name[:60]}")
                else:
                    failed += 1
                    self._log(f"FAILED: {name[:60]}")

            self._set_progress(total, total)
            self._log(
                f"Attachments done! Downloaded: {downloaded}, "
                f"Failed: {failed}"
            )
            if sed_refs:
                self._log(
                    f"NOTE: {len(sed_refs)} sediment:// files could not be "
                    f"downloaded (OpenAI uses a different system for these). "
                    f"See sediment_files.json."
                )

        except AuthenticationError:
            self._log("ERROR: Token expired!")
        except Exception as e:
            self._log(f"FATAL ERROR: {type(e).__name__}: {e}")

        self._finish()

    def _finish(self):
        """Reset UI after scrape completes."""
        def _reset():
            self._running = False
            self.start_btn.config(state="normal", fg=FG)
            self.stop_btn.config(state="disabled", fg=FG_DIM)
            self.open_btn.config(state="normal", fg=FG)
            self._set_status("Done.")
        self.root.after(0, _reset)

    def run(self):
        """Start the GUI event loop."""
        self.root.mainloop()


def main():
    app = ScraperGUI()
    app.run()


if __name__ == "__main__":
    main()
