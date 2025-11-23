"""
Creative Director Agent - Conversational brief gathering.
"""
import json  # ✅ ADD THIS if not already present
from typing import Dict, Any, List
from loguru import logger

from app.agents.base import BaseAgent
from app.schemas.project import StoryBrief, ProjectType
from app.config import settings


class CreativeDirectorAgent(BaseAgent):
    """
    Conversational agent that interviews the user to create a story brief.
    Enforces circuit breakers to prevent infinite questioning.
    """

    def __init__(self):
        super().__init__(
            name="CreativeDirector",
            model=settings.default_planning_model,
            temperature=0.8
        )

    async def start_conversation(
        self,
        project_type: str,
        initial_prompt: str
    ) -> Dict[str, str]:
        """
        Start the conversation with the user.
        """
        system_prompt = self.render_prompt(
            project_type=project_type,
            template_name="director",
            mode="start"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": initial_prompt}
        ]

        response = await self.call_llm(messages)

        return {
            "assistant_message": response["content"],
            "tokens_used": response["usage"]["total_tokens"]
        }

    async def continue_conversation(
        self,
        project_type: str,
        conversation_history: List[Dict[str, str]],
        user_message: str,
        turn_count: int,
        total_tokens: int
    ) -> Dict[str, Any]:
        """
        Continue conversation or force brief generation if limits reached.
        """
        # Circuit Breaker 1: Turn limit
        if turn_count >= settings.max_director_turns:
            logger.warning(
                f"⚠️ Max turns ({settings.max_director_turns}) reached. "
                "Forcing brief generation."
            )
            return await self.force_generate_brief(
                project_type, conversation_history, reason="turn_limit"
            )

        # Circuit Breaker 2: Token limit
        if total_tokens >= settings.max_director_tokens:
            logger.warning(
                f"⚠️ Token limit ({settings.max_director_tokens}) reached. "
                "Forcing brief generation."
            )
            return await self.force_generate_brief(
                project_type, conversation_history, reason="token_limit"
            )

        # Normal conversation flow
        conversation_history.append({"role": "user", "content": user_message})

        # Check if user wants to proceed
        if any(phrase in user_message.lower() for phrase in [
            "let's start", "begin writing", "good enough", "that's all"
        ]):
            logger.info("✅ User signaled readiness. Generating brief.")
            return await self.force_generate_brief(
                project_type, conversation_history, reason="user_ready"
            )

        # Continue asking questions
        response = await self.call_llm(conversation_history)

        conversation_history.append({
            "role": "assistant",
            "content": response["content"]
        })

        return {
            "assistant_message": response["content"],
            "tokens_used": response["usage"]["total_tokens"],
            "continue": True,
            "brief": None
        }

    async def force_generate_brief(
        self,
        project_type: str,
        conversation_history: List[Dict[str, str]],
        reason: str
    ) -> Dict[str, Any]:
        """
        Generate story brief from conversation so far.
        FAST-TRACK compatible & robust JSON fallback.
        """
        logger.info(f"📝 Generating brief (reason: {reason})")

        conversation_text = "\n".join([
            f"{m['role']}: {m['content']}"
            for m in conversation_history
        ])

        extraction_prompt = f"""Based on this user input, create a story brief in JSON format:

User Input: {conversation_text}

Output a JSON object with this structure:
{{
  "title": "Working Title",
  "premise": "One-sentence premise",
  "tone": "Overall tone (e.g., dark, humorous, serious)",
  "target_length": "short",
  "key_themes": ["theme1", "theme2"],
  "constraints": []
}}

Output ONLY valid JSON, no markdown code blocks."""

        messages = [
            {"role": "user", "content": extraction_prompt}
        ]

        try:
            response = await self.call_llm(
                messages,
                response_format={"type": "json_object"}
            )

            brief_data = json.loads(response["content"])
            # Ensure project_type is set
            brief_data["project_type"] = project_type

            brief = StoryBrief(**brief_data)

            logger.success(f"✅ Brief generated: {brief.title}")

            return {
                "brief": brief,
                "tokens_used": response["usage"]["total_tokens"],
                "continue": False,
                "assistant_message": f"Perfect! I've captured everything. Working title: **{brief.title}**"
            }

        except Exception as e:
            logger.error(f"Failed to parse brief: {e}")
            logger.warning("Creating fallback brief")
            fallback_brief = StoryBrief(
                project_type=ProjectType(project_type),
                title="Untitled Story",
                premise=conversation_text[:200] if conversation_text else "No premise provided.",
                tone="neutral",
                target_length="short",
                key_themes=["adventure"],
                constraints=[]
            )
            return {
                "brief": fallback_brief,
                "tokens_used": 0,
                "continue": False,
                "assistant_message": "Created basic brief"
            }

    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        LangGraph node execution.
        """
        director_state = state.get("director_state", {
            "messages": [],
            "turn_count": 0,
            "total_tokens": 0,
            "completed": False
        })

        # If first turn, start conversation
        if director_state["turn_count"] == 0:
            result = await self.start_conversation(
                project_type=state["project_type"],
                initial_prompt=state.get("initial_prompt", "")
            )

            director_state["messages"].append({
                "role": "assistant",
                "content": result["assistant_message"]
            })
            director_state["total_tokens"] += result["tokens_used"]
            director_state["turn_count"] += 1

        state["director_state"] = director_state
        return state
