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
                sh '.venv/bin/python -m flake8 app tests --max-line-length 110'
            }
        }

        stage('Unit Tests') {
            steps {
                sh '''
                    export PYTHONPATH="$WORKSPACE"
                    .venv/bin/python -m pytest tests/unit -v \\
                        --junitxml=unit.xml --cov=app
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
                    archiveArtifacts artifacts: 'eval_report.json', allowEmptyArchive: true
                }
            }
        }

        stage('Docker and Compose Check') {
            steps {
                sh '''
                    docker --version
                    docker compose version
                    docker compose config --quiet
                '''
            }
        }

        stage('Build Images') {
            steps {
                sh '''
                    docker compose build rag-app
                    docker compose --profile tools build puppet-check
                '''
            }
        }

        stage('Puppet Validation') {
            steps {
                sh 'docker compose --profile tools run --rm puppet-check'
            }
        }

        stage('Start Integration Stack') {
            steps {
                sh 'docker compose up -d rag-app prometheus selenium'
            }
        }

        stage('Wait for Services') {
            steps {
                sh '''
                    set -eu
                    echo "Waiting for RAG application..."
                    app_ready=0
                    for i in $(seq 1 40); do
                        if curl -fsS http://host.docker.internal:8000/health; then
                            app_ready=1
                            break
                        fi
                        sleep 3
                    done
                    if [ "$app_ready" -ne 1 ]; then
                        docker compose logs rag-app
                        exit 1
                    fi

                    echo "Waiting for Selenium..."
                    selenium_ready=0
                    for i in $(seq 1 30); do
                        if curl -fsS http://host.docker.internal:4445/status >/dev/null; then
                            selenium_ready=1
                            break
                        fi
                        sleep 2
                    done
                    if [ "$selenium_ready" -ne 1 ]; then
                        docker compose logs selenium
                        exit 1
                    fi
                '''
            }
        }

        stage('Selenium UI Tests') {
            steps {
                sh '''
                    set -eu
                    export PYTHONPATH="$WORKSPACE"
                    export BASE_URL="http://host.docker.internal:8000"
                    export SELENIUM_URL="http://host.docker.internal:4445/wd/hub"
                    .venv/bin/python -m pytest tests/selenium -v --junitxml=selenium.xml
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'selenium.xml'
                }
            }
        }

        stage('Prometheus Smoke Test') {
            steps {
                sh '''
                    export PROM_URL="http://host.docker.internal:9091"
                    ./scripts/smoke_prometheus.sh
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
                        test -n "$IMAGE_ID"

                        echo "$GHCR_TOKEN" | docker login ghcr.io \\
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
            echo 'Jenkins CI pipeline finished.'
        }
    }
}
