"""
Continuity Keeper Agent - Updates story bible and maintains memory.
"""
import json
from typing import Dict, Any
from loguru import logger

from app.agents.base import BaseAgent
from app.config import settings


class ContinuityAgent(BaseAgent):
    """
    Memory management agent. Updates story bible with new facts from each chapter.
    """
    
    def __init__(self):
        super().__init__(
            name="Continuity",
            model=settings.default_planning_model,
            temperature=0.3
        )
    
    async def summarize_chapter(
        self,
        chapter_content: str
    ) -> str:
        """
        Create concise summary for context window optimization.
        """
        prompt = f"""Summarize this chapter in 2-3 sentences, focusing on:
- Key plot events
- Character developments
- New information revealed

Chapter:
{chapter_content}

Output only the summary, no extra text."""
        
        messages = [{"role": "user", "content": prompt}]
        response = await self.call_llm(messages, max_tokens=200)
        
        return response["content"].strip()
    
    async def update_bible(
        self,
        project_type: str,
        chapter_content: str,
        current_bible: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract updates from chapter and merge into bible.
        """
        prompt = f"""Review this chapter and extract any NEW information that should be added to the story bible.

Current Bible:
{json.dumps(current_bible, indent=2)}

New Chapter:
{chapter_content}

Output JSON with ONLY new/changed information:
```
{{
  "new_entities": [],
  "updated_entities": [
    {{"name": "John", "current_status": "Injured"}}
  ],
  "new_world_rules": [],
  "new_metadata": {{}}
}}
```

If nothing changed, return empty arrays. Output ONLY valid JSON."""
        
        messages = [{"role": "user", "content": prompt}]
        response = await self.call_llm(
            messages,
            response_format={"type": "json_object"}
        )
        
        try:
            updates = json.loads(response["content"])
            
            # Merge updates into bible
            if updates.get("new_entities"):
                current_bible.setdefault("entities", []).extend(updates["new_entities"])
            
            if updates.get("updated_entities"):
                for update in updates["updated_entities"]:
                    # Find and update entity
                    for entity in current_bible.get("entities", []):
                        if entity["name"] == update["name"]:
                            entity.update(update)
            
            if updates.get("new_world_rules"):
                current_bible.setdefault("world_context", []).extend(updates["new_world_rules"])
            
            logger.info("📚 Story bible updated")
            return current_bible
        
        except Exception as e:
            logger.error(f"Failed to update bible: {e}")
            return current_bible  # Return unchanged on error
    
    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution.
        """
        draft = state.get("current_draft")
        if not draft:
            return state
        
        # Summarize chapter
        summary = await self.summarize_chapter(draft)
        
        # Update bible
        bible = state.get("story_bible", {})
        bible_dict = bible if isinstance(bible, dict) else bible.model_dump()
        
        updated_bible = await self.update_bible(
            project_type=state["project_type"],
            chapter_content=draft,
            current_bible=bible_dict
        )
        
        # Update state
        state["previous_chapter_summary"] = summary
        state["chapter_summaries"] = state.get("chapter_summaries", []) + [summary]
        state["story_bible"] = updated_bible
        
        return state
