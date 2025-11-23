"""
Main LangGraph workflow definition.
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
    compiler_node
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
    
    Graph structure:
    START → Director → Architect → [Chapter Loop] → Compiler → END
    
    Chapter Loop:
    Setup → Writer → Critic → (rewrite if needed) → Continuity → (next chapter)
    """
    
    # Create graph
    workflow = StateGraph(StoryState)
    
    # Add nodes
    workflow.add_node("director", director_node)
    workflow.add_node("architect", architect_node)
    workflow.add_node("setup_chapter", setup_chapter_node)
    workflow.add_node("writer", writer_node)
    workflow.add_node("critic", critic_node)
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
    
    # Critic → Conditional (rewrite or continue)
    workflow.add_conditional_edges(
        "critic",
        should_rewrite_chapter,
        {
            "writer": "writer",        # Needs rewrite
            "continuity": "continuity"  # Approved
        }
    )
    
    # ✅ Continuity → Conditional (next chapter or compile)
    workflow.add_conditional_edges(
        "continuity",
        should_continue_chapters,
        {
            "writer": "setup_chapter",  # FIXED: Map 'writer' return to actual node
            "compiler": "compiler"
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
    # If we returned a stub (no langgraph), just return it
    if not LANGGRAPH_AVAILABLE:
        return workflow

    if use_checkpointer:
        # Use memory checkpointer for MVP
        # In production, use SQLite checkpointer
        memory = MemorySaver()
        return workflow.compile(checkpointer=memory)
    else:
        return workflow.compile()


# Global compiled graph
story_graph = compile_graph(use_checkpointer=True)
