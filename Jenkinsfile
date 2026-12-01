// Jenkins pipeline for DonorLink: the same quality gates as GitHub Actions, run in the
// local Jenkins lab (github.com/Atemkeng23/jenkins-docker-setup).
// Jenkins uses the host's Docker daemon, so tool containers share the Jenkins volume with
// --volumes-from instead of mounting $WORKSPACE, and the smoke test joins a private network.
pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
        disableConcurrentBuilds()
    }

    environment {
        IMAGE       = "donorlink:jenkins-${env.BUILD_NUMBER}"
        NET         = "donorlink-ci-${env.BUILD_NUMBER}"
        TRIVY       = 'aquasec/trivy:0.76.2'
        HELM        = 'alpine/helm:4.3.2'
        KUBECONFORM = 'ghcr.io/yannh/kubeconform:v0.6.7'
        PROMTOOL    = 'prom/prometheus:v3.5.0'
        POSTGRES    = 'postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73'
    }

    stages {
        stage('Lint and test') {
            steps {
                sh '''
                    docker run --rm --volumes-from "$(hostname)" -w "$WORKSPACE" python:3.12-slim sh -c "
                      pip install --quiet --no-cache-dir -r requirements-dev.txt &&
                      ruff check . && ruff format --check . &&
                      pytest -q --junitxml=report.xml"
                '''
            }
            post {
                always {
                    junit 'report.xml'
                }
            }
        }

        stage('Validate chart and rules') {
            steps {
                sh '''
                    docker run --rm --volumes-from "$(hostname)" -w "$WORKSPACE" --entrypoint sh "$HELM" -c "
                      helm lint deploy/helm/donorlink --set image.tag=ci &&
                      helm template donorlink deploy/helm/donorlink --set image.tag=ci > rendered.yaml &&
                      helm template donorlink deploy/helm/donorlink -f deploy/helm/values-aks.yaml --set image.tag=ci >> rendered.yaml"
                    docker run --rm --volumes-from "$(hostname)" -w "$WORKSPACE" "$KUBECONFORM" \
                      -strict -summary -kubernetes-version 1.33.0 -schema-location default \
                      -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
                      rendered.yaml
                    docker run --rm --volumes-from "$(hostname)" -w "$WORKSPACE" --entrypoint promtool "$PROMTOOL" \
                      check rules deploy/helm/donorlink/rules/donorlink-rules.yaml
                '''
            }
        }

        stage('Build image') {
            steps {
                sh 'docker build -t "$IMAGE" .'
            }
        }

        stage('Scan with Trivy') {
            steps {
                sh '''
                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock "$TRIVY" \
                      image --no-progress --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 "$IMAGE"
                '''
            }
        }

        stage('Smoke test with PostgreSQL') {
            steps {
                sh '''
                    PASSWORD=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \\n')
                    docker network create "$NET"
                    docker run -d --name "db-$BUILD_NUMBER" --network "$NET" --network-alias db \
                      -e POSTGRES_DB=donorlink -e POSTGRES_USER=donorlink -e POSTGRES_PASSWORD="$PASSWORD" "$POSTGRES"
                    docker run -d --name "api-$BUILD_NUMBER" --network "$NET" --network-alias api \
                      -e DATABASE_URL="postgresql+psycopg://donorlink:$PASSWORD@db:5432/donorlink" "$IMAGE"
                    docker network connect "$NET" "$(hostname)"
                    bash scripts/smoke-test.sh http://api:8000
                '''
            }
            post {
                failure {
                    sh 'docker logs "api-$BUILD_NUMBER" || true'
                }
                always {
                    sh '''
                        docker network disconnect "$NET" "$(hostname)" || true
                        docker rm -f "api-$BUILD_NUMBER" "db-$BUILD_NUMBER" || true
                        docker network rm "$NET" || true
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker rmi "$IMAGE" || true'
        }
    }
}
