"""
Integration tests for LangGraph workflow.
"""
import pytest
from unittest.mock import AsyncMock, patch
from app.workflow.conditions import (
    should_rewrite_chapter,
    should_continue_chapters
)


def test_should_rewrite_quality_threshold():
    """Test rewrite condition with quality score"""
    # High score - should approve
    state = {
        "critic_score": 9.0,
        "retry_count": 0
    }
    assert should_rewrite_chapter(state) == "continuity"
    
    # Low score - should rewrite
    state = {
        "critic_score": 7.0,
        "retry_count": 0
    }
    assert should_rewrite_chapter(state) == "writer"


def test_should_rewrite_max_retries():
    """Test rewrite condition respects max retries"""
    state = {
        "critic_score": 7.0,
        "retry_count": 2,  # At max
        "warnings": []
    }
    
    result = should_rewrite_chapter(state)
    
    # Should force approve despite low score
    assert result == "continuity"
    # Warning should be added
    assert len(state["warnings"]) > 0


def test_should_continue_chapters():
    """Test chapter loop continuation"""
    # More chapters to write
    state = {
        "current_chapter_index": 0,
        "outline": [{"chapter_number": 1}, {"chapter_number": 2}]
    }
    assert should_continue_chapters(state) == "writer"
    
    # All chapters done
    state = {
        "current_chapter_index": 2,
        "outline": [{"chapter_number": 1}, {"chapter_number": 2}]
    }
    assert should_continue_chapters(state) == "compiler"
