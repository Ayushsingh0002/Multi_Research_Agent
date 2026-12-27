# AI-Powered Multi Research Agent System

A professional, modular AI research system where multiple agents (Coordinator, Researcher, Summarizer, Verifier, Reporter) collaborate to perform deep research using RAG (Retrieval-Augmented Generation).

## Project Structure
- `app.py`: Main entry point (Flask server) serving both Frontend and Backend API.
- `backend/`: Core logic including agents, RAG pipeline, and model loading.
- `templates/`: Jinja2 HTML templates for the dashboard UI.
- `static/`: CSS and asset files.
- `memory/`: Vector database storage and research cache.

## Features
- **Multi-Agent Orchestration**: Specialized agents for search, synthesis, and reporting.
- **RAG Pipeline**: Semantic retrieval using FAISS and Sentence Transformers.
- **Local LLM Support**: PyTorch-based inference with HuggingFace Transformers.
- **Modern UI**: Fully responsive Dark Mode dashboard.
- **PDF/Web Support**: Research from uploaded documents or web sources.

## Setup Instructions

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure Environment**:
   - Edit `.env` and add your `TAVILY_API_KEY` (optional, falls back to DuckDuckGo).
   - Add `HUGGINGFACE_TOKEN` if using gated models.

3. **Run the Application**:
   ```bash
   python app.py
   ```

## API Endpoints
- `GET /`: Home Page
- `GET /dashboard`: Research Dashboard UI
- `POST /api/research`: Start research (JSON API)
- `GET /api/status`: Poll status (JSON API)
- `GET /api/report`: Download report (PDF/DOCX)

## Technical Stack
- **Backend**: Flask, LangChain, PyTorch
- **AI**: HuggingFace Transformers, FAISS
- **Frontend**: Bootstrap 5, Jinja2, Dark Mode CSS

## Deployment limitations
The research workflow runs one job at a time in a single long-lived Python process. Results are session-owned and only the most recent job is retained; a restart clears results. Do not use a serverless/multi-worker deployment for this workflow. A configured Hugging Face token, supported model availability, and sufficient CPU/RAM are required to run live research. PDF upload is disabled until document ingestion is implemented.

### Free hosted service (Render)
Use a Python Web Service configured with `pip install -r requirements-hosted.txt` and `gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT app:app`. Configure PUBLIC_DEMO=1, REMOTE_EMBEDDINGS_ONLY=1, a generated SECRET_KEY, and your own HUGGINGFACE_TOKEN (free quota only). TAVILY_API_KEY is optional. Local model downloads are disabled in the hosted configuration to conserve RAM. Provider model availability and free-tier quota must be verified before publishing.
