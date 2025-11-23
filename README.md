# 🧠 Cognitive Prose Engine

An agentic AI system that generates complete books (fiction, biographies, technical guides) from a simple premise.

---

## 🚀 Quick Setup

### 1. Clone & Install

```bash
git clone <your-repo>
cd cognitive-prose-engine
python -m venv venv
source venv/bin/activate  # (Windows: venv\Scripts\activate)
pip install -r requirements.txt
cp .env.example .env   # Edit .env and add your API keys!
```

### 2. Get API Keys

Groq: https://console.groq.com  
Gemini: https://aistudio.google.com/apikey

Add them to `.env`:
```
GROQ_API_KEY=...
GEMINI_API_KEY=...
```

### 3. Run Application

```bash
python app/main.py
# Or (dev mode):
uvicorn app.main:app --reload
```

Open http://localhost:8000

---

## 🧪 Testing

Run all tests & coverage:

```bash
# Activate venv first!
pytest tests/ -v --cov=app --cov-report=html
```

- Coverage HTML: `htmlcov/index.html`
- All tests in `tests/`

---

## 📦 Project Structure

```
cognitive-prose-engine/
 ├── app/             # FastAPI, agents, workflow, core logic
 ├── data/            # Saved projects, SQLite, usage logs
 ├── tests/           # Unit/integration tests
 ├── scripts/         # setup.sh, test.sh, run_dev.sh
 ├── Dockerfile       # (optional)
 └── requirements.txt
```

---

## 🛠️ Scripts

- `scripts/setup.sh`: Setup everything (venv, deps, DB).
- `scripts/run_dev.sh`: Run dev server.
- `scripts/test.sh`: Run tests + coverage.

Make scripts executable:
```bash
chmod +x scripts/*.sh
```

---

## 🐳 Docker (Optional)

Build & run:
```bash
docker-compose up --build
```

---

## 🧩 Core Features

- Multi-genre: Fiction, Biography, Technical
- Creative Director for conversational planning
- Auto outline & rewrite review (critic agent)
- Quota guard with safe 50% API limit (free tier)
- Real-time progress dashboard
- Resume failed work (checkpoint/recovery)
- Download complete Markdown books

---

## 🏁 Test Drive

1. Click "New Project" → choose genre.
2. Enter a short premise (e.g. "A detective story set in space").
3. Chat with AI Director (3-5 Qs).
4. Review/edit outline, then "Start Generation".
5. Watch chapters generate & download your book!

---

## ⚠️ Troubleshooting

- **"Module not found"**:  
  Activate venv, run `pip install -r requirements.txt`

- **"Database locked"**:  
  Delete DB: `rm data/cognitive_prose.db`  
  Re-init: `python -c "from app.core.database import init_db; init_db()"`

- **"Quota exceeded"/generation stuck**:  
  Check `data/usage_logs/usage.json`, or clear usage logs and retry.

---

## 🔬 Testing/CI

- Unit & integration tests: `pytest tests/`
- Github CI config: `.github/workflows/ci.yml`
- Coverage: `pytest --cov=app`
- Lint: `black`, `isort` (CI will check)

---

## 📄 License

MIT

---

PRs & suggestions welcome!  
Questions? Open an issue or email me.
