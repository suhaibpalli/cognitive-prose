"""
Prose Writer Agent - Drafts chapters.
"""
from typing import Dict, Any
from loguru import logger

from app.agents.base import BaseAgent
from app.schemas.project import ChapterDraft
from app.config import settings


class WriterAgent(BaseAgent):
    """
    Creative writing agent. Drafts prose based on outline and context.
    """
    
    def __init__(self):
        super().__init__(
            name="Writer",
            model=settings.default_creative_model,  # Groq for speed
            temperature=0.8
        )
    
    async def write_chapter(
        self,
        project_type: str,
        chapter_outline: Dict[str, Any],
        story_bible: Dict[str, Any],
        previous_summary: str = "",
        feedback: str = ""
    ) -> str:
        """
        Write a chapter based on outline and context.
        """
        prompt = self.render_prompt(
            project_type=project_type,
            template_name="writer",
            chapter_outline=chapter_outline,
            story_bible=story_bible,
            previous_summary=previous_summary,
            feedback=feedback
        )
        
        messages = [{"role": "user", "content": prompt}]
        
        response = await self.call_llm(
            messages,
            max_tokens=4000  # ~3000 words
        )
        
        content = response["content"]
        word_count = len(content.split())
        
        logger.info(f"✍️ Drafted chapter {chapter_outline['chapter_number']} ({word_count} words)")
        
        return content
    
    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution.
        """
        chapter_outline = state.get("current_chapter_outline")
        if not chapter_outline:
            raise ValueError("No chapter outline in state")
        
        # Get context
        story_bible = state.get("story_bible")
        previous_summary = state.get("previous_chapter_summary", "")
        feedback = state.get("critic_feedback", "")
        
        # Convert to dicts if pydantic models
        chapter_dict = chapter_outline if isinstance(chapter_outline, dict) else chapter_outline.model_dump()
        bible_dict = story_bible if isinstance(story_bible, dict) else story_bible.model_dump()
        
        # Write chapter
        content = await self.write_chapter(
            project_type=state["project_type"],
            chapter_outline=chapter_dict,
            story_bible=bible_dict,
            previous_summary=previous_summary,
            feedback=feedback
        )
        
        state["current_draft"] = content
        
        return state
