#!/usr/bin/env bash
# Deploys the tip of origin/prod on the VM. Run by the GitHub Actions "Deploy" workflow,
# whose SSH key is locked to this script in ~/.ssh/authorized_keys (see DEPLOY.md).
# Safe to run by hand: ~/marketwatch/deploy/deploy.sh
#
# Everything lives in main() so bash reads the whole script before running it:
# the git checkout below can replace this file while it is running.
set -euo pipefail

main() {
    local repo_dir branch api was_running
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    branch="${DEPLOY_BRANCH:-prod}"
    api="http://localhost:5000"
    cd "$repo_dir"

    # The scraper and /controls settings live in memory, so a redeploy stops the scraper.
    # Remember whether it was running so we can start it again afterwards.
    was_running=no
    if curl -fsS --max-time 5 "$api/filings/status" 2>/dev/null | grep -q '"is_active":true'; then
        was_running=yes
    fi

    echo "==> Fetching origin/$branch"
    git fetch --prune origin "$branch"
    # Make the VM match the branch exactly; untracked files such as .env are kept.
    git checkout --force -B "$branch" "origin/$branch"
    echo "==> Deploying $(git rev-parse --short HEAD): $(git log -1 --format=%s)"

    sudo docker compose --profile backend up -d --build --remove-orphans

    echo "==> Waiting for the backend to report healthy"
    local healthy=no
    for _ in $(seq 1 30); do
        if curl -fsS --max-time 2 "$api/health" >/dev/null 2>&1; then
            healthy=yes
            break
        fi
        sleep 2
    done

    if [ "$healthy" != yes ]; then
        echo "!! Backend did not become healthy. Recent logs:" >&2
        sudo docker compose --profile backend logs --tail 50 backend >&2
        return 1
    fi
    echo "==> Healthy"

    if [ "$was_running" = yes ]; then
        echo "==> Restarting the scraper (it was running before the deploy)"
        curl -fsS --max-time 10 -X POST "$api/filings/start"
        echo
    fi

    sudo docker image prune -f >/dev/null
    echo "==> Done"
}

main "$@"
