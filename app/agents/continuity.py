"""
Continuity Keeper Agent - Updates story bible and maintains memory, with enhanced spatial/temporal tracking.
"""
import json
from typing import Dict, Any
from loguru import logger

from app.agents.base import BaseAgent
from app.config import settings


class ContinuityAgent(BaseAgent):
    """
    Memory management agent. Updates story bible with new facts from each chapter, including precise spatial and temporal continuity.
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
        state: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enhanced: Update the story bible with new information from the latest chapter, tracking precise location, time, items, and character positions.
        """
        current_chapter = state.get("current_chapter_index", 0) + 1
        current_draft = state.get("current_draft", "")
        story_bible = state.get("story_bible")
        # If pydantic model, dump to JSON. Else to str.
        story_bible_str = story_bible.model_dump_json() if hasattr(story_bible, "model_dump_json") else (
            json.dumps(story_bible, indent=2) if isinstance(story_bible, dict) else str(story_bible)
        )

        prompt = f"""
You are a Continuity Expert. Update the story bible with details from Chapter {current_chapter}.

**CRITICAL: Track these precisely:**
1. **Current Physical Location**: Where are characters standing RIGHT NOW at end of chapter?
2. **Timeline**: What time of day is it? How much time has passed?
3. **Possession Status**: Who is carrying what important items?
4. **Character States**: Injuries, emotional states, knowledge gained

**Chapter {current_chapter} Content:**
{current_draft}

**Current Story Bible:**
{story_bible_str}

**Update the bible with:**
1. Entity updates (character development, new information)
2. New world context (locations discovered, rules learned)
3. ✅ **CURRENT_STATE** section with:
   - exact_location: "Inside the central chamber of Zorath" (be specific)
   - time_of_day: "Late afternoon, shadows lengthening"
   - key_items: {{"orb": "in Marcus's possession", "map": "with Elena"}}
   - character_positions: {{"Elena": "standing at altar", "Jamal": "guarding entrance"}}

Output JSON matching UniversalBible schema, but include a new top-level field `"current_state"` as described above.

If nothing changed, return empty arrays and only update `"current_state"`.
Output ONLY valid JSON.
"""
        messages = [{"role": "user", "content": prompt}]
        response = await self.call_llm(
            messages,
            response_format={"type": "json_object"}
        )

        try:
            updates = json.loads(response["content"])
            # Merge structured current_state info
            if "current_state" in updates:
                story_bible["current_state"] = updates["current_state"]

            # Merge other changes as before
            if updates.get("new_entities"):
                story_bible.setdefault("entities", []).extend(updates["new_entities"])

            if updates.get("updated_entities"):
                for update in updates["updated_entities"]:
                    # Find and update entity
                    found = False
                    for entity in story_bible.get("entities", []):
                        if entity["name"] == update["name"]:
                            entity.update(update)
                            found = True
                            break
                    # If entity not found, consider adding it as new (optional)
            if updates.get("new_world_rules"):
                story_bible.setdefault("world_context", []).extend(updates["new_world_rules"])

            logger.info("📚 Story bible updated (with enhanced location/timeline tracking)")
            return story_bible

        except Exception as e:
            logger.error(f"Failed to update bible: {e}")
            return story_bible  # Return unchanged on error

    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution with enhanced continuity tracking.
        """
        draft = state.get("current_draft")
        if not draft:
            return state

        # Summarize chapter
        summary = await self.summarize_chapter(draft)

        # Use full state for update_bible for enhanced tracking
        bible = state.get("story_bible", {})
        if not isinstance(bible, dict) and hasattr(bible, "model_dump"):
            state["story_bible"] = bible.model_dump()
        updated_bible = await self.update_bible(state)

        # Update state
        state["previous_chapter_summary"] = summary
        state["chapter_summaries"] = state.get("chapter_summaries", []) + [summary]
        state["story_bible"] = updated_bible

        return state
