"""
Pydantic schemas for project, chapters, and story elements.
"""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum


class ProjectType(str, Enum):
    FICTION = "fiction"
    BIOGRAPHY = "biography"
    TECHNICAL = "technical"


class Entity(BaseModel):
    """Universal entity (character/figure/concept)"""
    name: str
    description: str
    role: str
    current_status: str = "Active"


class Milestone(BaseModel):
    """Universal milestone (plot beat/life event/learning outcome)"""
    title: str
    description: str
    key_points: List[str] = []


class StoryBrief(BaseModel):
    """Output from Creative Director"""
    project_type: ProjectType
    title: str
    premise: str
    tone: str
    target_length: str  # "short", "novella", "novel"
    key_themes: List[str] = []
    constraints: List[str] = []  # User preferences/taboos


class UniversalBible(BaseModel):
    """Genre-agnostic project bible"""
    project_type: ProjectType
    title: str
    
    # Polymorphic fields
    entities: List[Entity] = Field(
        description="Characters (fiction) / Key Figures (bio) / Concepts (technical)"
    )
    world_context: List[str] = Field(
        description="World Rules (fiction) / Historical Context (bio) / Prerequisites (technical)"
    )
    tone_guide: str
    
    # Additional metadata
    metadata: Dict[str, Any] = {}


class ChapterOutline(BaseModel):
    """Single chapter outline"""
    chapter_number: int
    title: str
    objectives: List[str] = Field(
        description="Plot points (fiction) / Events (bio) / Learning outcomes (technical)"
    )
    entities_involved: List[str] = []
    setting: Optional[str] = None
    estimated_word_count: int = 2000


class ProjectOutline(BaseModel):
    """Complete project outline"""
    total_chapters: int
    chapters: List[ChapterOutline]


class ChapterDraft(BaseModel):
    """Writer output"""
    chapter_number: int
    title: str
    content: str  # Markdown
    word_count: int
    emotional_arc: Optional[str] = None


class CriticScore(BaseModel):
    """Critic evaluation"""
    score: float = Field(ge=0, le=10)
    strengths: List[str] = []
    weaknesses: List[str] = []
    rewrite_instructions: Optional[str] = None


class ProjectCreate(BaseModel):
    """API request to create project"""
    project_type: ProjectType
    initial_prompt: str


class ProjectResponse(BaseModel):
    """API response"""
    id: int
    title: str
    project_type: ProjectType
    status: str
    created_at: datetime
