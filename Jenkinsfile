// CI pipeline for the Assignment Submission Portal (CSC418 Assignment 3, FA23-BAI-012).
// Runs only on the "docker" agent (100.75.248.59); the controller has 0 executors.
pipeline {
    agent { label 'fa23-bai-012-linux' }

    options {
        skipDefaultCheckout(true)   // checkout happens in its own stage below
        buildDiscarder(logRotator(numToKeepStr: '30'))
    }

    triggers {
        pollSCM('H/2 * * * *')      // check GitHub for new commits every ~2 minutes
    }

    environment {
        // The agent is a plain machine (not a container), so host.docker.internal doesn't exist there.
        // Send straight to the PC running backend/reciever.py: its Tailscale IP (run `tailscale ip -4` on the PC).
        RECEIVER_URL = 'http://100.125.194.102:5001/report'
    }

    stages {
        stage('Checkout') {
            steps {
                script {
                    // explicit checkout doesn't export GIT_* vars; copy them so the report has them
                    def scmVars = checkout scm
                    env.GIT_URL = scmVars.GIT_URL
                    env.GIT_BRANCH = scmVars.GIT_BRANCH
                    env.GIT_COMMIT = scmVars.GIT_COMMIT
                }
            }
        }

        stage('Environment Check') {
            steps {
                sh '''
                    echo "Job name     : $JOB_NAME"
                    echo "Build number : $BUILD_NUMBER"
                    echo "Agent name   : $NODE_NAME"
                    echo "Workspace    : $WORKSPACE"
                    echo "Host         : $(hostname)"
                    echo "Commit       : $GIT_COMMIT"
                '''
            }
        }

        stage('Install Dependencies') {
            steps {
                // installs uv for the agent user if missing; uv also downloads Python 3.13 if needed
                sh '''
                    export PATH="$HOME/.local/bin:$PATH"
                    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
                    uv --version
                    uv sync --frozen
                '''
            }
        }

        stage('Test') {
            steps {
                // A failing test marks the build FAILED but lets the next stages run,
                // so the report is still generated, archived and sent.
                catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                    sh '''
                        export PATH="$HOME/.local/bin:$PATH"
                        uv run pytest -v --json-report --json-report-file=report.json --junitxml=junit.xml
                    '''
                }
            }
        }

        stage('Generate Report') {
            steps {
                sh '''
                    export PATH="$HOME/.local/bin:$PATH"
                    DRY_RUN=1 uv run python scripts/send_report.py > test-report.json
                    cat test-report.json
                '''
            }
        }

        stage('Archive Artifacts') {
            steps {
                junit allowEmptyResults: true, testResults: 'junit.xml'
                archiveArtifacts artifacts: 'test-report.json, report.json, junit.xml',
                                 allowEmptyArchive: true, fingerprint: true
            }
        }

        stage('Send Report') {
            steps {
                sh '''
                    export PATH="$HOME/.local/bin:$PATH"
                    uv run python scripts/send_report.py
                '''
            }
        }
    }
}
