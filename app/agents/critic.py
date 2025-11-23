"""
Internal Critic Agent - Reviews and scores chapters.
"""
import json
from typing import Dict, Any
from loguru import logger

from app.agents.base import BaseAgent
from app.schemas.project import CriticScore
from app.config import settings


class CriticAgent(BaseAgent):
    """
    Quality control agent. Reviews drafts and provides scores + feedback.
    """
    
    def __init__(self):
        super().__init__(
            name="Critic",
            model=settings.default_critic_model,
            temperature=0.3  # Lower temp for objective analysis
        )
    
    async def review_chapter(
        self,
        project_type: str,
        chapter_draft: str,
        chapter_outline: Dict[str, Any],
        story_bible: Dict[str, Any]
    ) -> CriticScore:
        """
        Review a chapter and return score + feedback.
        """
        prompt = self.render_prompt(
            project_type=project_type,
            template_name="critic",
            draft=chapter_draft,
            outline=chapter_outline,
            bible=story_bible
        )
        
        messages = [{"role": "user", "content": prompt}]
        
        response = await self.call_llm(
            messages,
            response_format={"type": "json_object"}
        )
        
        try:
            score_data = json.loads(response["content"])
            score = CriticScore(**score_data)
            
            logger.info(f"📊 Chapter scored: {score.score}/10")
            
            return score
        
        except Exception as e:
            logger.error(f"Failed to parse critic score: {e}")
            raise
    
    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution.
        """
        draft = state.get("current_draft")
        if not draft:
            raise ValueError("No draft to review")
        
        chapter_outline = state.get("current_chapter_outline")
        story_bible = state.get("story_bible")
        
        # Convert to dicts
        chapter_dict = chapter_outline if isinstance(chapter_outline, dict) else chapter_outline.model_dump()
        bible_dict = story_bible if isinstance(story_bible, dict) else story_bible.model_dump()
        
        # Review
        score = await self.review_chapter(
            project_type=state["project_type"],
            chapter_draft=draft,
            chapter_outline=chapter_dict,
            story_bible=bible_dict
        )
        
        state["critic_score"] = score.score
        state["critic_feedback"] = score.rewrite_instructions
        
        return state
