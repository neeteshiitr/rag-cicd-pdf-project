# PDF-capable RAG CI/CD — macOS Docker VM

A step-by-step project for indexing PDF, Markdown, and plain-text documents, asking questions through a web UI/API, validating retrieval quality, and deploying the application to a macOS machine running Docker Desktop.

> **PDF support:** The application extracts selectable text from `.pdf` files with `pypdf`. Scanned/image-only PDFs do not contain selectable text and therefore require OCR before they can be indexed. OCR is not included in this project.

## 1. What this project does

1. Reads supported files from `data/docs/` (`.pdf`, `.md`, `.txt`).
2. Extracts PDF page text and splits document text into overlapping word chunks.
3. Builds an in-memory TF-IDF index.
4. Retrieves the most similar chunks for a question.
5. Generates an answer from retrieved context. If `ANTHROPIC_API_KEY` is configured, it attempts Claude generation; otherwise it uses a local extractive fallback.
6. Returns source filenames and similarity scores. If the top score is below the confidence threshold, it declines to answer.
7. Exposes health and Prometheus metrics endpoints.
8. Runs lint, unit tests, retrieval evaluation, Docker/Selenium integration tests, and Prometheus smoke checks in CI.
9. Publishes a multi-architecture image to GitHub Container Registry (GHCR) and deploys it to the macOS Docker VM after a successful push to `main`.

This is a lightweight demonstration: TF-IDF is a lexical retrieval baseline, not a neural embedding model, and the index is held in process memory. It does not require a vector database.

## 2. Architecture and repository layout

```text
Developer push / pull request
          |
          v
GitHub Actions
  |-- flake8 + unit tests
  |-- retrieval evaluation (hit@3)
  |-- Docker Compose integration stack
  |-- Selenium browser tests
  |-- Prometheus smoke test
          |
          | successful push to main only
          v
Build linux/amd64 + linux/arm64 image
          |
          v
Publish versioned image to GHCR
          |
          v
SSH to macOS Docker VM
  |-- copy production Compose/Prometheus config
  |-- copy data/docs (PDF/MD/TXT)
  |-- pull image and restart services
  |-- poll /health; roll back on failure
          |
          v
RAG UI/API :8000       Prometheus :9090 (localhost by default)
```

Important files:

| Path | Purpose |
|---|---|
| `app/rag.py` | PDF/text extraction, chunking, TF-IDF retrieval, answer generation |
| `app/main.py` | FastAPI endpoints: `/`, `/query`, `/health`, `/metrics`, `/reindex` |
| `app/static/index.html` | Browser-based question and source UI |
| `data/docs/` | Source documents to index |
| `tests/unit/` | API and retrieval unit tests, including PDF ingestion |
| `tests/eval/` | Golden question set and retrieval quality gate |
| `tests/selenium/` | Browser end-to-end tests |
| `docker-compose.yml` | Local app, Prometheus, and Selenium stack |
| `deploy/docker-compose.prod.yml` | Production app and Prometheus services |
| `.github/workflows/ci.yml` | Canonical CI/CD pipeline |
| `scripts/deploy_docker_vm.sh` | SSH deployment and health-check/rollback script |
| `Jenkinsfile` | Optional Jenkins equivalent; GitHub Actions is canonical |

## 3. Requirements

### Local development machine

- Git
- Python 3.12 (recommended; matches the Docker image and CI workflow)
- Docker Desktop with Docker Compose v2, if running containers
- Internet access to install Python dependencies and pull container images

### Production macOS Docker VM

- A supported macOS machine (Apple Silicon or Intel)
- Docker Desktop installed, running, and configured to start when the deployment user signs in
- SSH Remote Login enabled for the deployment user
- Network reachability from the GitHub Actions runner to the Mac on SSH port 22
- A GitHub repository with GitHub Actions and GHCR package permissions enabled

Check local tools:

```bash
python3 --version
git --version
docker version
docker compose version
```

## 4. Get the project and create a Python environment

Open Terminal and change to the project root (the directory containing `requirements.txt`).

```bash
git clone <YOUR_REPOSITORY_URL>
cd rag-cicd

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. The deployment target described here is macOS, but local development can run on other Python platforms.

## 5. Add PDF and other documents

Put documents directly inside `data/docs/`:

```text
data/docs/
  rag.md
  platform-guide.pdf
  operations-manual.pdf
  team-notes.txt
```

Supported extensions are `.pdf`, `.PDF`, `.md`, `.MD`, `.txt`, and `.TXT`. Files are read from this directory (not recursively from nested subdirectories).

**PDF requirements and limitations**

- Text-based PDFs with selectable text are supported.
- Text is extracted page by page. The source shown in answers is the PDF filename.
- Password-protected PDFs that cannot be opened with an empty password are skipped and logged.
- Scanned PDFs and pages containing only images need OCR first. OCR software such as Tesseract can be used in a separate preprocessing step; OCR is not configured or run by this application.
- Complex tables, columns, diagrams, handwriting, and unusual reading order may extract imperfectly. Check extracted text when retrieval quality is poor.
- Do not add confidential or copyrighted documents to a public repository. For private documents, use a private repository or another controlled document delivery mechanism and protect access to the application.

The application indexes documents on startup. In Docker Compose, `./data/docs` is mounted read-only into the container at `/srv/data/docs`, so adding a file does not require rebuilding the image. To make a newly added or changed file searchable without restarting, call the protected `/reindex` endpoint as described in section 10.

## 6. Run checks locally

With the virtual environment active:

```bash
# Style / lint
flake8 app tests --max-line-length 110

# Unit and API tests
pytest tests/unit -v

# Retrieval quality evaluation
python tests/eval/run_eval.py
```

The evaluation loads `tests/eval/golden.json`, retrieves the top three chunks for each sample question, and checks whether the expected source file appears in those results. The default minimum hit@3 rate is `0.85`.

To override the threshold for a one-off run:

```bash
EVAL_MIN_HIT_RATE=0.80 python tests/eval/run_eval.py
```

A lower threshold should be used only deliberately; do not lower it just to hide a retrieval regression. When adding a new document, add representative questions and the expected filename to `tests/eval/golden.json`.

## 7. Run the application without Docker

```bash
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in a browser. Ask a question whose answer is present in one of the indexed documents.

Useful endpoints:

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Web UI |
| `/health` | GET | Health status, app version, indexed chunk count |
| `/query` | POST | Retrieve context and answer a question |
| `/metrics` | GET | Prometheus metrics |
| `/reindex` | POST | Reload documents; requires admin token |

Example query:

```bash
curl -X POST http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"What does this PDF say about deployment?","k":3}'
```

The API response includes `answer`, `sources`, `top_score`, and `answered`. The source list contains filenames, scores, and short snippets. A low-confidence question returns an explicit "I don't know" response.

## 8. Optional Claude answer generation

Without an API key, the app uses a local extractive fallback and does not need an external LLM service.

To enable Claude generation, set the key in your shell before starting the app:

```bash
export ANTHROPIC_API_KEY='YOUR_ANTHROPIC_API_KEY'
# Optional model override:
export LLM_MODEL='claude-sonnet-4-6'
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Never commit API keys. The application falls back to extractive generation if the LLM call fails. The model is instructed to answer only from retrieved context, but LLM output should still be reviewed for correctness.

## 9. Run the full local Docker stack

From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

Services:

- RAG UI/API: `http://localhost:8000`
- Prometheus: `http://localhost:9090`
- Selenium standalone Chrome: `http://localhost:4444` (used by automated browser tests)

Wait for health:

```bash
curl -fsS http://localhost:8000/health
```

Run browser tests from the host Python environment:

```bash
BASE_URL=http://localhost:8000 \
SELENIUM_URL=http://localhost:4444 \
pytest tests/selenium -v
```

Run the Prometheus smoke check:

```bash
./scripts/smoke_prometheus.sh
```

Follow logs:

```bash
docker compose logs -f rag-app
docker compose logs -f prometheus
```

Stop the local stack:

```bash
docker compose down
```

To remove containers and associated anonymous/named volumes as well:

```bash
docker compose down -v
```

The local Compose configuration bind-mounts `data/docs/`, so files added to that directory are available inside the running container. Reload the index using section 10.

## 10. Reindex after adding or changing documents

The `/reindex` endpoint is disabled unless `ADMIN_TOKEN` is configured. Start the app with a strong token:

```bash
export ADMIN_TOKEN='REPLACE_WITH_A_LONG_RANDOM_SECRET'
```

For Docker Compose, create a local `.env` file (it is git-ignored):

```dotenv
ADMIN_TOKEN=REPLACE_WITH_A_LONG_RANDOM_SECRET
# Optional:
ANTHROPIC_API_KEY=
```

Start/restart the stack so the environment variable is applied:

```bash
docker compose up -d
```

After copying a new PDF into `data/docs/`, reindex:

```bash
curl -X POST http://localhost:8000/reindex \
  -H "X-Admin-Token: $ADMIN_TOKEN"
```

Expected response:

```json
{"chunks": 12}
```

The number will depend on document length. If you receive `503`, `ADMIN_TOKEN` is not configured in the running app. If you receive `401`, the header token does not match. The production Compose service mounts `data/docs` read-only; place files in the host-side deployment directory and then call `/reindex`.

## 11. Configure GitHub Actions and GHCR

Push the project to a GitHub repository. The workflow in `.github/workflows/ci.yml` runs:

- On pull requests: lint, unit tests, retrieval evaluation, Docker integration tests, Selenium, and Prometheus smoke checks.
- On pushes to `main`: the same checks, then a multi-architecture image build, GHCR publish, and deployment to the Mac.

In **GitHub → Repository → Settings → Actions → General**, ensure workflow permissions allow the workflow to read repository contents and write packages. The workflow declares `contents: read` and `packages: write`.

Add these repository secrets under **Settings → Secrets and variables → Actions**:

| Secret | Required | Description |
|---|---:|---|
| `DEPLOY_HOST` | Yes | Mac hostname or IP reachable by the runner |
| `DEPLOY_USER` | Yes | macOS SSH deployment account |
| `DEPLOY_SSH_KEY` | Yes | Private SSH key for the deployment account |
| `DEPLOY_KNOWN_HOSTS` | Yes | Verified SSH known-hosts entry for the Mac |
| `ANTHROPIC_API_KEY` | No | Claude API key; omit for local extractive fallback |
| `ADMIN_TOKEN` | Recommended | Long random token for protected reindexing |

`DEPLOY_DIR` is optional and defaults to `/Users/<DEPLOY_USER>/rag-cicd`. The workflow uses `GITHUB_TOKEN` to publish to GHCR and passes it to the deployment script for the image pull. If you need manual pulls outside the workflow, use a dedicated token with read-only package access.

Optionally configure a GitHub `production` environment with required reviewers. The deployment job already targets that environment.

## 12. Prepare the macOS Docker VM

Perform these steps on the target Mac:

1. Install Docker Desktop for Mac and launch it.
2. In Docker Desktop settings, enable starting Docker Desktop when the deployment user signs in.
3. Confirm Docker is running:

   ```bash
   docker version
   docker compose version
   ```

4. Create or choose a dedicated macOS deployment account. Confirm it can run Docker commands while that user's Docker Desktop session is active.
5. Enable **System Settings → General → Sharing → Remote Login** and permit SSH access for that user.
6. Add the public key matching `DEPLOY_SSH_KEY` to the deployment user's `~/.ssh/authorized_keys`.
7. Confirm SSH works from the same network as the CI runner:

   ```bash
   ssh <DEPLOY_USER>@<DEPLOY_HOST>
   ```

8. Ensure the GitHub-hosted runner can reach the Mac. A Mac behind NAT or on a private network is not directly reachable from GitHub-hosted runners. Use a VPN/tunnel or a self-hosted GitHub Actions runner on the private network. If using a self-hosted runner, update the deploy job's `runs-on` label in `.github/workflows/ci.yml`.
9. Restrict inbound access to port 8000 to intended users/networks. Production Prometheus binds to `127.0.0.1:9090` by default and should be reached remotely through an SSH tunnel.

Docker Desktop must be running for remote Docker commands to work. This deployment uses SSH to the Mac and its local Docker Desktop CLI/socket; it does not expose the Docker daemon on an unauthenticated TCP port.

### Verify and store the SSH host key

From a trusted machine, collect the host key:

```bash
ssh-keyscan -H <DEPLOY_HOST>
```

Independently verify its fingerprint against the Mac before storing the resulting known-hosts line in `DEPLOY_KNOWN_HOSTS`. Do not blindly trust an unverified `ssh-keyscan` result. The deploy script uses strict host-key checking.

## 13. Deploy by pushing to main

Once the secrets and Mac are configured:

```bash
git add .
git commit -m "Add PDF document ingestion to RAG"
git push origin main
```

Open the repository's **Actions** tab and follow the `RAG CI/CD` workflow.

The deployment job:

1. Uses the Git commit SHA as an immutable image tag.
2. Builds `linux/amd64` and `linux/arm64` images.
3. Pushes both the commit tag and `latest` to `ghcr.io/<owner>/<repository>`.
4. SSHes to the Mac and copies the production Compose/Prometheus configuration and `data/docs/`.
5. Logs in to GHCR and writes a permission-restricted `.env` file on the Mac.
6. Pulls the selected image and runs `docker compose up -d`.
7. Polls `http://127.0.0.1:8000/health` for up to three minutes.
8. If health does not recover, attempts to restore the previously deployed image tag. The workflow then fails so the release can be investigated.

The deployment script is `scripts/deploy_docker_vm.sh`. It expects the environment variables documented in section 11 and an SSH key available to the SSH client. The GitHub Actions workflow configures that key before invoking the script.

## 14. Production URLs and operations

- RAG UI/API: `http://<MAC_HOST>:8000`
- Health: `http://<MAC_HOST>:8000/health`
- Metrics: `http://<MAC_HOST>:8000/metrics`
- Prometheus: `http://127.0.0.1:9090` on the Mac itself

To access Prometheus from your workstation, create an SSH tunnel:

```bash
ssh -L 9090:127.0.0.1:9090 <DEPLOY_USER>@<DEPLOY_HOST>
```

Then open `http://127.0.0.1:9090`.

On the Mac:

```bash
cd ~/rag-cicd

# Service status
docker compose -f docker-compose.yml ps

# Application logs
docker compose -f docker-compose.yml logs -f rag-app

# Prometheus logs
docker compose -f docker-compose.yml logs -f prometheus

# Restart services
docker compose -f docker-compose.yml up -d

# Stop services (retains Prometheus named-volume data)
docker compose -f docker-compose.yml down
```

The production deployment directory contains `data/docs/`. Add or replace source documents there, then call `/reindex` with the configured admin token. Keep a separate backup of original documents; they are the source of truth and should not be treated as replaceable container data.

## 15. Metrics and monitoring

Prometheus scrapes the app's `/metrics` endpoint every 10 seconds. Metrics include:

- `rag_requests_total{status}` — query request counts by status.
- `rag_no_answer_total` — questions declined due to low retrieval confidence.
- `rag_latency_seconds` — query latency histogram.
- `rag_top_score` — top retrieval similarity histogram.
- `rag_index_chunks` — number of indexed chunks.
- `rag_build_info{version}` — application build version.

Prometheus data is stored in a named Docker volume in production. Alert rules are in `prometheus/alerts.yml`.

## 16. Optional Jenkins pipeline

`Jenkinsfile` is an optional alternative pipeline. GitHub Actions in `.github/workflows/ci.yml` is the canonical and maintained deployment path in this project. Before using Jenkins, replace the placeholder GHCR image name and configure the Jenkins credentials referenced in the file (`ghcr-creds`, `docker-vm-host`, `docker-vm-user`, `docker-vm-known-hosts`, and `docker-vm-ssh`). Ensure the Jenkins agent has Python, Docker, SSH, and the required plugins/tools. The Jenkins pipeline should be validated in your environment before production use.

## 17. Troubleshooting

| Symptom | Likely cause and action |
|---|---|
| PDF is not returned as a source | Confirm it is directly under `data/docs/`, has a `.pdf` extension, contains selectable text, and was present before startup or followed by `/reindex`. |
| PDF is scanned/image-only | Run OCR separately to create a searchable PDF or text file, then reindex. This project does not include OCR. |
| PDF is password-protected | Remove the password through an approved process or provide an accessible copy. The loader skips PDFs it cannot decrypt. |
| No useful answer | Ask a question using terms present in the document; inspect extracted text; add evaluation questions; consider adjusting chunk size/overlap or confidence threshold only after testing. |
| `/reindex` returns 503 | Set `ADMIN_TOKEN` in the running app's environment and restart the service. |
| `/reindex` returns 401 | Send the exact configured token in `X-Admin-Token`. |
| Docker app is unhealthy | Run `docker compose logs rag-app`; verify the image starts, documents are readable, and port 8000 is available. |
| Prometheus has no target | Check `http://localhost:9090/targets`, Compose networking, and the `rag-app:8000` scrape target. |
| GitHub deploy cannot SSH | Check runner-to-Mac network reachability, Remote Login, authorized key, `DEPLOY_HOST`, `DEPLOY_USER`, and verified known-hosts secret. |
| GHCR pull denied | Check package visibility, `GITHUB_TOKEN` package permissions, and registry login. |
| macOS deployment cannot run Docker | Ensure Docker Desktop is launched under the deployment user and the CLI is available in the PATH used by the script. |

## 18. Security, limitations, and production notes

- Never commit `.env`, API keys, admin tokens, or private SSH keys.
- Treat indexed documents and retrieved snippets as potentially sensitive. Restrict network access and use authentication/authorization appropriate to your deployment. The demo query endpoint itself is not user-authenticated.
- Keep SSH restricted to trusted networks or a VPN; do not expose Docker's unauthenticated TCP API.
- Prometheus is localhost-bound by default in production.
- The reindex endpoint uses a shared admin token; store it securely and rotate it when needed.
- The application currently uses TF-IDF and an in-memory index. It rebuilds the index on startup and does not persist vectors between restarts.
- OCR, recursive folder traversal, DOCX ingestion, hybrid search, reranking, user-level access control, and a persistent vector database are not included.
- A single macOS Docker VM is a single-host deployment, not a highly available cluster.
- The repository workflow and scripts are configured, but a successful production rollout depends on the actual Mac being reachable, Docker Desktop being active, and the GitHub secrets, SSH trust, network, and GHCR permissions being correct.

## 19. Quick-start checklist

- [ ] Install Python 3.12 and (optionally) Docker Desktop.
- [ ] Create and activate `.venv`; install `requirements-dev.txt`.
- [ ] Add selectable-text PDFs, Markdown, or TXT files to `data/docs/`.
- [ ] Run lint, unit tests, and `tests/eval/run_eval.py`.
- [ ] Start locally with Uvicorn or `docker compose up -d --build`.
- [ ] Ask a question and verify that the expected PDF filename appears in Sources.
- [ ] Configure `ADMIN_TOKEN` and test `/reindex` after adding another document.
- [ ] Configure the macOS Docker VM, SSH key, and verified host key.
- [ ] Add GitHub Actions secrets and confirm GHCR permissions.
- [ ] Push to `main`; monitor the workflow and verify `/health` on the Mac.
