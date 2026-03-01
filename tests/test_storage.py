"""Tests for storage and checkpoint system."""

import json
import os
import tempfile
import pytest

from exodus.models import Checkpoint, ConversationFull, Message
from exodus.storage import Storage


@pytest.fixture
def tmp_output(tmp_path):
    """Create a temporary output directory."""
    return str(tmp_path / "output")


@pytest.fixture
def storage(tmp_output):
    """Create a Storage instance with temp directory."""
    return Storage(output_dir=tmp_output)


class TestCheckpoint:
    """Test checkpoint save/load/resume."""

    def test_load_empty(self, storage):
        cp = storage.load_checkpoint()
        assert cp.completed_ids == []
        assert cp.failed_ids == []

    def test_save_and_load(self, storage):
        cp = Checkpoint(
            completed_ids=["conv-001", "conv-002"],
            failed_ids=["conv-003"],
            total_active=10,
            total_archived=5,
        )
        storage.save_checkpoint(cp)
        loaded = storage.load_checkpoint()
        assert loaded.completed_ids == ["conv-001", "conv-002"]
        assert loaded.failed_ids == ["conv-003"]
        assert loaded.total_active == 10
        assert loaded.total_archived == 5

    def test_save_sets_timestamp(self, storage):
        cp = Checkpoint(completed_ids=["conv-001"])
        storage.save_checkpoint(cp)
        loaded = storage.load_checkpoint()
        assert loaded.last_updated is not None

    def test_overwrite_checkpoint(self, storage):
        cp1 = Checkpoint(completed_ids=["conv-001"])
        storage.save_checkpoint(cp1)
        cp2 = Checkpoint(completed_ids=["conv-001", "conv-002"])
        storage.save_checkpoint(cp2)
        loaded = storage.load_checkpoint()
        assert len(loaded.completed_ids) == 2


class TestSaveConversation:
    """Test conversation JSON saving."""

    def test_saves_active(self, storage):
        convo = ConversationFull(
            id="conv-001",
            title="Test",
            messages=[
                Message(id="m1", role="user", content_parts=["Hello"]),
            ],
        )
        storage.save_conversation(convo)
        # Filename includes title: "Test -- conv-001.json"
        path = os.path.join(
            storage.output_dir, "conversations", "active",
            "Test -- conv-001.json",
        )
        assert os.path.exists(path)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["title"] == "Test"

    def test_saves_archived(self, storage):
        convo = ConversationFull(
            id="conv-002",
            title="Archived Chat",
            is_archived=True,
        )
        storage.save_conversation(convo)
        # Filename includes title: "Archived Chat -- conv-002.json"
        path = os.path.join(
            storage.output_dir, "conversations", "archived",
            "Archived Chat -- conv-002.json",
        )
        assert os.path.exists(path)

    def test_creates_directories(self, storage):
        convo = ConversationFull(id="conv-003", title="Test")
        storage.save_conversation(convo)
        assert os.path.isdir(
            os.path.join(storage.output_dir, "conversations", "active")
        )


class TestIndex:
    """Test master index building."""

    def test_saves_index(self, storage):
        convo1 = ConversationFull(id="c1", title="First")
        convo2 = ConversationFull(id="c2", title="Second", is_archived=True)
        storage.save_conversation(convo1)
        storage.save_conversation(convo2)
        storage.save_index()

        path = os.path.join(storage.output_dir, "index.json")
        assert os.path.exists(path)
        with open(path, "r", encoding="utf-8") as f:
            index = json.load(f)
        assert len(index["conversations"]) == 2
