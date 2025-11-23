"""
Unit tests for agents.
"""
import pytest
from unittest.mock import AsyncMock, patch
from app.agents.director import CreativeDirectorAgent
from app.agents.architect import ArchitectAgent
from app.schemas.project import StoryBrief, ProjectType


@pytest.fixture
def director_agent():
    return CreativeDirectorAgent()


@pytest.fixture
def architect_agent():
    return ArchitectAgent()


@pytest.mark.asyncio
async def test_director_conversation_start(director_agent):
    """Test director can start a conversation"""
    with patch.object(director_agent, 'call_llm', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "content": "Hello! Tell me about your story.",
            "usage": {"total_tokens": 50}
        }
        
        result = await director_agent.start_conversation(
            project_type="fiction",
            initial_prompt="I want to write a sci-fi story"
        )
        
        assert "assistant_message" in result
        assert "tokens_used" in result
        assert result["tokens_used"] == 50


@pytest.mark.asyncio
async def test_director_circuit_breaker_turns(director_agent):
    """Test director respects max turn limit"""
    conversation_history = [
        {"role": "user", "content": "test"} for _ in range(10)
    ]
    
    with patch.object(director_agent, 'force_generate_brief', new_callable=AsyncMock) as mock_force:
        mock_force.return_value = {
            "brief": StoryBrief(
                project_type=ProjectType.FICTION,
                title="Test",
                premise="Test premise",
                tone="Test tone",
                target_length="short"
            ),
            "tokens_used": 100,
            "continue": False
        }
        
        result = await director_agent.continue_conversation(
            project_type="fiction",
            conversation_history=conversation_history,
            user_message="More info",
            turn_count=5,  # At limit
            total_tokens=1000
        )
        
        # Should force brief generation
        mock_force.assert_called_once()
        assert result["continue"] is False


@pytest.mark.asyncio
async def test_architect_creates_outline(architect_agent):
    """Test architect can create chapter outline"""
    brief = {
        "title": "Test Story",
        "premise": "A test premise",
        "genre": "sci-fi",
        "target_length": "novella"
    }
    
    bible = {
        "entities": [],
        "world_context": [],
        "tone_guide": "test"
    }
    
    with patch.object(architect_agent, 'call_llm', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = {
            "content": '{"chapters": [{"chapter_number": 1, "title": "Chapter 1", "objectives": ["test"], "entities_involved": [], "estimated_word_count": 2000}]}',
            "usage": {"total_tokens": 200}
        }
        
        outline = await architect_agent.create_outline(
            project_type="fiction",
            brief=brief,
            bible=bible
        )
        
        assert len(outline) == 1
        assert outline[0].chapter_number == 1
        assert outline[0].title == "Chapter 1"
