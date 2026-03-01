"""Storage and checkpoint system for exported conversations."""

import json
import os
import re
from datetime import datetime
from typing import List, Dict, Any

from .models import Checkpoint, ConversationFull


class Storage:
    """Handles saving conversations and checkpoint state."""

    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir
        self._checkpoint_path = os.path.join(output_dir, "checkpoint.json")
        self._index_entries: List[Dict[str, Any]] = []

    def _ensure_dir(self, path: str) -> None:
        """Create directory if it doesn't exist."""
        os.makedirs(path, exist_ok=True)

    # -- Checkpoint --

    def load_checkpoint(self) -> Checkpoint:
        """Load checkpoint from disk, or return empty one."""
        if not os.path.exists(self._checkpoint_path):
            return Checkpoint()

        with open(self._checkpoint_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return Checkpoint(**data)

    def save_checkpoint(self, checkpoint: Checkpoint) -> None:
        """Atomically save checkpoint state.

        Writes to a temp file first, then renames. This prevents
        corruption if the process is killed mid-write.
        """
        self._ensure_dir(self.output_dir)
        checkpoint.last_updated = datetime.now().isoformat()

        tmp_path = self._checkpoint_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(checkpoint.model_dump(), f, indent=2, ensure_ascii=False)

        os.replace(tmp_path, self._checkpoint_path)

    # -- Conversations --

    def save_conversation(self, convo: ConversationFull) -> str:
        """Save a conversation as JSON. Returns the file path."""
        subdir = "archived" if convo.is_archived else "active"
        conv_dir = os.path.join(self.output_dir, "conversations", subdir)
        self._ensure_dir(conv_dir)

        # Build a readable filename: "Title -- uuid.json"
        safe_title = ""
        if convo.title:
            # Strip characters illegal in Windows filenames
            safe_title = re.sub(r'[<>:"/\\|?*\r\n\t]', ' ', convo.title)
            safe_title = safe_title.strip('. ')[:80]  # cap length
        if safe_title:
            filename = f"{safe_title} -- {convo.id[:8]}.json"
        else:
            filename = f"{convo.id}.json"
        filepath = os.path.join(conv_dir, filename)

        # Save without raw_json to keep file sizes reasonable
        data = convo.model_dump()
        # Keep raw_json in the saved file for completeness
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        # Track for index
        self._index_entries.append({
            "id": convo.id,
            "title": convo.title,
            "is_archived": convo.is_archived,
            "create_time": convo.create_time,
            "update_time": convo.update_time,
            "message_count": len(convo.messages),
            "attachment_count": len(convo.attachments),
            "file": os.path.join("conversations", subdir, filename),
        })

        return filepath

    def get_attachment_dir(self, conversation_id: str) -> str:
        """Get/create the attachment directory for a conversation."""
        att_dir = os.path.join(
            self.output_dir, "attachments", conversation_id
        )
        self._ensure_dir(att_dir)
        return att_dir

    # -- Index --

    def save_index(self) -> None:
        """Save the master index of all scraped conversations."""
        self._ensure_dir(self.output_dir)
        index_path = os.path.join(self.output_dir, "index.json")

        index = {
            "exported_at": datetime.now().isoformat(),
            "total": len(self._index_entries),
            "conversations": self._index_entries,
        }

        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, indent=2, ensure_ascii=False)
