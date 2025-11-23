import json  # ✅ ADD THIS if not already present
"""
LangGraph node wrapper functions.
"""
from typing import Dict, Any
from loguru import logger

from app.agents.director import CreativeDirectorAgent
from app.agents.architect import ArchitectAgent
from app.agents.writer import WriterAgent
from app.agents.critic import CriticAgent
from app.agents.continuity import ContinuityAgent
from app.agents.compiler import CompilerAgent
from app.core.database import get_session, Chapter, Project, ChapterStatus
from app.config import settings

# === PROGRESS TRACKING SUPPORT ===

def update_progress(project_id: int, phase: str, message: str):
    """Update project progress in database"""
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if project:
            project.current_phase = phase
            project.progress_message = message
            session.commit()
            logger.info(f"📊 Progress: {phase} - {message}")
    except Exception as e:
        logger.error(f"Failed to update progress: {e}")
    finally:
        session.close()

# Initialize agents
director_agent = CreativeDirectorAgent()
architect_agent = ArchitectAgent()
writer_agent = WriterAgent()
critic_agent = CriticAgent()
continuity_agent = ContinuityAgent()
compiler_agent = CompilerAgent()


async def director_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Director agent node - handles brief creation"""

    project_id = state.get("project_id")
    update_progress(project_id, "Director", "Creating story brief...")

    logger.info("🎬 Director: Gathering brief...")

    # Fast-track/fail-safe mode: ensure story_brief is always created
    if "director_state" not in state or not state["director_state"].get("completed"):
        if "director_state" not in state:
            state["director_state"] = {
                "messages": [],
                "turn_count": 0,
                "total_tokens": 0,
                "completed": False
            }

        logger.info("⚡ Fast-track mode: Generating brief directly")

        # Prepare initial prompt for brief extraction
        initial_prompt = state.get("initial_prompt", "Generate a story")
        project_type = state.get("project_type", "fiction")

        result = await director_agent.force_generate_brief(
            project_type=project_type,
            conversation_history=[
                {
                    "role": "user",
                    "content": initial_prompt
                }
            ],
            reason="fast_track"
        )

        state["story_brief"] = result["brief"]
        state["director_state"]["completed"] = True

        logger.success(f"✅ Brief created: {result['brief'].title}")

    update_progress(project_id, "Director", "Brief complete!")
    return state


async def architect_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Architect agent node"""
    project_id = state.get("project_id")
    update_progress(project_id, "Architect", "Creating story outline...")

    logger.info("🏗️ Architect: Creating outline...")
    result = await architect_agent.run(state)
    
    # Save outline to database
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=state["project_id"]).first()
        if project:
            project.brief_json = json.dumps(
                state["story_brief"].model_dump() if hasattr(state["story_brief"], "model_dump") 
                else state["story_brief"]
            )
            project.outline_json = json.dumps([
                ch.model_dump() if hasattr(ch, "model_dump") else ch 
                for ch in state["outline"]
            ])
            project.total_chapters = len(state["outline"])
            session.commit()
    finally:
        session.close()
    
    update_progress(project_id, "Architect", f"Outline complete! {len(state['outline'])} chapters planned")
    return result


async def setup_chapter_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Setup node: Load next chapter outline and reset retry counter."""

    current_index = state.get("current_chapter_index", 0)
    outline = state.get("outline", [])

    logger.info(f"📋 [SETUP] Received state keys: {list(state.keys())}")

    if current_index >= len(outline):
        return state

    chapter_outline = outline[current_index]

    logger.info(
        f"📄 Setting up chapter {current_index + 1}: "
        f"{chapter_outline.title if hasattr(chapter_outline, 'title') else chapter_outline.get('title')}"
    )

    # Reset chapter-specific state
    state["current_chapter_outline"] = chapter_outline
    state["retry_count"] = 0
    state["current_draft"] = None
    state["critic_score"] = None
    state["critic_feedback"] = None

    # Create chapter record in DB
    session = get_session()
    chapter_id = None

    try:
        chapter = Chapter(
            project_id=state["project_id"],
            chapter_number=current_index + 1,
            title=chapter_outline.title if hasattr(chapter_outline, "title") else chapter_outline.get("title"),
            outline_json=chapter_outline.model_dump_json() if hasattr(chapter_outline, "model_dump_json")
                         else str(chapter_outline),
            status=ChapterStatus.PENDING
        )
        session.add(chapter)
        session.commit()
        session.refresh(chapter)  # Load ID from DB

        chapter_id = chapter.id
        logger.info(f"✅ Created chapter record with ID: {chapter_id}")

    except Exception as e:
        logger.error(f"❌ Failed to create chapter: {e}")
        session.rollback()
        raise
    finally:
        session.close()

    # Verify chapter_id exists
    if not chapter_id:
        raise ValueError("❌ CRITICAL: Chapter ID is None after database insert!")

    # Store in state
    state["current_chapter_id"] = chapter_id
    logger.info(f"✅ Stored chapter_id in state: {state['current_chapter_id']}")

    # CRITICAL: Verify state before returning
    if state.get("current_chapter_id") != chapter_id:
        raise ValueError(f"❌ CRITICAL: State corruption! Expected {chapter_id}, got {state.get('current_chapter_id')}")

    logger.info(f"📤 [SETUP] Returning state with keys: {list(state.keys())}")
    logger.info(f"📤 [SETUP] current_chapter_id={state.get('current_chapter_id')}")

    return state


# --- Solution 2: Cross-Chapter Validation (Continuity Check Node) ---
async def continuity_check_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Pre-flight check: Ensure next chapter starts where last one ended.
    """
    current_index = state.get("current_chapter_index", 0)

    # Skip for first chapter
    if current_index == 0:
        return state

    # Get last chapter's ending state
    story_bible = state.get("story_bible")
    current_state = None
    if isinstance(story_bible, dict):
        current_state = story_bible.get("current_state", {})
    elif story_bible and hasattr(story_bible, "current_state"):
        current_state = story_bible.current_state if hasattr(story_bible, "current_state") else {}
    else:
        current_state = {}

    # Get next chapter's outline
    outline = state.get("outline", [])
    next_chapter = outline[current_index] if current_index < len(outline) else {}

    # Try to extract 'setting' from outline entry, otherwise fallback to title or empty string.
    outline_setting = (
        next_chapter.get("setting", "")
        if isinstance(next_chapter, dict)
        else getattr(next_chapter, "setting", "")
    )
    actual_location = current_state.get("exact_location", "")

    logger.info(f"🔍 Continuity Check:")
    logger.info(f"  Last chapter ended at: {actual_location}")
    logger.info(f"  Next chapter outline says: {outline_setting}")

    # ✅ Add continuity constraint to state (for enhanced prompt in writer node)
    state["continuity_constraints"] = {
        "must_start_at": actual_location,
        "current_time": current_state.get("time_of_day"),
        "character_positions": current_state.get("character_positions", {}),
        "key_items": current_state.get("key_items", {})
    }

    logger.info(f"✅ Continuity constraints added to state")

    return state


async def writer_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Writer agent node"""

    project_id = state.get("project_id")
    current_index = state.get("current_chapter_index", 0)
    total_chapters = len(state.get("outline", []))

    update_progress(
        project_id,
        "Writer",
        f"Writing chapter {current_index + 1}/{total_chapters}..."
    )

    logger.info(f"📥 [WRITER] Received state keys: {list(state.keys())}")
    logger.info(f"📥 [WRITER] current_chapter_id={state.get('current_chapter_id')}")

    chapter_num = state.get("current_chapter_index", 0) + 1
    retry = state.get("retry_count", 0)
    chapter_id = state.get("current_chapter_id")

    # CRITICAL: Fail fast if no chapter_id
    if not chapter_id:
        error_msg = f"❌ CRITICAL: Writer received NULL chapter_id! State keys: {list(state.keys())}"
        logger.error(error_msg)
        raise ValueError(error_msg)

    if retry > 0:
        logger.info(f"✍️ Writer: Revising chapter {chapter_num} (attempt {retry + 1}) [ID: {chapter_id}]")
    else:
        logger.info(f"✍️ Writer: Drafting chapter {chapter_num} [ID: {chapter_id}]")

    # --- ENHANCEMENT ---
    # If the state has continuity_constraints (from continuity_check_node), keep them (for prompt inclusion).
    # Otherwise, for chapter 1, don't provide them (the writer prompt will ignore).
    # Call writer agent with state as-is (constraints included).
    # -------------------

    result = await writer_agent.run(state)

    # Update state with result
    state.update(result)

    # Save to database
    session = get_session()
    try:
        chapter = session.query(Chapter).filter_by(id=chapter_id).first()
        if chapter:
            draft_content = state.get("current_draft")
            if not draft_content:
                raise ValueError(f"❌ CRITICAL: Writer produced no content for chapter {chapter_id}")

            chapter.draft_content = draft_content
            chapter.word_count = len(draft_content.split())
            chapter.retry_count = state.get("retry_count", 0)
            chapter.status = ChapterStatus.DRAFTING
            session.commit()
            logger.info(f"✅ Saved draft for chapter {chapter_id} ({chapter.word_count} words)")
        else:
            raise ValueError(f"❌ CRITICAL: Chapter {chapter_id} not found in database!")
    except Exception as e:
        logger.error(f"❌ Failed to save chapter {chapter_id}: {e}")
        session.rollback()
        raise
    finally:
        session.close()

    update_progress(
        project_id,
        "Writer",
        f"Chapter {current_index + 1} drafted ({len(state['current_draft'].split())} words)"
    )

    logger.info(f"📤 [WRITER] Returning state with keys: {list(state.keys())}")
    return state


async def critic_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Critic agent node"""

    project_id = state.get("project_id")
    current_index = state.get("current_chapter_index", 0)

    update_progress(project_id, "Critic", f"Reviewing chapter {current_index + 1}...")

    logger.info(f"📥 [CRITIC] Received state keys: {list(state.keys())}")
    logger.info(f"📥 [CRITIC] current_chapter_id={state.get('current_chapter_id')}")

    chapter_num = state.get("current_chapter_index", 0) + 1
    chapter_id = state.get("current_chapter_id")

    # CRITICAL: Fail fast if no chapter_id
    if not chapter_id:
        error_msg = f"❌ CRITICAL: Critic received NULL chapter_id!"
        logger.error(error_msg)
        raise ValueError(error_msg)

    logger.info(f"🔍 Critic: Reviewing chapter {chapter_num} [ID: {chapter_id}]")

    # Call critic agent - prompt will now include continuity scoring and will add a
    # continuity_errors field to the result JSON as instructed in the new prompt template.
    result = await critic_agent.run(state)

    # Update state with result
    state.update(result)

    # Save to database
    session = get_session()
    try:
        chapter = session.query(Chapter).filter_by(id=chapter_id).first()
        if chapter:
            chapter.critic_score = state.get("critic_score")
            chapter.critic_feedback = state.get("critic_feedback")
            # Optionally, store continuity_errors if present for analytics/debugging
            if "continuity_errors" in state:
                chapter.continuity_errors = json.dumps(state["continuity_errors"])
            chapter.status = ChapterStatus.REVIEWING
            session.commit()
            logger.info(f"✅ Updated critic score for chapter {chapter_id}: {chapter.critic_score}/10")
            if "continuity_errors" in state and state["continuity_errors"]:
                logger.warning(f"🛑 Continuity errors for chapter {chapter_id}: {state['continuity_errors']}")
        else:
            raise ValueError(f"❌ CRITICAL: Chapter {chapter_id} not found!")
    except Exception as e:
        logger.error(f"❌ Failed to update chapter {chapter_id}: {e}")
        session.rollback()
        raise
    finally:
        session.close()

    score = state.get("critic_score", 0)
    update_progress(
        project_id,
        "Critic",
        f"Chapter {current_index + 1} scored {score}/10"
    )

    logger.info(f"📤 [CRITIC] Returning state with keys: {list(state.keys())}")
    return state


async def continuity_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Continuity agent node"""

    project_id = state.get("project_id")
    current_index = state.get("current_chapter_index", 0)

    update_progress(project_id, "Continuity", f"Updating story bible after chapter {current_index + 1}...")

    logger.info(f"📥 [CONTINUITY] Received state keys: {list(state.keys())}")
    logger.info(f"📥 [CONTINUITY] current_chapter_id={state.get('current_chapter_id')}")

    chapter_num = state.get("current_chapter_index", 0) + 1
    chapter_id = state.get("current_chapter_id")

    # CRITICAL: Fail fast if no chapter_id
    if not chapter_id:
        error_msg = f"❌ CRITICAL: Continuity received NULL chapter_id!"
        logger.error(error_msg)
        raise ValueError(error_msg)

    logger.info(f"📚 Continuity: Updating memory for chapter {chapter_num} [ID: {chapter_id}]")

    # Call continuity agent, which now updates bible with current_state (spatial/timeline)
    # The result now should contain a story_bible (potentially with .current_state, or equivalent structure)
    result = await continuity_agent.run(state)

    # Update state with result (expecting story_bible with 'current_state')
    state.update(result)

    # Mark chapter as APPROVED in database
    session = get_session()
    try:
        chapter = session.query(Chapter).filter_by(id=chapter_id).first()
        if chapter:
            draft_content = state.get("current_draft")
            if not draft_content:
                raise ValueError(f"❌ CRITICAL: No content to approve for chapter {chapter_id}")

            chapter.final_content = draft_content
            chapter.status = ChapterStatus.APPROVED
            chapter.critic_score = state.get("critic_score")
            chapter.critic_feedback = state.get("critic_feedback")
            chapter.word_count = len(draft_content.split())
            session.commit()
            logger.success(f"✅ Chapter {chapter_num} marked as APPROVED [ID: {chapter_id}]")
        else:
            raise ValueError(f"❌ CRITICAL: Chapter {chapter_id} not found!")
    except Exception as e:
        logger.error(f"❌ Failed to approve chapter {chapter_id}: {e}")
        session.rollback()
        raise
    finally:
        session.close()

    # Update project's completed chapters count and story bible, including new current_state field.
    try:
        session = get_session()
        project = session.query(Project).filter_by(id=state["project_id"]).first()
        if project:
            approved_count = session.query(Chapter)\
                .filter_by(project_id=state["project_id"], status=ChapterStatus.APPROVED)\
                .count()
            project.completed_chapters = approved_count
            # Save updated bible, including current_state (spatial/timeline, etc)
            project.bible_json = json.dumps(
                state.get("story_bible").model_dump() if hasattr(state.get("story_bible"), "model_dump") 
                else state.get("story_bible"),
                default=str
            )
            session.commit()
            logger.info(f"📊 Project progress: {approved_count} chapters approved")
        session.close()
    except Exception as e:
        logger.error(f"Failed to update project: {e}")

    # Increment chapter index for next iteration
    state["current_chapter_index"] = state.get("current_chapter_index", 0) + 1

    update_progress(
        project_id,
        "Continuity",
        f"Chapter {current_index + 1} complete! Moving to next..."
    )

    logger.info(f"📤 [CONTINUITY] Returning state with keys: {list(state.keys())}")
    logger.info(f"📤 [CONTINUITY] Moving to chapter {state['current_chapter_index'] + 1}")

    return state


async def compiler_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """Compiler agent node"""
    project_id = state.get("project_id")

    update_progress(project_id, "Compiler", "Compiling final book...")

    logger.info("📖 Compiler: Assembling final book...")
    
    result = await compiler_agent.run(state)
    
    # Update project status
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=state["project_id"]).first()
        if project:
            from app.core.database import ProjectStatus
            project.status = ProjectStatus.COMPLETED
            session.commit()
    finally:
        session.close()

    update_progress(project_id, "Completed", "Book finished!")

    return result
