# RAG CI/CD — Mac Docker Compose + GitHub Actions

This guide explains how to run the PDF-enabled RAG application on your Mac, push the project to GitHub, test the supporting components, and automate CI/CD.

> Run all commands from the project root: the `rag-cicd` directory containing `docker-compose.yml`.

## 1. What runs in this project?

| Component | Role | How it is used |
|---|---|---|
| FastAPI + RAG | Application/API | Serves the web UI, indexes documents and answers questions |
| PDF / Markdown / TXT | Document sources | Files placed directly in `data/docs/` |
| Docker Compose | Local runtime | Starts the app, Prometheus and Selenium |
| Pytest | Unit tests | Tests RAG/document processing |
| RAG evaluation | Retrieval quality check | Runs the golden-question evaluation |
| Flake8 | Lint | Checks Python code style |
| Selenium | Browser E2E | Tests the UI and question-answer flow |
| Prometheus | Monitoring | Scrapes application metrics |
| GitHub Actions | Main CI/CD | Runs checks, builds/publishes image and deploys on `main` |
| Jenkins | Alternative CI | Optional equivalent pipeline; not required when using Actions |
| Puppet | Configuration management | Optional; not part of the default Compose/Actions workflow |

The GitHub Actions workflow in `.github/workflows/ci.yml` is the canonical automated pipeline in this project.

## 2. Install tools on your Mac

Install and start Docker Desktop for Mac. Then open Terminal and check:

```bash
docker --version
docker compose version
git --version
```

For local Python tests, install Python 3.12 and check:

```bash
python3 --version
```

Docker Desktop must be running before using Compose.

## 3. Get the project ready

Extract the project ZIP, then move into the repository folder:

```bash
cd path/to/rag-cicd
```

Check that the key files exist:

```bash
ls
```

You should see `docker-compose.yml`, `Dockerfile`, `app/`, `data/`, `tests/`, `prometheus/` and `.github/`.

## 4. Add your PDF documents

Put files directly inside `data/docs/`:

```text
data/docs/
├── handbook.pdf
├── user-guide.pdf
├── notes.md
└── procedures.txt
```

Supported formats are PDF, Markdown (`.md`) and plain text (`.txt`). The loader searches the top level of `data/docs/`; it does not recursively scan subdirectories.

PDFs must contain selectable text. Scanned/image-only PDFs require OCR before ingestion; OCR is not included in this project.

## 5. Start the full local Docker Compose stack

From the project root:

```bash
docker compose up -d --build
```

Check service status:

```bash
docker compose ps
```

Follow application logs:

```bash
docker compose logs -f rag-app
```

Check the application health endpoint:

```bash
curl http://localhost:8000/health
```

Open these local services:

- RAG web application: http://localhost:8000
- Prometheus: http://localhost:9091
- Selenium browser service: http://localhost:4444

The Compose file starts three services: `rag-app`, `prometheus` and `selenium`.

## 6. Test the RAG application

Open http://localhost:8000, ask a question that can be answered from one of your PDFs, and check that the response includes source information.

You can also test the API from Terminal:

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question":"Summarize the main points in the handbook","k":3}'
```

Check the health endpoint and indexed chunk count:

```bash
curl -s http://localhost:8000/health
```

### Reindex after adding or replacing documents

The application indexes documents at startup. To reindex without restarting, configure an admin token.

Create a local `.env` file in the project root (do not commit it):

```dotenv
ADMIN_TOKEN=replace-with-a-long-random-secret
```

Recreate the application so it receives the environment variable:

```bash
docker compose up -d --force-recreate rag-app
```

Call the protected reindex endpoint:

```bash
curl -X POST http://localhost:8000/reindex \
  -H "X-Admin-Token: replace-with-a-long-random-secret"
```

If you do not configure `ADMIN_TOKEN`, restart the app to reload documents:

```bash
docker compose restart rag-app
```

## 7. Test the other components

Run these checks while the Docker Compose stack is running.

### 7.1 Unit tests and code quality

Create a Python virtual environment and install development dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Run lint:

```bash
flake8 app tests --max-line-length 110
```

Run unit tests:

```bash
pytest tests/unit -v
```

Run the RAG evaluation:

```bash
python tests/eval/run_eval.py
```

The evaluation writes `eval_report.json`.

### 7.2 Selenium browser tests

The Compose stack includes Selenium Chrome. Run:

```bash
BASE_URL=http://localhost:8000 \
SELENIUM_URL=http://localhost:4444 \
pytest tests/selenium -v
```

These tests check the page title, a question with expected source content, and an unknown question.

### 7.3 Prometheus monitoring

Open http://localhost:9091 and try these PromQL queries:

```promql
up
```

```promql
rag_requests_total
```

```promql
rag_latency_seconds_count
```

Run the included smoke test:

```bash
./scripts/smoke_prometheus.sh
```

The Selenium tests send requests to the app, which also causes request metrics to be created.

### 7.4 Inspect logs and service status

```bash
docker compose ps
docker compose logs --tail=100 rag-app
docker compose logs --tail=100 prometheus
docker compose logs --tail=100 selenium
```

## 8. Push the project to a GitHub repository

Create an empty repository on GitHub. Do not initialize it with a README if your local project already has one.

In Terminal, from the project root:

```bash
git init
git add .
git status
git commit -m "Initial RAG PDF CI/CD project"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

Replace the GitHub username and repository name with your own values.

If Git says the remote already exists, update it:

```bash
git remote set-url origin https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPOSITORY.git
```

Do not commit `.env`, API keys, SSH private keys, passwords, or other secrets. The project `.gitignore` excludes `.env`.

## 9. Configure GitHub Actions CI/CD for a private-network Mac

The canonical workflow is `.github/workflows/ci.yml`.

### Pipeline behavior

- Pull requests: `verify` and `integration` run on GitHub-hosted Ubuntu.
- Pushes to `main`: after both checks pass, `publish` builds and pushes a multi-architecture image to GHCR.
- Successful publish: `deploy` runs on the Mac self-hosted runner and deploys locally with Docker Compose. No inbound SSH connection to your Mac is needed.

The Mac runner is deliberately not used for pull-request code. Keep this repository private and restrict who can push to `main`.

### A. Check your Mac runner labels

Open **Repository → Settings → Actions → Runners**. The Mac runner should be online and have these labels:

```text
self-hosted
macOS
ARM64
rag-deploy
```

GitHub normally supplies the first three labels for a Mac Apple Silicon runner. Add the custom `rag-deploy` label from the runner's details page if it is missing. The workflow requires all four labels.

### B. Keep Docker Desktop available to the runner

On the Mac, sign in as the same macOS user that owns the runner, start Docker Desktop, and run:

```bash
docker info
docker compose version
```

Both commands must succeed. For the first deployment test, keep the runner process active in a Terminal window (`./run.sh`) and Docker Desktop running. After that works, you can configure the runner as a macOS service, then verify that the service can still access Docker Desktop.

### C. Configure GitHub Actions settings

In **Repository → Settings → Actions → General**:

- Set workflow permissions to read repository contents by default.
- The workflow grants `packages: write` only to the image-publishing job.
- Ensure GitHub Actions is enabled for this repository.

In **Settings → Environments**, create an environment named `production`. You may add required reviewers if you want a manual approval gate before deployment.

In **Settings → Secrets and variables → Actions**, add these repository secrets:

| Name | Required | Purpose |
|---|---|---|
| `ADMIN_TOKEN` | Recommended | Long random token protecting the `/reindex` endpoint |
| `ANTHROPIC_API_KEY` | Optional | API key if the app is configured to use Anthropic |

Optionally add an Actions variable named `DEPLOY_DIR`, for example:

```text
/Users/YOUR_MAC_USERNAME/rag-cicd
```

If omitted, the deployment script uses `$HOME/rag-cicd` for the runner account.

Do **not** add `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, or `DEPLOY_KNOWN_HOSTS`: this pipeline deploys directly on the Mac runner and does not use SSH.

### D. Test the pipeline safely

1. Push the updated workflow and deployment script to your setup branch.
2. Open a pull request from that branch into `main`. Confirm `verify` and `integration` pass. The Mac runner should not receive a job for this pull request.
3. Merge only after reviewing the changes. The push to `main` should run `verify`, `integration`, `publish`, and then `deploy`.
4. In **Actions**, open the run and inspect each job's logs.
5. On the Mac, verify:

```bash
docker compose -f "$HOME/rag-cicd/docker-compose.yml" ps
curl -fsS http://localhost:8000/health
```

Prometheus is bound to `127.0.0.1:9090` by default:

```text
http://localhost:9090
```

The RAG app is bound to `0.0.0.0:8000` by default so other devices on your private network can reach it. For Mac-only access, add an Actions variable named `RAG_BIND_ADDRESS` with value `127.0.0.1`. You can also set `PROMETHEUS_BIND_ADDRESS` to control Prometheus exposure; its default is `127.0.0.1`.

### E. Normal future updates

For each approved change, push or merge to `main`. The workflow automatically tests, builds, publishes, and deploys. Use pull requests for review; do not use the Mac runner to execute unreviewed pull-request code.

## 10. Use Jenkins or Puppet (optional)

### Jenkins

This repository includes `Dockerfile.jenkins`, `docker-compose.jenkins.yml`, and a Jenkinsfile. Follow `JENKINS-SETUP.md` to build Jenkins with Python, Docker CLI and Compose, connect the Docker socket, configure the Pipeline job, and add the optional GHCR credential. The Jenkins pipeline runs lint, unit tests, RAG evaluation, Docker build, Puppet syntax validation, Selenium UI tests and Prometheus smoke checks. GHCR publishing is enabled only for the `Main` branch.

### Puppet

The `puppet/` directory contains Puppet configuration-management manifests and templates. Puppet is separate from the Docker Compose and GitHub Actions deployment path; it is not automatically executed by the default workflow. To use it, install Puppet and run it in an environment configured for the manifests and modules in that directory.

## 11. Stop and restart the local stack

Stop containers:

```bash
docker compose down
```

Start them again:

```bash
docker compose up -d
```

Rebuild after changing application code or dependencies:

```bash
docker compose up -d --build
```

To remove Compose-managed volumes as well:

```bash
docker compose down -v
```

This removes stored Compose volumes; use it only when you intend to discard that data.

## 12. Troubleshooting

| Problem | What to check |
|---|---|
| Docker command cannot connect | Start Docker Desktop and retry |
| Port 8000, 9091 or 4444 is busy | Stop the conflicting service or change the Compose port mapping |
| No PDF content is retrieved | Confirm it is a text-based PDF and directly inside `data/docs/` |
| New files are not searchable | Restart the app or call `/reindex` with `ADMIN_TOKEN` |
| Selenium cannot connect | Check `docker compose ps` and the Selenium logs; confirm port 4444 is available |
| Prometheus target is down | Check app health and `prometheus/prometheus.yml` |
| GitHub deployment fails at SSH | Check secrets, verified host key, Remote Login, VPN/network reachability and Mac availability |
| GHCR push fails | Check Actions package-write permissions |
| Deployment health check fails | Review the Actions log and Mac logs with `docker compose logs -f` |

## Recommended day-to-day workflow

For normal development:

```bash
# 1. Start local services
docker compose up -d --build

# 2. Run checks
source .venv/bin/activate
flake8 app tests --max-line-length 110
pytest tests/unit -v
python tests/eval/run_eval.py

# 3. Run browser and monitoring checks
BASE_URL=http://localhost:8000 SELENIUM_URL=http://localhost:4444 pytest tests/selenium -v
./scripts/smoke_prometheus.sh

# 4. Commit and push
git add .
git commit -m "Describe your change"
git push origin main

# 5. Monitor GitHub Actions
# GitHub repository → Actions
```

Once the workflow and Mac SSH connectivity are configured, a successful push to `main` automatically triggers build, publish and deployment. Always confirm the Actions run succeeds and the deployed health endpoint responds before treating a release as complete.
