"""Data models for conversations and checkpoints."""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union


class Message(BaseModel):
    """A single message in a conversation."""

    id: str
    role: str  # "user", "assistant", "system", "tool"
    content_type: str = "text"
    content_parts: List[Any] = []
    model_slug: Optional[str] = None
    create_time: Optional[Union[float, str]] = None
    metadata: Dict[str, Any] = {}


class Attachment(BaseModel):
    """A file/image attached to a conversation."""

    file_id: str
    name: str = ""
    mime_type: Optional[str] = None
    size: Optional[int] = None
    downloaded: bool = False
    local_path: Optional[str] = None


class ConversationSummary(BaseModel):
    """From the listing endpoint (lightweight)."""

    id: str
    title: Optional[str] = None
    create_time: Optional[Union[float, str]] = None
    update_time: Optional[Union[float, str]] = None
    is_archived: bool = False


class ConversationFull(BaseModel):
    """Full conversation with parsed messages."""

    id: str
    title: Optional[str] = None
    create_time: Optional[Union[float, str]] = None
    update_time: Optional[Union[float, str]] = None
    model_slug: Optional[str] = None
    is_archived: bool = False
    messages: List[Message] = []
    attachments: List[Attachment] = []
    raw_json: Dict[str, Any] = {}


class Checkpoint(BaseModel):
    """Resume state persisted between runs."""

    completed_ids: List[str] = []
    failed_ids: List[str] = []
    total_active: Optional[int] = None
    total_archived: Optional[int] = None
    last_updated: Optional[str] = None
