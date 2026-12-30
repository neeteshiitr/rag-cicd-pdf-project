
pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 45, unit: 'MINUTES')
        disableConcurrentBuilds()
    }

    environment {
        GHCR_IMAGE = 'ghcr.io/neeteshiitr/rag-cicd-pdf-project'
        TAG = "${env.GIT_COMMIT.take(12)}"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Python Setup') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements-dev.txt
                '''
            }
        }

        stage('Flake8') {
            steps {
                sh '. .venv/bin/activate && flake8 app tests --max-line-length 110'
            }
        }

        stage('Pytest') {
            steps {
                sh '. .venv/bin/activate && pytest tests/unit --junitxml=unit.xml --cov=app'
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'unit.xml'
                }
            }
        }

        stage('RAG Evaluation') {
            steps {
                sh '. .venv/bin/activate && python tests/eval/run_eval.py'
            }
            post {
                always {
                    archiveArtifacts artifacts: 'eval_report.json', allowEmptyArchive: true
                }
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
                    . .venv/bin/activate
                    pytest tests/selenium -v
                '''
            }
        }

        stage('Puppet Configuration') {
            steps {
                sh '''
                    if command -v puppet >/dev/null 2>&1; then
                        puppet apply puppet/manifests/site.pp
                    else
                        echo "Puppet not installed; install Puppet before enabling this stage."
                        exit 1
                    fi
                '''
            }
        }

        stage('Application Health') {
            steps {
                sh '''
                    for i in $(seq 1 30); do
                        if curl -fsS http://localhost:8000/health; then
                            exit 0
                        fi
                        sleep 2
                    done
                    exit 1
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
                        echo "$GHCR_TOKEN" | docker login ghcr.io \
                          -u "$GHCR_USER" --password-stdin
                        docker tag $(docker compose images -q app | head -1) \
                          "$GHCR_IMAGE:$TAG"
                        docker push "$GHCR_IMAGE:$TAG"
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker compose down || true'
            sh 'docker logout ghcr.io || true'
            echo 'Jenkins CI/CD pipeline finished.'
        }
    }
}
