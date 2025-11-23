"""
Unified LLM client with retry logic, token counting, and quota enforcement.
"""

import time
import os
from typing import Optional, Dict, Any, List
import tiktoken
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)
from loguru import logger

from app.config import settings
from app.core.quota_guard import quota_guard, QuotaExceeded

# Import LiteLLM (robust catch)
try:
    import litellm
    litellm.suppress_debug_info = True
    LITELLM_AVAILABLE = True
except ImportError:
    logger.warning("LiteLLM not available")
    LITELLM_AVAILABLE = False


class LLMClient:
    """
    Unified LLM client supporting OpenRouter-only setup.
    Handles quota checking, token counting, advanced retry, and model fallback.
    """

    def __init__(self):
        # Set API keys for LiteLLM
        if getattr(settings, 'groq_api_key', None):
            os.environ["GROQ_API_KEY"] = settings.groq_api_key
        if getattr(settings, 'gemini_api_key', None):
            os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
        if hasattr(settings, 'openrouter_api_key') and settings.openrouter_api_key:
            os.environ["OPENROUTER_API_KEY"] = settings.openrouter_api_key

        # Token encoder (for estimation)
        try:
            self.encoder = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            logger.warning(f"Failed to load tiktoken encoder: {e}")
            self.encoder = None

    def count_tokens(self, text: str) -> int:
        """
        Estimate token count using tiktoken.
        Note: This is an approximation - actual counts vary by provider.
        """
        if not self.encoder:
            # Rough estimate: 1 token ≈ 4 characters
            return len(text) // 4
        try:
            return len(self.encoder.encode(text))
        except Exception:
            return len(text) // 4

    @retry(
        stop=stop_after_attempt(5),  # More retries for OpenRouter rate limits
        wait=wait_exponential(multiplier=3, min=5, max=120),  # Longer waits between retries
        retry=retry_if_exception_type((Exception,)),
        reraise=True
    )
    async def call(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: Optional[int] = 4000,
        response_format: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Universal LLM call with automatic retry and quota enforcement for OpenRouter models.
        """
        start_time = time.time()

        # Estimate tokens
        prompt_text = " ".join([m.get("content", "") for m in messages])
        estimated_tokens = self.count_tokens(prompt_text)

        # Extract model key for quota tracking (slash/hyphen/colon normalization)
        model_key = model.replace("/", "-").replace(":", "-")

        try:
            # Quota check
            quota_guard.check_and_enforce(model_key, estimated_tokens)

            if not LITELLM_AVAILABLE:
                raise Exception("LiteLLM not installed. Run: pip install litellm")

            # Make API call via LiteLLM
            logger.debug(f"Calling {model} with {len(messages)} messages")

            response = await litellm.acompletion(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                timeout=60  # Add timeout for OpenRouter
            )

            # Extract response data
            content = response.choices[0].message.content
            usage = response.usage

            # Log actual usage
            actual_tokens = usage.prompt_tokens + usage.completion_tokens
            quota_guard.log_actual_usage(model_key, actual_tokens)

            elapsed = time.time() - start_time

            logger.info(
                f"✅ LLM call successful | Model: {model} | "
                f"Tokens: {actual_tokens} | Time: {elapsed:.2f}s"
            )

            return {
                "content": content,
                "usage": {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": actual_tokens
                },
                "model": model,
                "execution_time": elapsed
            }

        except QuotaExceeded as e:
            logger.error(f"❌ Quota exceeded: {e}")
            raise

        except Exception as e:
            error_msg = str(e).lower()
            # Recognize rate limit and quota errors for smarter wait/retry
            if "rate" in error_msg or "429" in error_msg or "quota" in error_msg:
                logger.warning(f"⏱️ Rate limit hit on {model}. Waiting before retry...")
                raise
            logger.error(f"❌ LLM call failed for {model}: {e}")
            raise

    async def call_with_auto_fallback(
        self,
        messages: List[Dict[str, str]],
        model: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Call with automatic fallback to alternative OpenRouter free models.
        """
        # Define robust and reliable fallback chain for OpenRouter
        fallback_models = {
            "openrouter/google/gemini-2.0-flash-exp:free": [
                "openrouter/meta-llama/llama-3.2-3b-instruct:free",
                "openrouter/nousresearch/hermes-3-llama-3.1-405b:free"
            ],
            "openrouter/x-ai/grok-4.1-fast:free": [
                "openrouter/meta-llama/llama-3.2-3b-instruct:free"
            ]
            # Add additional chains as needed
        }

        try:
            return await self.call(messages, model, **kwargs)
        except Exception as e:
            fallbacks = fallback_models.get(model, [])
            for fallback in fallbacks:
                try:
                    logger.warning(f"⚠️ Trying fallback: {fallback}")
                    return await self.call(messages, fallback, **kwargs)
                except Exception:
                    continue
            raise Exception(f"All models failed including fallbacks: {e}")

    async def call_with_fallback(
        self,
        messages: List[Dict[str, str]],
        primary_model: str,
        fallback_model: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Try primary model, fall back to secondary if quota exceeded or fails.
        """
        try:
            return await self.call(messages, primary_model, **kwargs)
        except QuotaExceeded:
            logger.warning(f"⚠️ {primary_model} quota exceeded, trying {fallback_model}")
            return await self.call(messages, fallback_model, **kwargs)
        except Exception as e:
            logger.warning(f"⚠️ {primary_model} failed ({e}), trying {fallback_model}")
            return await self.call(messages, fallback_model, **kwargs)


# Global client instance
llm_client = LLMClient()
