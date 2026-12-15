"""Build the test report from pytest's report.json and POST it to the receiver.

Runs in CI after the tests (pass OR fail). Uses only the standard library.

Environment variables:
  RECEIVER_URL      Full receiver URL (Jenkins: http://host.docker.internal:5001/report)
  PC_TAILSCALE_IP   Used only if RECEIVER_URL is not set
  RECEIVER_SECRET   Shared bearer token expected by the receiver
  RECEIVER_PORT     (optional) default 5001
  TEST_JOB_RESULT   (optional) result of the test job: success/failure/cancelled
  REPORT_FILE       (optional) path to pytest json report, default report.json
  DRY_RUN           (optional) if "1", print the payload instead of sending it
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request


def build_payload() -> dict:
    path = os.environ.get("REPORT_FILE", "report.json")
    pytest_data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            pytest_data = json.load(f)

    summary = pytest_data.get("summary", {})
    tests = []
    for item in pytest_data.get("tests", []):
        outcome = item.get("outcome")
        message = None
        if outcome in ("failed", "error"):
            # failure can happen in setup, call or teardown
            for phase in ("call", "setup", "teardown"):
                stage = item.get(phase) or {}
                if stage.get("outcome") == "failed":
                    crash = stage.get("crash") or {}
                    message = crash.get("message") or stage.get("longrepr")
                    break
        tests.append({"name": item.get("nodeid"), "result": outcome, "failure_message": message})

    total = summary.get("total", 0)
    passed = summary.get("passed", 0)
    failed = summary.get("failed", 0) + summary.get("error", 0)

    # "passed" only if tests really ran, none failed, and the test job succeeded
    job_result = os.environ.get("TEST_JOB_RESULT", "")
    ok = total > 0 and failed == 0 and job_result in ("", "success")

    env = os.environ.get
    return {
        # GitHub Actions names first, Jenkins names as fallback
        "repository": env("GITHUB_REPOSITORY") or env("GIT_URL"),
        "branch": env("GITHUB_REF_NAME") or env("GIT_BRANCH"),
        "commit_sha": env("GITHUB_SHA") or env("GIT_COMMIT"),
        "run_id": env("GITHUB_RUN_ID") or env("BUILD_NUMBER"),
        "run_number": env("GITHUB_RUN_NUMBER") or env("BUILD_NUMBER"),
        "run_attempt": env("GITHUB_RUN_ATTEMPT"),
        "job_name": env("JOB_NAME"),
        "agent_name": env("NODE_NAME"),
        "build_url": env("BUILD_URL"),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "status": "passed" if ok else "failed",
        },
        "tests": tests,
    }


def main() -> int:
    payload = build_payload()
    print(json.dumps(payload, indent=2))
    if os.environ.get("DRY_RUN") == "1":
        return 0

    secret = os.environ.get("RECEIVER_SECRET", "fa23-bai-012")  # same default as the receiver
    url = os.environ.get("RECEIVER_URL") or (
        f"http://{os.environ['PC_TAILSCALE_IP']}:{os.environ.get('RECEIVER_PORT', '5001')}/report"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {secret}"},
        method="POST",
    )
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                print(f"Report delivered to {url}: HTTP {resp.status}")
                return 0
        except urllib.error.HTTPError as e:
            print(f"Attempt {attempt}: receiver answered HTTP {e.code}")
            if e.code in (400, 401):
                return 1  # retrying will not help
        except Exception as e:  # connection refused, timeout, ...
            print(f"Attempt {attempt}: could not reach {url}: {e}")
        time.sleep(3)
    print("Report could NOT be delivered. Is the receiver running on port 5001?")
    return 1


if __name__ == "__main__":
    sys.exit(main())