# Jenkins setup for the RAG CI/CD project

This setup runs Jenkins in Docker on an Apple Silicon Mac and lets Jenkins use the host Docker Desktop engine through the Docker socket.

## 1. Prerequisites

- Docker Desktop installed and running.
- Git repository pushed to GitHub.
- The project checked out on your Mac.
- Ports `8081`, `50000`, `8000`, `9091`, and `4444` available.

From the project root, verify Docker:

```bash
docker info
docker compose version
```

## 2. Build and start Jenkins

```bash
docker compose -f docker-compose.jenkins.yml up -d --build
```

Get the one-time administrator password:

```bash
docker exec rag-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Open http://localhost:8081, unlock Jenkins, install the suggested plugins, and create your administrator account. Ensure the **Pipeline**, **Git**, and **JUnit** plugins are installed.

Verify the tools inside Jenkins:

```bash
docker exec rag-jenkins python3 --version
docker exec rag-jenkins docker --version
docker exec rag-jenkins docker compose version
docker exec rag-jenkins sh -c 'docker info >/dev/null && echo Docker-socket-OK'
```

If the final command reports a socket permission error, do not change project files. Check that Docker Desktop is running, then recreate Jenkins using the compose file above. The service adds the root group for Docker Desktop socket access.

## 3. Create the Jenkins job

For the setup branch:

1. Jenkins dashboard → **New Item**.
2. Name: `rag-cicd-jenkins`.
3. Choose **Pipeline** → **OK**.
4. Under **Pipeline**, set **Definition** to **Pipeline script from SCM**.
5. SCM: **Git**.
6. Repository URL: `https://github.com/neeteshiitr/rag-cicd-pdf-project.git`
7. Branch specifier: `*/setup/github-cicd`
8. Script Path: `Jenkinsfile`
9. Save, then select **Build Now**.

The pipeline checks out the branch selected in the job. The `Publish Docker Image` stage is intentionally skipped on `setup/github-cicd`.

## 4. GHCR publishing (only if using branch Main)

If you want Jenkins to publish images from `Main`, create a **Multibranch Pipeline** job so Jenkins sets `BRANCH_NAME` for each discovered branch. Add a Jenkins credential:

- Kind: **Username with password**
- ID: `ghcr-creds`
- Username: your GitHub username
- Password: a GitHub Personal Access Token with only the required package write permission

Do not paste tokens into the Jenkinsfile, README, shell history, or Git. Keep the repository and package permissions restricted. The Jenkinsfile publishes only when the branch is exactly `Main`.

## 5. Expected pipeline stages

1. Checkout
2. Python setup
3. Flake8
4. Unit tests and coverage
5. RAG evaluation
6. Docker and Compose check
7. Build application and Puppet validation images
8. Puppet syntax validation
9. Start application, Prometheus and Selenium
10. Wait for application and Selenium
11. Selenium UI tests
12. Prometheus smoke test
13. Optional GHCR publish on `Main`
14. Cleanup

The local Compose app image contains the documents from `data/docs` at build time. This is deliberate: Jenkins is inside a container and uses the host Docker socket, so a bind mount referring to the Jenkins container's workspace is not a reliable host path. Rebuild the app image after changing documents:

```bash
docker compose build rag-app
docker compose up -d rag-app
```

## 6. Run and inspect

In Jenkins, click **Build Now**. During the build, Jenkins uses the host ports:

- App: `http://localhost:8000`
- Prometheus: `http://localhost:9091`
- Selenium: `http://localhost:4444`

After the pipeline, its Compose services are stopped automatically. For a manual local run:

```bash
docker compose up -d --build
docker compose ps
curl -fsS http://localhost:8000/health
```

Stop the manual stack before starting Jenkins if those ports are already occupied:

```bash
docker compose down
```

## 7. Stop Jenkins

```bash
docker compose -f docker-compose.jenkins.yml down
```

This keeps the `jenkins_home` volume and Jenkins configuration. To remove Jenkins data as well, use `docker compose -f docker-compose.jenkins.yml down -v` only if you intentionally want a clean Jenkins installation.

## Security note

The previously supplied project archive contained credential-like values and a configured self-hosted runner directory. This cleaned archive excludes `.git`, `.venv`, and `actions-runner` registration files and removes exposed values from the quick-start guide. Revoke any GitHub personal access token or runner registration credential that was present in the earlier archive, then register a fresh runner if you still need GitHub Actions deployment.
