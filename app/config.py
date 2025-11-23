"""
Application configuration with compatibility for both pydantic-settings (modern)
and classic pydantic.BaseSettings (fallback).
Loads from environment variables and .env file.
"""
from pathlib import Path
from typing import Literal, Optional

# Attempt to import pydantic-settings (modern), else fallback to pydantic.BaseSettings (classic).
try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    PYDANTIC_SETTINGS_AVAILABLE = True
except Exception:
    from pydantic import BaseSettings
    SettingsConfigDict = None
    PYDANTIC_SETTINGS_AVAILABLE = False

if PYDANTIC_SETTINGS_AVAILABLE:
    class Settings(BaseSettings):
        """Application settings with validation (pydantic-settings API)"""

        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            case_sensitive=False
        )

        # API Keys
        groq_api_key: str = ""
        gemini_api_key: Optional[str] = None  # ✅ Make optional
        openrouter_api_key: str  # ✅ Make required

        # Application
        app_name: str = "Cognitive Prose Engine"
        debug: bool = False
        log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

        # Database
        database_url: str = "sqlite:///./data/cognitive_prose.db"

        # Quota Management
        quota_safety_multiplier: float = 0.5

        # Models
        default_creative_model: str = "groq/llama-3.3-70b-versatile"
        default_planning_model: str = "openrouter/meta-llama/llama-3.2-3b-instruct:free"
        default_critic_model: str = "openrouter/meta-llama/llama-3.2-3b-instruct:free"

        # Generation Settings
        max_director_turns: int = 5
        max_director_tokens: int = 8000
        max_critic_retries: int = 2
        min_quality_score: float = 6.0
        recursion_limit: int = 15

        # Paths
        @property
        def base_dir(self) -> Path:
            return Path(__file__).parent.parent

        @property
        def data_dir(self) -> Path:
            return self.base_dir / "data"

        @property
        def projects_dir(self) -> Path:
            return self.data_dir / "projects"

        @property
        def usage_logs_dir(self) -> Path:
            return self.data_dir / "usage_logs"

        @property
        def prompts_dir(self) -> Path:
            return self.base_dir / "app" / "prompts"

        def ensure_directories(self):
            """Create necessary directories"""
            self.data_dir.mkdir(exist_ok=True)
            self.projects_dir.mkdir(exist_ok=True)
            self.usage_logs_dir.mkdir(exist_ok=True)

else:
    class Settings(BaseSettings):
        """Fallback settings using classic pydantic BaseSettings API"""

        groq_api_key: str = ""
        gemini_api_key: Optional[str] = None  # ✅ Make optional
        openrouter_api_key: str  # ✅ Make required

        app_name: str = "Cognitive Prose Engine"
        debug: bool = False
        log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

        database_url: str = "sqlite:///./data/cognitive_prose.db"

        quota_safety_multiplier: float = 0.5

        default_creative_model: str = "groq/llama-3.3-70b-versatile"
        default_planning_model: str = "openrouter/meta-llama/llama-3.2-3b-instruct:free"
        default_critic_model: str = "openrouter/meta-llama/llama-3.2-3b-instruct:free"

        max_director_turns: int = 5
        max_director_tokens: int = 8000
        max_critic_retries: int = 2
        min_quality_score: float = 6.0
        recursion_limit: int = 15

        class Config:
            env_file = ".env"
            env_file_encoding = "utf-8"
            case_sensitive = False

        @property
        def base_dir(self) -> Path:
            return Path(__file__).parent.parent

        @property
        def data_dir(self) -> Path:
            return self.base_dir / "data"

        @property
        def projects_dir(self) -> Path:
            return self.data_dir / "projects"

        @property
        def usage_logs_dir(self) -> Path:
            return self.data_dir / "usage_logs"

        @property
        def prompts_dir(self) -> Path:
            return self.base_dir / "app" / "prompts"

        def ensure_directories(self):
            """Create necessary directories"""
            self.data_dir.mkdir(exist_ok=True)
            self.projects_dir.mkdir(exist_ok=True)
            self.usage_logs_dir.mkdir(exist_ok=True)

# Global settings instance
settings = Settings()
settings.ensure_directories()
