"""
Database setup and models using SQLAlchemy 2.0.
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import create_engine, String, Text, Float, Integer, DateTime, Enum as SQLEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from app.config import settings
import enum

# Create engine
engine = create_engine(
    settings.database_url,
    echo=settings.debug,
    connect_args={"check_same_thread": False}  # SQLite specific
)

class Base(DeclarativeBase):
    """Base class for all models"""
    pass

class ProjectType(str, enum.Enum):
    """Project type enum"""
    FICTION = "fiction"
    BIOGRAPHY = "biography"
    TECHNICAL = "technical"

class ProjectStatus(str, enum.Enum):
    """Project status enum"""
    DRAFTING = "drafting"
    PLANNING = "planning"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"

class ChapterStatus(str, enum.Enum):
    """Chapter status enum"""
    PENDING = "pending"
    DRAFTING = "drafting"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    FAILED = "failed"


class Project(Base):
    """Main project table"""
    __tablename__ = "projects"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    project_type: Mapped[ProjectType] = mapped_column(SQLEnum(ProjectType))
    status: Mapped[ProjectStatus] = mapped_column(
        SQLEnum(ProjectStatus),
        default=ProjectStatus.DRAFTING
    )
    
    # Brief data (stored as JSON text)
    brief_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    outline_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    bible_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # ✅ NEW: Progress tracking
    current_phase: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, default="Idle")
    progress_message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Metadata
    total_chapters: Mapped[int] = mapped_column(Integer, default=0)
    completed_chapters: Mapped[int] = mapped_column(Integer, default=0)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )


class Chapter(Base):
    """Chapter table"""
    __tablename__ = "chapters"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    chapter_number: Mapped[int] = mapped_column(Integer)
    
    title: Mapped[str] = mapped_column(String(500))
    outline_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Content
    draft_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    final_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Quality metrics
    critic_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    critic_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Status
    status: Mapped[ChapterStatus] = mapped_column(
        SQLEnum(ChapterStatus),
        default=ChapterStatus.PENDING
    )
    warning: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Metadata
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    generation_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )


class AgentLog(Base):
    """Detailed agent execution logs"""
    __tablename__ = "agent_logs"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    chapter_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    agent_name: Mapped[str] = mapped_column(String(100))
    phase: Mapped[str] = mapped_column(String(100))
    
    # Usage metrics
    model_used: Mapped[str] = mapped_column(String(100))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0)
    
    # Details
    input_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    output_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )


# Create all tables
def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(engine)


def get_session() -> Session:
    """Get database session"""
    return Session(engine)
