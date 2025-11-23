"""
Quota guard for OpenRouter and Groq providers.
Dynamic quota management with 50% safety cap.
Tracks usage and enforces limits to prevent free/shared tier exhaustion.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional
from loguru import logger
from app.config import settings


class QuotaExceeded(Exception):
    """Raised when quota limit is reached"""
    pass


class QuotaGuard:
    """
    Enforces 50% utilization cap on provider free tiers (OpenRouter, Groq).
    Tracks usage locally and prevents over-usage (per day/minute).
    """
    # Fallback limits (used if dynamic query fails; conservative for OpenRouter/free)
    FALLBACK_LIMITS = {
        # GEMINI kept for legacy (no longer used by default!)
        "gemini-2.0-flash-exp": {"rpm": 15, "rpd": 200, "tpm": 1_000_000},
        "gemini-2.5-flash": {"rpm": 10, "rpd": 250, "tpm": 250_000},
        "groq-llama-3.3-70b-versatile": {"rpm": 30, "rpd": 1000, "tpm": 12_000},
        "groq-llama-3.1-8b-instant": {"rpm": 30, "rpd": 14_400, "tpm": 6_000},
        # --- OpenRouter public/free endpoints (use these if model ID matches below) ---
        "openrouter-meta-llama-llama-3.2-3b-instruct-free": {
            "rpm": 20, "rpd": 200, "tpm": 200_000
        },
        "openrouter-x-ai-grok-4.1-fast-free": {
            "rpm": 20, "rpd": 200, "tpm": 200_000
        },
        "openrouter-google-gemini-2.0-flash-exp-free": {
            "rpm": 10, "rpd": 100, "tpm": 100_000
        },
        # Canonical OpenRouter free names (slashes/hyphens transformed for tracking compatibility)
        "openrouter/meta-llama/llama-3.2-3b-instruct:free": {
            "rpm": 20, "rpd": 200, "tpm": 200_000
        },
        "openrouter/x-ai/grok-4.1-fast:free": {
            "rpm": 20, "rpd": 200, "tpm": 200_000
        },
        "openrouter/google/gemini-2.0-flash-exp:free": {
            "rpm": 10, "rpd": 100, "tpm": 100_000
        },
        # If you want more, add here.
    }

    def __init__(self, usage_file: Optional[Path] = None):
        self.usage_file = usage_file or settings.usage_logs_dir / "usage.json"
        self.limits_cache_file = settings.usage_logs_dir / "limits_cache.json"
        self.usage = self._load_usage()
        self.limits_cache = self._load_limits_cache()
        self._cleanup_old_data()

    def _load_usage(self) -> Dict:
        """Load usage log from disk"""
        if self.usage_file.exists():
            try:
                return json.loads(self.usage_file.read_text())
            except json.JSONDecodeError:
                logger.warning("Corrupted usage file, starting fresh")
                return {}
        return {}

    def _save_usage(self):
        """Save usage log to disk"""
        self.usage_file.parent.mkdir(parents=True, exist_ok=True)
        self.usage_file.write_text(json.dumps(self.usage, indent=2))

    def _load_limits_cache(self) -> Dict:
        """Load cached provider limits (unused now; fallback only)"""
        if self.limits_cache_file.exists():
            try:
                data = json.loads(self.limits_cache_file.read_text())
                # Cache valid for 24h
                updated_at = datetime.fromisoformat(data["updated_at"])
                if updated_at > datetime.now() - timedelta(days=1):
                    return data["limits"]
            except (json.JSONDecodeError, KeyError, ValueError):
                logger.warning("Invalid limits cache, will refresh")
        return {}

    def _get_limits(self, model_key: str) -> Dict:
        """
        Get rate limits for a model (OpenRouter/Groq/etc).
        Returns fallback values. Key normalize to both canonical and hyphen-only.
        """
        # Try canonical; then replace /: with -
        if model_key in self.limits_cache:
            return self.limits_cache[model_key]
        # Try direct
        if model_key in self.FALLBACK_LIMITS:
            return self.FALLBACK_LIMITS[model_key]
        # Try hyphenized
        alt_key = model_key.replace("/", "-").replace(":", "-")
        if alt_key in self.FALLBACK_LIMITS:
            return self.FALLBACK_LIMITS[alt_key]
        logger.warning(f"No limits defined for {model_key}, using conservative defaults")
        limits = {"rpm": 10, "rpd": 100, "tpm": 50_000}
        return limits

    def check_and_enforce(
        self,
        model_key: str,
        estimated_tokens: int = 1000
    ) -> bool:
        """
        Check if request is within quota and enforce 50% cap.
        Args:
            model_key: Model identifier (e.g., "openrouter/meta-llama/llama-3.2-3b-instruct:free")
            estimated_tokens: Estimated tokens for this request
        Returns:
            True if request allowed
        Raises:
            QuotaExceeded: If quota limit reached
        """
        today = datetime.now().strftime("%Y-%m-%d")
        current_minute = datetime.now().strftime("%Y-%m-%d %H:%M")
        # Get limits (model_key may contain / or - or : as separator)
        limits = self._get_limits(model_key)
        # Apply 50% safety cap (make sure at least 1)
        safe_rpd = max(int(limits["rpd"] * settings.quota_safety_multiplier), 1)
        safe_rpm = max(int(limits["rpm"] * settings.quota_safety_multiplier), 1)
        safe_tpm = max(int(limits["tpm"] * settings.quota_safety_multiplier), 1)
        # Initialize tracking
        if model_key not in self.usage:
            self.usage[model_key] = {"daily": {}, "minute": {}}
        # Check daily requests
        daily_requests = self.usage[model_key]["daily"].get(today, {}).get("requests", 0)
        if daily_requests >= safe_rpd:
            raise QuotaExceeded(
                f"🛑 {model_key} daily request limit reached ({daily_requests}/{safe_rpd}). "
                f"Real limit: {limits['rpd']} RPD. Wait until tomorrow."
            )
        # Check daily tokens
        daily_tokens = self.usage[model_key]["daily"].get(today, {}).get("tokens", 0)
        # Just for reference: tpm is usually minute, but for daily, scale up
        if daily_tokens + estimated_tokens > safe_tpm * 60:  # tokens per day (very safe)
            raise QuotaExceeded(
                f"🛑 {model_key} daily token limit approaching. "
                f"Used: {daily_tokens}, Estimated: {estimated_tokens}"
            )
        # Check per-minute requests
        minute_requests = self.usage[model_key]["minute"].get(current_minute, 0)
        if minute_requests >= safe_rpm:
            raise QuotaExceeded(
                f"⏱️ {model_key} rate limit (RPM) reached. Wait a minute."
            )
        # All checks passed - log tentative usage (may be revised after API call)
        self._log_request(model_key, today, current_minute, estimated_tokens)

        logger.debug(
            f"✅ Quota OK: {model_key} | "
            f"Daily: {daily_requests + 1}/{safe_rpd} | "
            f"Tokens: ~{daily_tokens + estimated_tokens}"
        )
        return True

    def _log_request(
        self,
        model_key: str,
        day: str,
        minute: str,
        tokens: int
    ):
        """Record request in usage log (add 1 request, add tokens guess)"""
        # Daily tracking
        if day not in self.usage[model_key]["daily"]:
            self.usage[model_key]["daily"][day] = {"requests": 0, "tokens": 0}
        self.usage[model_key]["daily"][day]["requests"] += 1
        self.usage[model_key]["daily"][day]["tokens"] += tokens
        # Per-minute tracking
        self.usage[model_key]["minute"][minute] = (
            self.usage[model_key]["minute"].get(minute, 0) + 1
        )
        # Save to disk
        self._save_usage()

    def log_actual_usage(
        self,
        model_key: str,
        actual_tokens: int
    ):
        """
        Update usage with actual token count from API response.
        Call this after getting API response to correct estimates.
        """
        today = datetime.now().strftime("%Y-%m-%d")
        if model_key in self.usage and today in self.usage[model_key]["daily"]:
            # Update with actual tokens
            self.usage[model_key]["daily"][today]["tokens"] = actual_tokens
            self._save_usage()
            logger.debug(f"📊 Updated actual usage: {model_key} = {actual_tokens} tokens")

    def _cleanup_old_data(self):
        """Remove usage logs older than 7 days (and per-minute logs older than 2 hours)"""
        cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        for model_key in list(self.usage.keys()):
            # Clean daily logs
            self.usage[model_key]["daily"] = {
                day: data
                for day, data in self.usage[model_key]["daily"].items()
                if day >= cutoff
            }
            # Clean minute logs (keep only last 2 hours)
            cutoff_minute = datetime.now() - timedelta(hours=2)
            self.usage[model_key]["minute"] = {
                minute: count
                for minute, count in self.usage[model_key]["minute"].items()
                if datetime.strptime(minute, "%Y-%m-%d %H:%M") >= cutoff_minute
            }
        self._save_usage()

    def get_usage_stats(self, model_key: str) -> Dict:
        """Get current usage statistics for a model"""
        today = datetime.now().strftime("%Y-%m-%d")
        limits = self._get_limits(model_key)
        safe_rpd = max(int(limits["rpd"] * settings.quota_safety_multiplier), 1)
        if model_key not in self.usage:
            return {
                "requests_used": 0,
                "requests_limit": safe_rpd,
                "tokens_used": 0,
                "percentage": 0.0
            }
        daily = self.usage[model_key]["daily"].get(today, {"requests": 0, "tokens": 0})
        return {
            "requests_used": daily["requests"],
            "requests_limit": safe_rpd,
            "tokens_used": daily["tokens"],
            "percentage": (daily["requests"] / safe_rpd * 100) if safe_rpd > 0 else 0
        }


# Global instance (singleton used project-wide)
quota_guard = QuotaGuard()
