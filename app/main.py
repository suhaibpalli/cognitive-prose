"""
FastAPI application entry point.
"""
from fastapi import FastAPI, Request, Form, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pathlib import Path
from loguru import logger
import sys
from datetime import datetime
import json  # 🔴 Ensure json import is global for new endpoint
from typing import Optional  # ✅ Required for conversation POST fix

from app.config import settings
from app.core.database import init_db, get_session, Project, Chapter
from app.core.quota_guard import quota_guard
from app.schemas.project import ProjectCreate, ProjectType
from app.workflow.graph import story_graph
from app.core.database import ProjectStatus  # ✅ Add this if not already present

# Import status enums for chapter and project as needed
try:
    from app.core.database import ChapterStatus, ProjectStatus
except ImportError:
    ChapterStatus = None
    ProjectStatus = None

# Configure logging
logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    level=settings.log_level
)
logger.add(
    "logs/app.log",
    rotation="500 MB",
    retention="10 days",
    level="INFO"
)

# Initialize FastAPI
app = FastAPI(
    title=settings.app_name,
    debug=settings.debug
)

# Mount static files
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Setup Jinja2 templates
templates_dir = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

# Initialize database
init_db()
logger.success("✅ Database initialized")


@app.on_event("startup")
async def startup_event():
    """Run on application startup"""
    logger.info(f"🚀 Starting {settings.app_name}")
    logger.info(f"📁 Data directory: {settings.data_dir}")
    logger.info(f"🤖 Creative model: {settings.default_creative_model}")
    logger.info(f"🧠 Planning model: {settings.default_planning_model}")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Home page - list projects"""
    session = get_session()
    try:
        projects = session.query(Project).order_by(Project.created_at.desc()).all()
        return templates.TemplateResponse(
            "home.html",
            {
                "request": request,
                "projects": projects,
                "quota_stats": {
                    "groq": quota_guard.get_usage_stats("groq-llama-3.3-70b-versatile"),
                    "gemini": quota_guard.get_usage_stats("gemini-2.0-flash-exp")
                }
            }
        )
    finally:
        session.close()


@app.get("/create", response_class=HTMLResponse)
async def create_project_page(request: Request):
    """New project page"""
    return templates.TemplateResponse(
        "create_project.html",
        {"request": request}
    )


@app.post("/api/projects", response_class=JSONResponse)
async def create_project(
    project_type: str = Form(...),
    initial_prompt: str = Form(...),
):
    """Create new project and start director conversation"""
    from app.core.database import Project as DBProject
    from app.core.database import ProjectType as DBProjectType

    try:
        # Validate project type (from pydantic enum string -> DB enum)
        ptype_value = project_type if isinstance(project_type, str) else str(project_type)
        try:
            db_ptype = DBProjectType(ptype_value)
        except Exception:
            db_ptype = DBProjectType(ptype_value.lower())

        session = get_session()
        try:
            project = DBProject(
                title="Untitled Project",
                project_type=db_ptype,
                status="drafting",
                brief_json=json.dumps({"initial_prompt": initial_prompt, "project_type": ptype_value}),
            )
            session.add(project)
            session.commit()
            session.refresh(project)
            project_id = project.id
        finally:
            session.close()

        # Create project filesystem directories (for chapters, bible, etc.)
        pdir = settings.projects_dir / str(project_id)
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "chapters").mkdir(exist_ok=True)
        # Save meta
        (pdir / "meta.json").write_text(
            json.dumps({"title": project.title, "project_type": ptype_value}), encoding="utf-8"
        )

        logger.info(f"📝 Created project {project_id} ({db_ptype})")

        return JSONResponse(
            {
                "success": True,
                "project_id": project_id,
                "redirect": f"/conversation/{project_id}",
            }
        )

    except Exception as e:
        logger.error(f"Failed to create project: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/conversation/{project_id}", response_class=HTMLResponse)
async def conversation_page(request: Request, project_id: int):
    """Director conversation page"""
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        return templates.TemplateResponse(
            "conversation.html",
            {
                "request": request,
                "project": project
            }
        )
    finally:
        session.close()


@app.post("/api/conversation/{project_id}/message")
async def send_message(
    project_id: int,
    message: Optional[str] = Form(None)
):
    """
    Send message to director agent and maintain conversation state.

    If message is None/empty, return initial greeting or current state.
    """
    try:
        session = get_session()
        try:
            # Load project
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            # Load brief JSON to get conversation state
            brief_data = json.loads(project.brief_json) if project.brief_json else {}

            # Initialize or load director state
            director_state = brief_data.get("director_state", {
                "messages": [],
                "turn_count": 0,
                "total_tokens": 0,
                "completed": False
            })

            # Check if already completed
            if director_state.get("completed"):
                return JSONResponse({
                    "assistant_message": "We're all set! Click 'Start Generation' to begin writing.",
                    "continue": False,
                    "brief_ready": True
                })

            project_type = project.project_type.value if hasattr(project.project_type, "value") else str(project.project_type)

        finally:
            session.close()
        
        # ✅ NEW: Handle initial page load (no message)
        if not message or message.strip() == "":
            # Return initial greeting or last assistant message
            if director_state["messages"]:
                # Return last assistant message, if available
                for msg in reversed(director_state["messages"]):
                    if msg["role"] == "assistant":
                        return JSONResponse({
                            "assistant_message": msg["content"],
                            "continue": not director_state.get("completed", False),
                            "brief_ready": director_state.get("completed", False)
                        })
            # First time - return greeting
            return JSONResponse({
                "assistant_message": "Hello! I'm your Creative Director. Tell me about your story idea - what genre, themes, or characters are you thinking about?",
                "continue": True,
                "brief_ready": False
            })
        
        # Call director agent
        from app.agents.director import CreativeDirectorAgent
        director = CreativeDirectorAgent()

        result = await director.continue_conversation(
            project_type=project_type,
            conversation_history=director_state["messages"],
            user_message=message,
            turn_count=director_state["turn_count"],
            total_tokens=director_state["total_tokens"]
        )

        # Update director state
        director_state["messages"] = result.get("conversation_history", director_state["messages"])
        director_state["turn_count"] += 1
        director_state["total_tokens"] += result.get("tokens_used", 0)
        director_state["completed"] = not result.get("continue", True)

        # Save updated state into project brief_json
        session = get_session()
        try:
            project = session.query(Project).filter_by(id=project_id).first()
            if project:
                brief_data["director_state"] = director_state

                # If brief generated, save it
                if result.get("brief"):
                    # If brief is a pydantic model, export as dict
                    if hasattr(result["brief"], "model_dump"):
                        brief_data["brief"] = result["brief"].model_dump()
                    else:
                        brief_data["brief"] = result["brief"]

                project.brief_json = json.dumps(brief_data)
                session.commit()
        finally:
            session.close()

        return JSONResponse({
            "assistant_message": result.get("assistant_message", "..."),
            "continue": result.get("continue", True),
            "brief_ready": director_state["completed"]
        })

    except Exception as e:
        logger.error(f"Conversation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/projects/{project_id}/generate")
async def start_generation(project_id: int):
    """
    Start the full generation workflow.
    Smart resume: if chapters exist, skip to compilation.
    ✅ FIXED: Loads conversation brief properly
    """
    try:
        session = get_session()
        try:
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            # ✅ CHECK FOR EXISTING CHAPTERS
            existing_chapters = session.query(Chapter)\
                .filter_by(project_id=project_id)\
                .filter(
                    (Chapter.final_content.isnot(None)) |
                    (Chapter.draft_content.isnot(None))
                )\
                .count()

            # ✅ EXTRACT DATA BEFORE CLOSING SESSION
            project_type_value = project.project_type.value
            brief_json = project.brief_json

        finally:
            session.close()

        # ✅ SMART RESUME: If chapters exist, just compile
        if existing_chapters > 0:
            logger.info(
                f"🔄 Found {existing_chapters} existing chapters. "
                f"Skipping generation, compiling directly."
            )
            # Call compile endpoint directly
            return await compile_existing_book(project_id)

        # ✅ NO CHAPTERS: Run full generation
        logger.info(f"🚀 No existing chapters. Starting full generation...")

        # Update status to generating
        session = get_session()
        try:
            project = session.query(Project).filter_by(id=project_id).first()
            if project:
                project.status = ProjectStatus.GENERATING
                session.commit()
        finally:
            session.close()

        # ✅ FIX: Load brief from conversation
        brief_data = json.loads(brief_json) if brief_json else {}
        story_brief = brief_data.get("brief")  # ← Extract conversation brief!
        director_state = brief_data.get("director_state", {})
        initial_prompt = brief_data.get("initial_prompt", "Generate a story")

        # ✅ Initialize state with conversation brief
        initial_state = {
            "project_id": project_id,
            "project_type": project_type_value,
            "initial_prompt": initial_prompt,
            "director_state": director_state,
            "story_brief": story_brief if story_brief else None,  # ← Pass the brief!
            "story_bible": None,
            "outline": None,
            "current_chapter_index": 0,
            "retry_count": 0,
            "warnings": [],
            "errors": [],
            "total_tokens_used": 0,
            "chapter_summaries": [],
            "previous_chapter_summary": "",
            "user_approved": True
        }

        # Run graph
        config = {
            "recursion_limit": settings.recursion_limit,
            "configurable": {"thread_id": f"project-{project_id}"}
        }

        logger.info(f"🚀 Starting generation for project {project_id}")

        result = await story_graph.ainvoke(initial_state, config)

        return JSONResponse({
            "success": True,
            "book_path": result.get("book_path"),
            "warnings": result.get("warnings", [])
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ✅ New endpoint: Compile book from existing chapters (SKIP LLM, just assemble)
@app.post("/api/projects/{project_id}/compile")
async def compile_existing_book(project_id: int):
    """
    Compile book from existing chapters in database.
    Use this when chapters already exist and you just need the final book.
    """
    try:
        session = get_session()
        try:
            # Check project exists
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
            
            # Check for chapters
            chapters = session.query(Chapter)\
                .filter_by(project_id=project_id)\
                .order_by(Chapter.chapter_number)\
                .all()
            
            if not chapters:
                raise HTTPException(
                    status_code=400, 
                    detail="No chapters found. Please run generation first."
                )
            
            # Detect status enums/strings
            approved_count = 0
            for ch in chapters:
                ch_status = ch.status.name if hasattr(ch.status, "name") else str(ch.status)
                if ChapterStatus and hasattr(ChapterStatus, "APPROVED"):
                    # Comparison with enum
                    if ch.status == ChapterStatus.APPROVED:
                        approved_count += 1
                else:  # Classic string (e.g. 'approved')
                    if (isinstance(ch_status, str) and ch_status.lower() == "approved"):
                        approved_count += 1

            logger.info(
                f"📊 Found {len(chapters)} chapters, {approved_count} approved for project {project_id}"
            )
        finally:
            session.close()

        # Run compiler only (skip workflow)
        from app.agents.compiler import CompilerAgent
        compiler = CompilerAgent()

        logger.info(f"📖 Compiling book from existing chapters...")
        book_path = await compiler.compile_book(project_id)

        # Update project status
        session = get_session()
        try:
            project = session.query(Project).filter_by(id=project_id).first()
            if project and ProjectStatus:
                project.status = ProjectStatus.COMPLETED
                session.commit()
        finally:
            session.close()

        logger.success(f"✅ Book compiled successfully: {book_path}")

        return JSONResponse({
            "success": True,
            "message": "Book compiled from existing chapters",
            "book_path": book_path,
            "chapters_compiled": len(chapters),
            "chapters_approved": approved_count
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Compilation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/project/{project_id}", response_class=HTMLResponse)
async def project_detail(request: Request, project_id: int):
    """Project detail page with chapters"""
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        chapters = session.query(Chapter)\
            .filter_by(project_id=project_id)\
            .order_by(Chapter.chapter_number)\
            .all()
        
        return templates.TemplateResponse(
            "generation.html",
            {
                "request": request,
                "project": project,
                "chapters": chapters
            }
        )
    finally:
        session.close()


@app.get("/api/projects/{project_id}/download")
async def download_book(project_id: int):
    """Download compiled book"""
    book_path = settings.projects_dir / str(project_id) / "book.md"
    
    if not book_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")
    
    return FileResponse(
        path=book_path,
        filename=f"book_{project_id}.md",
        media_type="text/markdown"
    )


@app.get("/api/quota")
async def get_quota_stats():
    """Get current quota usage"""
    return JSONResponse({
        "groq": quota_guard.get_usage_stats("groq-llama-3.3-70b-versatile"),
        "gemini": quota_guard.get_usage_stats("gemini-2.0-flash-exp")
    })


@app.get("/api/projects/{project_id}/status")
async def project_status(project_id: int):
    """Get current project status with progress tracking"""
    session = get_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        return JSONResponse(
            {
                "project_id": project.id,
                "status": project.status.value if hasattr(project.status, "value") else str(project.status),
                "current_phase": project.current_phase if hasattr(project, "current_phase") else "Unknown",
                "progress_message": project.progress_message if hasattr(project, "progress_message") else "",
                "completed_chapters": project.completed_chapters,
                "total_chapters": project.total_chapters,
            }
        )
    finally:
        session.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug
    )
