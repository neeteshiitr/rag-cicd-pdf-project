// Optional Jenkins equivalent. GitHub Actions in .github/workflows/ci.yml is the
// canonical pipeline and is preconfigured for the macOS Docker VM deployment.
pipeline {
  agent any
  options { timestamps(); timeout(time: 45, unit: 'MINUTES'); disableConcurrentBuilds() }
  environment {
    IMAGE = 'ghcr.io/REPLACE_WITH_GITHUB_OWNER/REPLACE_WITH_REPOSITORY'
    TAG = "${env.GIT_COMMIT?.take(12) ?: 'local'}"
  }
  stages {
    stage('Install and verify') {
      steps {
        sh 'python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt'
        sh '. .venv/bin/activate && flake8 app tests --max-line-length 110'
        sh '. .venv/bin/activate && pytest tests/unit --junitxml=unit.xml --cov=app'
        sh '. .venv/bin/activate && python tests/eval/run_eval.py'
      }
      post { always { junit allowEmptyResults: true, testResults: 'unit.xml'; archiveArtifacts artifacts: 'eval_report.json', allowEmptyArchive: true } }
    }
    stage('Build image') {
      steps { sh 'docker build --build-arg APP_VERSION=$TAG -t $IMAGE:$TAG .' }
    }
    stage('Publish and deploy from main') {
      when { branch 'main' }
      steps {
        input message: 'Publish and deploy this tested build to the macOS Docker VM?', ok: 'Deploy'
        withCredentials([
          usernamePassword(credentialsId: 'ghcr-creds', usernameVariable: 'GHCR_USER', passwordVariable: 'GHCR_TOKEN'),
          string(credentialsId: 'docker-vm-host', variable: 'DEPLOY_HOST'),
          string(credentialsId: 'docker-vm-user', variable: 'DEPLOY_USER'),
          string(credentialsId: 'docker-vm-known-hosts', variable: 'KNOWN_HOSTS')
        ]) {
          sshagent(credentials: ['docker-vm-ssh']) {
            sh '''
              set -eu
              mkdir -p ~/.ssh && chmod 700 ~/.ssh
              printf '%s\\n' "$KNOWN_HOSTS" > ~/.ssh/known_hosts
              chmod 600 ~/.ssh/known_hosts
              echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
              docker push "$IMAGE:$TAG"
              DEPLOY_HOST="$DEPLOY_HOST" DEPLOY_USER="$DEPLOY_USER" IMAGE="$IMAGE" TAG="$TAG" GHCR_USER="$GHCR_USER" GHCR_TOKEN="$GHCR_TOKEN" ./scripts/deploy_docker_vm.sh
            '''
          }
        }
      }
    }
  }
  post { always { sh 'docker logout ghcr.io || true' } }
}
