"""Tests for conversation tree parser."""

import json
import os
import pytest

from exodus.conversation import (
    linearize_conversation,
    parse_conversation,
    extract_attachments,
)

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load_fixture(name):
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as f:
        return json.load(f)


class TestLinearize:
    """Test tree walking from current_node to root."""

    def test_simple_chain(self):
        raw = load_fixture("sample_conversation.json")
        path = linearize_conversation(raw)
        # Should be root -> system -> user -> assistant
        assert len(path) == 4
        assert path[0] == "root-node"
        assert path[-1] == "msg-assistant-1"

    def test_follows_current_node_branch(self):
        raw = load_fixture("branching_conversation.json")
        path = linearize_conversation(raw)
        # Should follow v2 branch (current_node), not v1
        assert "msg-assistant-v2" in path
        assert "msg-assistant-v1" not in path

    def test_empty_mapping(self):
        raw = {"current_node": None, "mapping": {}}
        path = linearize_conversation(raw)
        assert path == []

    def test_missing_current_node(self):
        raw = {"mapping": {"a": {"id": "a", "parent": None, "children": []}}}
        path = linearize_conversation(raw)
        assert path == []


class TestParseConversation:
    """Test full conversation parsing."""

    def test_parses_messages(self):
        raw = load_fixture("sample_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-001")
        # System messages with empty content should be skipped
        # Should have user + assistant
        roles = [m.role for m in convo.messages]
        assert "user" in roles
        assert "assistant" in roles

    def test_preserves_content(self):
        raw = load_fixture("sample_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-001")
        user_msgs = [m for m in convo.messages if m.role == "user"]
        assert len(user_msgs) == 1
        assert "capital of France" in str(user_msgs[0].content_parts)

    def test_preserves_title(self):
        raw = load_fixture("sample_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-001")
        assert convo.title == "Test Conversation"

    def test_branching_follows_active(self):
        raw = load_fixture("branching_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-002")
        assistant_msgs = [m for m in convo.messages if m.role == "assistant"]
        assert len(assistant_msgs) == 1
        assert "regenerated" in str(assistant_msgs[0].content_parts)

    def test_preserves_raw_json(self):
        raw = load_fixture("sample_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-001")
        assert "mapping" in convo.raw_json

    def test_extracts_model_slug(self):
        raw = load_fixture("sample_conversation.json")
        convo = parse_conversation(raw, conversation_id="conv-001")
        assistant_msgs = [m for m in convo.messages if m.role == "assistant"]
        assert assistant_msgs[0].model_slug == "gpt-4"


class TestExtractAttachments:
    """Test attachment/image extraction from message parts."""

    def test_extracts_image_pointer(self):
        parts = [
            "Here is the image:",
            {
                "content_type": "image_asset_pointer",
                "asset_pointer": "file-service://file-abc123",
                "metadata": {},
            },
        ]
        attachments = extract_attachments(parts)
        assert len(attachments) == 1
        assert attachments[0].file_id == "file-abc123"

    def test_extracts_file_pointer(self):
        parts = [
            {
                "content_type": "file_asset_pointer",
                "asset_pointer": "file-service://file-xyz789",
                "name": "data.csv",
            },
        ]
        attachments = extract_attachments(parts)
        assert len(attachments) == 1
        assert attachments[0].file_id == "file-xyz789"
        assert attachments[0].name == "data.csv"

    def test_no_attachments_in_text(self):
        parts = ["Just a plain text message"]
        attachments = extract_attachments(parts)
        assert len(attachments) == 0

    def test_empty_parts(self):
        attachments = extract_attachments([])
        assert len(attachments) == 0
