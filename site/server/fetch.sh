#!/bin/sh
# Keeps /site equal to the branch "pages". The Git data stays in /repo, so the web server never sees it.
repo=${REPO_DIR:-/repo}/pages.git
site=${SITE_DIR:-/site}
[ -d "$repo" ] || git init -q --bare "$repo"
have=
while :; do
    if git --git-dir="$repo" fetch -q --depth 1 "$REPOSITORY" +refs/heads/pages:refs/heads/pages; then
        new=$(git --git-dir="$repo" rev-parse refs/heads/pages)
        if [ "$new" != "$have" ] && git --git-dir="$repo" --work-tree="$site" -c core.bare=false -c core.autocrlf=false reset -q --hard "$new"; then
            have=$new
            echo "website $have"
            git --git-dir="$repo" gc -q --prune=now     # the branch is replaced each time, drop the old files
        fi
    else
        echo "fetch failed, the site stays as it is"
    fi
    [ -n "$ONCE" ] && break
    sleep "${INTERVAL:-60}"
done
