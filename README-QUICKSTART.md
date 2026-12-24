# RAG CI/CD Project — Quick Start

A minimal execution guide for the PDF-enabled RAG application. Run commands from the `rag-cicd/` project folder (the folder containing `requirements.txt`).

## 1. Requirements

Choose one execution method:

- **Docker (recommended):** Docker Desktop and Docker Compose v2.
- **Python:** Python 3.12.

## 2. Add your documents

Copy your documents into `data/docs/`:

```text
data/docs/
├── handbook.pdf
├── project-notes.md
└── procedures.txt
```

Supported formats: PDF, Markdown (`.md`) and plain text (`.txt`). The application reads files directly inside `data/docs/`, not nested folders.

**PDF note:** PDFs must contain selectable text. Scanned/image-only PDFs need OCR before they can be indexed; OCR is not included.

## 3. Start with Docker (recommended)

From the project root:

```bash
docker compose up -d --build
docker compose ps
```

Wait for the application to become healthy:

```bash
curl -fsS http://localhost:8000/health
```

Open the RAG interface:

- RAG application: http://localhost:8000
- Prometheus: http://localhost:9090

The `data/docs/` folder is mounted into the container. If you add or replace documents while the container is running, reload the index as described in section 5.

## 4. Alternative: run directly with Python

Create and activate a virtual environment, then install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Start the API:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000.

## 5. Reindex after changing documents

Documents are indexed when the application starts. To reload them without restarting, configure an admin token.

For Docker, create a `.env` file in the project root:

```dotenv
ADMIN_TOKEN=replace-with-a-long-random-secret
```

Restart/recreate the app so the setting is applied:

```bash
docker compose up -d
```

Call the protected reindex endpoint:

```bash
curl -X POST http://localhost:8000/reindex \
  -H "X-Admin-Token: replace-with-a-long-random-secret"
```

Keep the token private. Do not commit `.env`.

## 6. Ask a question using the API

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question":"Summarize the deployment steps in the PDF","k":3}'
```

The response includes the answer and source information. If the retrieved content is not sufficiently relevant, the app may return an “I don't know” response.

## 7. Run project checks

With the Python virtual environment active:

```bash
flake8 app tests --max-line-length 110
pytest tests/unit -v
python tests/eval/run_eval.py
```

Optional browser test (Docker stack must be running):

```bash
BASE_URL=http://localhost:8000 \
SELENIUM_URL=http://localhost:4444 \
pytest tests/selenium -v
```

Optional Prometheus check:

```bash
./scripts/smoke_prometheus.sh
```

## 8. Stop the Docker services

```bash
docker compose down
```

To also remove Compose-managed volumes:

```bash
docker compose down -v
```

## 9. Optional: enable Claude responses

Without an API key, the app uses its built-in extractive answer fallback. To enable Anthropic Claude, set the key before starting the app:

```bash
export ANTHROPIC_API_KEY="your-api-key"
```

For Docker, add `ANTHROPIC_API_KEY=your-api-key` to `.env`, then run:

```bash
docker compose up -d
```

Never commit API keys or share them in logs.

## 10. Optional: deploy to the macOS Docker VM

The automated deployment is configured through GitHub Actions. Before pushing to `main`:

1. Push this project to a GitHub repository.
2. On the target Mac, install and start Docker Desktop.
3. Enable **System Settings → General → Sharing → Remote Login** for the deployment account.
4. Confirm the GitHub Actions runner can reach the Mac over SSH.
5. In GitHub, open **Settings → Secrets and variables → Actions** and add:
   - `DEPLOY_HOST` — Mac hostname or IP.
   - `DEPLOY_USER` — macOS SSH username.
   - `DEPLOY_SSH_KEY` — private SSH key for that user.
   - `DEPLOY_KNOWN_HOSTS` — verified SSH known-hosts entry.
   - `ADMIN_TOKEN` — recommended long random reindex token.
   - `ANTHROPIC_API_KEY` — optional.
6. Ensure the workflow has permission to publish packages to GitHub Container Registry (GHCR).
7. Commit and push to `main`. The workflow runs checks, builds/publishes the image, and deploys it to the Mac.

After deployment, check `http://<MAC-HOST>:8000` if port 8000 is reachable from your network. Prometheus is bound to localhost on the Mac by default; access it locally at `http://localhost:9090`.

## Troubleshooting

- **No documents/chunks:** Confirm files are directly inside `data/docs/`, use `.pdf`, `.md` or `.txt`, and check application logs.
- **PDF text is missing:** The PDF may be scanned/image-only or have extraction restrictions. OCR it first; OCR is not built in.
- **New document is not found:** Call `/reindex` with the configured `X-Admin-Token`, or restart the app.
- **Docker command fails:** Start Docker Desktop, then retry `docker compose up -d --build`.
- **Port already in use:** Stop the process using port `8000`, `9090` or `4444`, or change the corresponding port mapping in `docker-compose.yml`.

For a normal first run, sections **1–3**, **5** (only when adding documents later), and **6** are the essentials.

#-===================================================================================

docker compose up -d --build
docker compose ps
curl http://localhost:8000/health

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

flake8 app tests --max-line-length 110
pytest tests/unit -v OR python -m pytest tests/unit -v
python tests/eval/run_eval.py