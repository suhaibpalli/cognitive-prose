"""
Base agent class with common functionality.
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any, Optional, List
from jinja2 import Environment, FileSystemLoader
from loguru import logger

from app.config import settings
from app.core.llm_client import llm_client
from app.core.database import get_session, AgentLog

class BaseAgent(ABC):
    """
    Base class for all agents.
    Provides common utilities: prompt loading, LLM calls, logging.
    """

    def __init__(
        self,
        name: str,
        model: str,
        temperature: float = 0.7
    ):
        self.name = name
        self.model = model
        self.temperature = temperature

        # Setup Jinja2 for prompt templates
        self.jinja_env = Environment(
            loader=FileSystemLoader(settings.prompts_dir),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True
        )

    def load_prompt_template(
        self,
        project_type: str,
        template_name: str
    ) -> str:
        """
        Load Jinja2 template from prompts/{project_type}/{template_name}.j2
        """
        template_path = f"{project_type}/{template_name}.j2"
        try:
            template = self.jinja_env.get_template(template_path)
            return template
        except Exception as e:
            logger.error(f"Failed to load template {template_path}: {e}")
            raise

    def render_prompt(
        self,
        project_type: str,
        template_name: str,
        **kwargs
    ) -> str:
        """
        Render a prompt template with variables.
        """
        template = self.load_prompt_template(project_type, template_name)
        return template.render(**kwargs)

    async def call_llm(
        self,
        messages: List[Dict[str, str]],
        max_tokens: Optional[int] = None,
        response_format: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Make LLM call with this agent's model and automatic fallback.
        """
        return await llm_client.call_with_auto_fallback(
            messages=messages,
            model=self.model,
            temperature=self.temperature,
            max_tokens=max_tokens,
            response_format=response_format
        )

    def log_execution(
        self,
        project_id: int,
        phase: str,
        usage: Dict[str, int],
        execution_time: float,
        chapter_id: Optional[int] = None,
        input_excerpt: Optional[str] = None,
        output_excerpt: Optional[str] = None,
        error: Optional[str] = None
    ):
        """
        Log agent execution to database.
        """
        session = get_session()
        try:
            log = AgentLog(
                project_id=project_id,
                chapter_id=chapter_id,
                agent_name=self.name,
                phase=phase,
                model_used=self.model,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                total_tokens=usage.get("total_tokens", 0),
                execution_time_ms=int(execution_time * 1000),
                input_excerpt=input_excerpt[:500] if input_excerpt else None,
                output_excerpt=output_excerpt[:500] if output_excerpt else None,
                error_message=error
            )
            session.add(log)
            session.commit()
        except Exception as e:
            logger.error(f"Failed to log agent execution: {e}")
            session.rollback()
        finally:
            session.close()

    @abstractmethod
    async def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main agent logic. Must be implemented by subclasses.
        Returns updated state dict.
        """
        pass
