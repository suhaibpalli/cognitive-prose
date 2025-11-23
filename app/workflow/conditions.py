"""
Conditional edges for LangGraph workflow.
"""
from typing import Literal
from loguru import logger
from app.config import settings


def should_continue_director(state: dict) -> Literal["continue", "architect"]:
    """
    Decide if Director should continue asking questions or move to Architect.
    """
    director_state = state.get("director_state", {})
    
    # Check if brief is generated
    if state.get("story_brief"):
        logger.info("✅ Brief ready, moving to Architect")
        return "architect"
    
    # Check circuit breakers
    if director_state.get("turn_count", 0) >= settings.max_director_turns:
        logger.warning("⚠️ Max turns reached, forcing to Architect")
        return "architect"
    
    if director_state.get("total_tokens", 0) >= settings.max_director_tokens:
        logger.warning("⚠️ Max tokens reached, forcing to Architect")
        return "architect"
    
    return "continue"


def should_rewrite_chapter(state: dict) -> Literal["writer", "continuity", "user_review"]:
    """
    Decide if chapter needs rewrite or can proceed.
    """
    score = state.get("critic_score", 0)
    retry_count = state.get("retry_count", 0)
    
    # Quality threshold met
    if score >= settings.min_quality_score:
        logger.info(f"✅ Quality threshold met ({score}/10), proceeding")
        return "continuity"
    
    # Max retries reached - force accept with warning
    if retry_count >= settings.max_critic_retries:
        logger.warning(
            f"⚠️ Max retries reached. Score: {score}/10 (below {settings.min_quality_score}). "
            "Accepting chapter with warning."
        )
        # Add warning to state
        if "warnings" not in state:
            state["warnings"] = []
        state["warnings"].append(
            f"Chapter {state.get('current_chapter_index', 0) + 1} "
            f"quality {score}/10 (below target {settings.min_quality_score})"
        )
        return "continuity"
    
    # Retry with feedback
    logger.info(f"🔄 Score {score}/10, retry {retry_count + 1}/{settings.max_critic_retries}")
    state["retry_count"] = retry_count + 1
    return "writer"


def should_continue_chapters(state: dict) -> Literal["writer", "compiler"]:
    """
    Decide if more chapters need to be written or compilation should start.
    """
    current_index = state.get("current_chapter_index", 0)
    outline = state.get("outline", [])
    total_chapters = len(outline)
    
    # Log progress
    logger.info(f"📊 Progress: {current_index}/{total_chapters} chapters complete")
    
    if current_index < total_chapters:
        logger.info(f"📝 Moving to chapter {current_index + 1}/{total_chapters}")
        return "writer"  # ✅ Return "writer" instead of "setup_chapter"
    else:
        logger.success(f"🎉 All {total_chapters} chapters complete! Compiling...")
        return "compiler"
