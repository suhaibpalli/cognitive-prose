#!/bin/bash
# Run development server

source venv/bin/activate

echo "🚀 Starting Cognitive Prose Engine (Development Mode)"
echo "📍 http://localhost:8000"
echo ""

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
