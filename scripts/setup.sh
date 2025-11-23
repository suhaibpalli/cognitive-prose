#!/bin/bash
# Setup script for Cognitive Prose Engine

echo "🧠 Setting up Cognitive Prose Engine..."

# Check Python version
python_version=$(python --version 2>&1 | awk '{print $2}')
required_version="3.10"

if [ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" != "$required_version" ]; then
    echo "❌ Python 3.10+ required. You have $python_version"
    exit 1
fi

echo "✅ Python version OK: $python_version"

# Create virtual environment
echo "📦 Creating virtual environment..."
python -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
echo "⬆️ Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements.txt

# Create directories
echo "📁 Creating directories..."
mkdir -p data/{projects,usage_logs}
mkdir -p logs

# Copy env template
if [ ! -f .env ]; then
    echo "📝 Creating .env file..."
    cp .env.example .env
    echo "⚠️ IMPORTANT: Edit .env and add your API keys!"
else
    echo "✅ .env already exists"
fi

# Initialize database
echo "🗄️ Initializing database..."
python -c "from app.core.database import init_db; init_db()"

echo ""
echo "✅ Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit .env and add your API keys:"
echo "   - GROQ_API_KEY=your_key_here"
echo "   - GEMINI_API_KEY=your_key_here"
echo ""
echo "2. Run the application:"
echo "   python app/main.py"
echo ""
echo "3. Open http://localhost:8000"
