"""
Story Architect Agent - Creates outline and story bible.
"""
import json
from typing import Dict, Any
from loguru import logger

from app.agents.base import BaseAgent
from app.schemas.project import UniversalBible, ChapterOutline, Entity
from app.config import settings


class ArchitectAgent(BaseAgent):
    """
    Plans the entire project structure based on the brief.
    Outputs: story bible + chapter outline.
    """

    def __init__(self):
        super().__init__(
            name="Architect",
            model=settings.default_planning_model,
            temperature=0.7
        )

    async def create_story_bible(
        self,
        project_type: str,
        brief: Dict[str, Any]
    ) -> UniversalBible:
        """
        Generate the story bible (world rules, characters, etc.)
        """
        prompt = self.render_prompt(
            project_type=project_type,
            template_name="architect",
            mode="bible",
            brief=brief
        )

        messages = [{"role": "user", "content": prompt}]

        response = await self.call_llm(
            messages,
            response_format={"type": "json_object"}
        )

        try:
            bible_data = json.loads(response["content"])

            # ✅ FIX: Normalize the JSON structure
            bible_data = self._normalize_bible_data(bible_data)

            bible = UniversalBible(**bible_data)

            logger.success(f"✅ Story bible created with {len(bible.entities)} entities")
            return bible

        except Exception as e:
            logger.error(f"Failed to parse story bible: {e}")
            logger.debug(f"Raw response: {response['content']}")
            raise

    def _normalize_bible_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize LLM output to match Pydantic schema.
        Handles cases where LLM returns objects instead of strings.
        """
        # Fix world_context (should be List[str])
        if "world_context" in data:
            normalized_context = []
            for item in data["world_context"]:
                if isinstance(item, dict):
                    # Extract 'text' field if it's a dict
                    normalized_context.append(item.get("text", str(item)))
                else:
                    normalized_context.append(str(item))
            data["world_context"] = normalized_context

        # Fix tone_guide (should be str)
        if "tone_guide" in data:
            if isinstance(data["tone_guide"], dict):
                # Combine dict values into a single string
                tone_parts = [f"{k}: {v}" for k, v in data["tone_guide"].items()]
                data["tone_guide"] = "; ".join(tone_parts)
            else:
                data["tone_guide"] = str(data["tone_guide"])

        # Fix entities (extract text from dicts if needed)
        if "entities" in data:
            normalized_entities = []
            for entity in data["entities"]:
                if isinstance(entity, dict):
                    # Ensure all entity fields are strings
                    normalized_entity = {}
                    for key, value in entity.items():
                        if isinstance(value, dict):
                            normalized_entity[key] = str(value.get("text", value))
                        else:
                            normalized_entity[key] = str(value)
                    normalized_entities.append(normalized_entity)
                else:
                    normalized_entities.append(entity)
            data["entities"] = normalized_entities

        # Ensure project_type is set
        if "project_type" not in data:
            data["project_type"] = "fiction"

        # Ensure title is set
        if "title" not in data:
            data["title"] = "Untitled"

        return data

    async def create_outline(
        self,
        project_type: str,
        brief: Dict[str, Any],
        bible: Dict[str, Any]
    ) -> list[ChapterOutline]:
        """
        Generate chapter-by-chapter outline.
        """
        prompt = self.render_prompt(
            project_type=project_type,
            template_name="architect",
            mode="outline",
            brief=brief,
            bible=bible
        )

        messages = [{"role": "user", "content": prompt}]

        response = await self.call_llm(
            messages,
            max_tokens=4000,
            response_format={"type": "json_object"}
        )

        try:
            outline_data = json.loads(response["content"])

            # ✅ FIX: Normalize chapter data
            chapters = []
            for ch in outline_data.get("chapters", []):
                # Normalize objectives (should be List[str])
                if "objectives" in ch:
                    normalized_obj = []
                    for obj in ch["objectives"]:
                        if isinstance(obj, dict):
                            normalized_obj.append(obj.get("text", str(obj)))
                        else:
                            normalized_obj.append(str(obj))
                    ch["objectives"] = normalized_obj

                # Normalize entities_involved (should be List[str])
                if "entities_involved" in ch:
                    normalized_entities = []
                    for entity in ch["entities_involved"]:
                        if isinstance(entity, dict):
                            normalized_entities.append(entity.get("name", str(entity)))
                        else:
                            normalized_entities.append(str(entity))
                    ch["entities_involved"] = normalized_entities

                chapters.append(ChapterOutline(**ch))

            logger.success(f"✅ Outline created with {len(chapters)} chapters")
            return chapters

        except Exception as e:
            logger.error(f"Failed to parse outline: {e}")
            raise

    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution.
        """
        brief = state.get("story_brief")
        if not brief:
            raise ValueError("No story brief found in state")

        project_type = state["project_type"]
        brief_dict = brief if isinstance(brief, dict) else brief.model_dump()

        # Create story bible
        bible = await self.create_story_bible(project_type, brief_dict)

        # Create outline
        outline = await self.create_outline(
            project_type,
            brief_dict,
            bible.model_dump()
        )

        state["story_bible"] = bible
        state["outline"] = outline
        state["total_chapters"] = len(outline)

        return state
