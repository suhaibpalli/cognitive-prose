"""
LangGraph state definitions.
"""
from typing import List, Optional, Dict, Any
from typing_extensions import TypedDict
from app.schemas.project import (
    StoryBrief,
    UniversalBible,
    ChapterOutline,
    ChapterDraft,
    CriticScore
)

class DirectorState(TypedDict):
    """State for Creative Director conversation"""
    messages: List[Dict[str, str]]
    turn_count: int
    total_tokens: int
    completed: bool

class StoryState(TypedDict, total=False):
    """State for story generation workflow"""

    # Project metadata
    project_id: int
    project_type: str
    initial_prompt: str

    # Director phase
    director_state: Dict[str, Any]

    # Story components
    story_brief: Optional[Any]
    story_bible: Optional[Any]
    outline: Optional[List[Any]]

    # Current chapter tracking
    current_chapter_index: int
    current_chapter_outline: Optional[Any]
    current_chapter_id: Optional[int]  # ✅ ADD THIS LINE!
    current_draft: Optional[str]

    # Quality control
    critic_score: Optional[float]
    critic_feedback: Optional[str]
    retry_count: int

    # Memory/context
    previous_chapter_summary: str
    chapter_summaries: List[str]

    # Metadata
    user_approved: bool
    warnings: List[str]
    errors: List[str]
    total_tokens_used: int

    # Output
    book_path: Optional[str]
