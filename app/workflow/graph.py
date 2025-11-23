"""
Main LangGraph workflow definition, with enhanced continuity tracking, critic, and writer node integration.
"""
from typing import Dict, Any
from loguru import logger

# Try to import langgraph; if not present provide a stub so the app can still import.
try:
    from langgraph.graph import StateGraph, END
    from langgraph.checkpoint.memory import MemorySaver
    LANGGRAPH_AVAILABLE = True
except Exception as e:
    logger.warning(f"langgraph not available: {e}")
    LANGGRAPH_AVAILABLE = False
    StateGraph = None
    END = None
    MemorySaver = None

from app.schemas.state import StoryState
from app.workflow.nodes import (
    director_node,
    architect_node,
    setup_chapter_node,
    writer_node,
    critic_node,
    continuity_node,
    compiler_node,
    # --- For continuity: add future editor/continuity nodes as needed
)
from app.workflow.conditions import (
    should_rewrite_chapter,
    should_continue_chapters
)

def create_story_graph() -> "StateGraph":
    if not LANGGRAPH_AVAILABLE:
        class StubGraph:
            def compile(self, *args, **kwargs):
                raise RuntimeError(
                    "langgraph is not installed in this environment. "
                    "Install it (e.g. pip install langgraph) to enable story workflow."
                )
        return StubGraph()

    """
    Create the complete story generation workflow.
    
    NOW WITH: 
    - Enhanced continuity info propagated throughout the process.
    - Critic and writer use continuity_constraints.
    - Structured continuity check after each chapter.
    
    Graph structure:
    START → Director → Architect → Setup → Writer → Critic (rewrite loop) → Continuity → (loop) → Compiler → END
    
    """
    
    # Create graph
    workflow = StateGraph(StoryState)
    
    # Add nodes
    workflow.add_node("director", director_node)
    workflow.add_node("architect", architect_node)
    workflow.add_node("setup_chapter", setup_chapter_node)
    workflow.add_node("writer", writer_node)    # Will receive continuity_constraints in state
    workflow.add_node("critic", critic_node)    # Will receive continuity_constraints in state
    workflow.add_node("continuity", continuity_node)
    workflow.add_node("compiler", compiler_node)
    
    # Define edges
    workflow.set_entry_point("director")
    
    # Director → Architect (after brief is ready)
    workflow.add_edge("director", "architect")
    
    # Architect → Setup first chapter
    workflow.add_edge("architect", "setup_chapter")
    
    # Setup → Writer
    workflow.add_edge("setup_chapter", "writer")
    
    # Writer → Critic
    workflow.add_edge("writer", "critic")
    
    # Critic → Conditional (rewrite or continue based on continuity-aware review)
    workflow.add_conditional_edges(
        "critic",
        should_rewrite_chapter,
        {
            "writer": "writer",        # Needs rewrite
            "continuity": "continuity"  # Approved, send to continuity node
        }
    )
    
    # Continuity node tracks structured location/timeline & updates state before next loop
    workflow.add_conditional_edges(
        "continuity",
        should_continue_chapters,
        {
            "writer": "setup_chapter",    # Prepare new chapter with updated continuity in state
            "compiler": "compiler"        # Final: compile
        }
    )
    
    # Compiler → END
    workflow.add_edge("compiler", END)
    
    return workflow


def compile_graph(use_checkpointer: bool = True):
    """
    Compile the graph with optional checkpointing.
    """
    workflow = create_story_graph()
    if not LANGGRAPH_AVAILABLE:
        return workflow

    if use_checkpointer:
        # Use memory checkpointer for MVP; can swap for SQLite in production
        memory = MemorySaver()
        return workflow.compile(checkpointer=memory)
    else:
        return workflow.compile()

# Global compiled graph
story_graph = compile_graph(use_checkpointer=True)
