"""Parse ChatGPT conversation tree into flat ordered messages."""

from typing import List, Dict, Any, Optional

from .models import Message, Attachment, ConversationFull


def linearize_conversation(raw_json: Dict[str, Any]) -> List[str]:
    """Walk from current_node to root, return ordered node IDs.

    ChatGPT stores conversations as a tree (branching when user edits
    or regenerates). We follow the active branch by walking backward
    from current_node through parent references.
    """
    mapping = raw_json.get("mapping", {})
    current = raw_json.get("current_node")

    if current is None:
        return []

    path = []
    seen = set()
    while current is not None and current not in seen:
        seen.add(current)
        path.append(current)
        node = mapping.get(current, {})
        current = node.get("parent")

    path.reverse()
    return path


def extract_attachments(parts: List[Any]) -> List[Attachment]:
    """Extract file/image attachments from message content parts."""
    attachments = []

    for part in parts:
        if not isinstance(part, dict):
            continue

        asset_pointer = part.get("asset_pointer", "")
        content_type = part.get("content_type", "")

        if not asset_pointer:
            continue

        # Extract file ID from "file-service://file-abc123"
        # or "sediment://file_000000..."
        if "file-service://" in asset_pointer:
            file_id = asset_pointer.replace("file-service://", "")
        elif "sediment://" in asset_pointer:
            file_id = asset_pointer.replace("sediment://", "")
        else:
            continue

        name = part.get("name", "")

        if not name and "image" in content_type:
            name = f"{file_id}.png"

        attachments.append(Attachment(
            file_id=file_id,
            name=name,
            mime_type=part.get("mime_type"),
            size=part.get("size"),
        ))

    return attachments


def _parse_message_node(node: Dict[str, Any]) -> Optional[Message]:
    """Parse a single node from the mapping into a Message.

    Returns None if the node has no message or should be skipped.
    """
    msg_data = node.get("message")
    if msg_data is None:
        return None

    author = msg_data.get("author", {})
    role = author.get("role", "unknown")

    content = msg_data.get("content", {})
    content_type = content.get("content_type", "text")
    parts = content.get("parts", [])

    # Skip system messages with empty content
    if role == "system" and all(_is_empty_part(p) for p in parts):
        return None

    # Skip internal content types
    if content_type in ("model_editable_context", "user_editable_context"):
        return None

    metadata = msg_data.get("metadata", {})
    model_slug = metadata.get("model_slug")

    return Message(
        id=msg_data.get("id", node.get("id", "")),
        role=role,
        content_type=content_type,
        content_parts=parts,
        model_slug=model_slug,
        create_time=msg_data.get("create_time"),
        metadata=metadata,
    )


def _is_empty_part(part: Any) -> bool:
    """Check if a content part is empty."""
    if part is None:
        return True
    if isinstance(part, str) and part.strip() == "":
        return True
    return False


def parse_conversation(
    raw_json: Dict[str, Any],
    conversation_id: str,
    is_archived: bool = False,
) -> ConversationFull:
    """Parse a full conversation API response into structured data.

    Walks the tree from root to current_node, extracts messages
    and attachments.
    """
    node_ids = linearize_conversation(raw_json)
    mapping = raw_json.get("mapping", {})

    messages = []
    all_attachments = []

    for node_id in node_ids:
        node = mapping.get(node_id, {})
        msg = _parse_message_node(node)
        if msg is None:
            continue

        messages.append(msg)

        # Extract attachments from this message's parts
        attachments = extract_attachments(msg.content_parts)
        all_attachments.extend(attachments)

    return ConversationFull(
        id=conversation_id,
        title=raw_json.get("title"),
        create_time=raw_json.get("create_time"),
        update_time=raw_json.get("update_time"),
        is_archived=is_archived,
        messages=messages,
        attachments=all_attachments,
        raw_json=raw_json,
    )
