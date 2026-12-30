```groovy
pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 45, unit: 'MINUTES')
        disableConcurrentBuilds()
    }

    environment {
        GHCR_IMAGE = 'ghcr.io/neeteshiitr/rag-cicd-pdf-project'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.TAG = sh(
                        script: 'git rev-parse --short=12 HEAD',
                        returnStdout: true
                    ).trim()
                }
            }
        }

        stage('Python Setup') {
            steps {
                sh '''
                    python3 -m venv .venv
                    .venv/bin/python -m pip install --upgrade pip
                    .venv/bin/pip install -r requirements-dev.txt
                '''
            }
        }

        stage('Flake8') {
            steps {
                sh '''
                    .venv/bin/python -m flake8 app tests \
                        --max-line-length 110
                '''
            }
        }

        stage('Pytest') {
            steps {
                sh '''
                    export PYTHONPATH="$WORKSPACE"
                    .venv/bin/python -m pytest tests/unit \
                        --junitxml=unit.xml \
                        --cov=app
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'unit.xml'
                }
            }
        }

        stage('RAG Evaluation') {
            steps {
                sh '''
                    export PYTHONPATH="$WORKSPACE"
                    .venv/bin/python tests/eval/run_eval.py
                '''
            }
            post {
                always {
                    archiveArtifacts(
                        artifacts: 'eval_report.json',
                        allowEmptyArchive: true
                    )
                }
            }
        }

        stage('Docker Compose Check') {
            steps {
                sh '''
                    docker --version
                    docker compose version
                    docker compose config --quiet
                '''
            }
        }

        stage('Docker Build') {
            steps {
                sh 'docker compose build'
            }
        }

        stage('Start Application') {
            steps {
                sh 'docker compose up -d'
            }
        }

        stage('Selenium Tests') {
            steps {
                sh '''
                    set -eu
                    export PYTHONPATH="$WORKSPACE"
                    export BASE_URL="http://host.docker.internal:8000"
                    export SELENIUM_URL="http://host.docker.internal:4444/wd/hub"

                    echo "Waiting for Selenium WebDriver..."
                    ready=0

                    for i in $(seq 1 30); do
                        if curl -fsS \
                            http://host.docker.internal:4444/status \
                            >/dev/null; then
                            ready=1
                            break
                        fi
                        sleep 2
                    done

                    if [ "$ready" -ne 1 ]; then
                        echo "ERROR: Selenium WebDriver did not become ready."
                        exit 1
                    fi

                    echo "Selenium WebDriver is ready."
                    .venv/bin/python -m pytest tests/selenium -v
                '''
            }
        }

        stage('Puppet Configuration') {
            steps {
                sh '''
                    if command -v puppet >/dev/null 2>&1; then
                        puppet apply puppet/manifests/site.pp
                    else
                        echo "ERROR: Puppet is not installed in Jenkins."
                        exit 1
                    fi
                '''
            }
        }

        stage('Application Health') {
            steps {
                sh '''
                    set -eu
                    ready=0

                    echo "Waiting for application health..."

                    for i in $(seq 1 30); do
                        if curl -fsS http://localhost:8000/health \
                            >/dev/null; then
                            ready=1
                            break
                        fi
                        sleep 2
                    done

                    if [ "$ready" -ne 1 ]; then
                        echo "ERROR: Application health check failed."
                        exit 1
                    fi

                    echo "Application is healthy."
                '''
            }
        }

        stage('Publish Docker Image') {
            when {
                branch 'Main'
            }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'ghcr-creds',
                        usernameVariable: 'GHCR_USER',
                        passwordVariable: 'GHCR_TOKEN'
                    )
                ]) {
                    sh '''
                        set -eu

                        IMAGE_ID=$(docker compose images -q rag-app | head -1)

                        if [ -z "$IMAGE_ID" ]; then
                            echo "ERROR: Docker image for rag-app was not found."
                            exit 1
                        fi

                        echo "$GHCR_TOKEN" | docker login ghcr.io \
                            -u "$GHCR_USER" --password-stdin

                        docker tag "$IMAGE_ID" "$GHCR_IMAGE:$TAG"
                        docker push "$GHCR_IMAGE:$TAG"

                        docker logout ghcr.io
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker compose down --remove-orphans || true'
            sh 'docker logout ghcr.io || true'
            echo 'Jenkins CI/CD pipeline finished.'
        }
    }
}
```