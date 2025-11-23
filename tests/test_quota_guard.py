"""
Unit tests for QuotaGuard.
"""
import pytest
from pathlib import Path
import json
from datetime import datetime
from app.core.quota_guard import QuotaGuard, QuotaExceeded


@pytest.fixture
def temp_usage_file(tmp_path):
    """Create temporary usage file"""
    return tmp_path / "test_usage.json"


@pytest.fixture
def quota_guard(temp_usage_file):
    """Create QuotaGuard instance with test file"""
    return QuotaGuard(usage_file=temp_usage_file)


def test_initial_usage_allowed(quota_guard):
    """Test that first request is allowed"""
    result = quota_guard.check_and_enforce(
        "groq-llama-3.3-70b-versatile",
        estimated_tokens=1000
    )
    assert result is True


def test_quota_exceeded_after_limit(quota_guard):
    """Test that quota is enforced after reaching limit"""
    model_key = "gemini-2.0-flash-exp"
    
    # Simulate 100 requests (50% cap of 200)
    for _ in range(100):
        quota_guard.check_and_enforce(model_key, 100)
    
    # 101st request should fail
    with pytest.raises(QuotaExceeded):
        quota_guard.check_and_enforce(model_key, 100)


def test_usage_stats(quota_guard):
    """Test usage statistics retrieval"""
    model_key = "groq-llama-3.3-70b-versatile"
    
    # Make 5 requests
    for _ in range(5):
        quota_guard.check_and_enforce(model_key, 500)
    
    stats = quota_guard.get_usage_stats(model_key)
    
    assert stats["requests_used"] == 5
    assert stats["requests_limit"] == 500  # 50% of 1000
    assert stats["percentage"] == 1.0  # 5/500 * 100


def test_usage_persistence(temp_usage_file):
    """Test that usage persists across instances"""
    # First instance
    guard1 = QuotaGuard(usage_file=temp_usage_file)
    guard1.check_and_enforce("groq-llama-3.3-70b-versatile", 1000)
    
    # Second instance should load saved data
    guard2 = QuotaGuard(usage_file=temp_usage_file)
    stats = guard2.get_usage_stats("groq-llama-3.3-70b-versatile")
    
    assert stats["requests_used"] == 1


def test_cleanup_old_data(quota_guard):
    """Test that old usage data is cleaned up"""
    # Add old data manually
    old_date = "2024-01-01"
    today = datetime.now().strftime("%Y-%m-%d")
    
    quota_guard.usage = {
        "test-model": {
            "daily": {
                old_date: {"requests": 10, "tokens": 1000},
                today: {"requests": 5, "tokens": 500}
            },
            "minute": {}
        }
    }
    quota_guard._save_usage()
    
    # Cleanup
    quota_guard._cleanup_old_data()
    
    # Old data should be removed
    assert old_date not in quota_guard.usage["test-model"]["daily"]
    assert today in quota_guard.usage["test-model"]["daily"]
