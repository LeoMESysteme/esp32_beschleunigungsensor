#!/usr/bin/env python3
"""Put the checked site from site/dist on the local branch "pages", as git-pages for Forgejo and GitHub Pages expect it.

    python site/publish.py [--push REMOTE]

The branch has a single commit without history, so its 30 MB do not pile up. Working tree, index and the current branch stay
as they are. Without --push nothing leaves this PC. site/build.ps1 -Publish builds and checks first.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, DIST, BRANCH = HERE.parent, HERE / "dist", "pages"


def git(*args, **environment):
    return subprocess.run(["git", *args], cwd=ROOT, env={**os.environ, **environment}, check=True, capture_output=True, encoding="utf8", stdin=subprocess.DEVNULL).stdout.strip()


def main():
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--push", metavar="REMOTE", help="replace the branch on this remote")
    remote = options.parse_args().push
    if not (DIST / "index.html").exists():
        sys.exit("site/dist is empty, run site/build.ps1 first")
    if remote and remote not in git("remote").splitlines():
        sys.exit(f"no remote named {remote}")
    (DIST / ".nojekyll").touch()                # GitHub Pages would otherwise run the files through Jekyll
    with tempfile.TemporaryDirectory() as folder:
        own = {"GIT_INDEX_FILE": str(Path(folder, "index"))}
        git("-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "--work-tree", str(DIST), "add", "--all", "--force", ".", **own)
        tree = git("write-tree", **own)
    commit = git("commit-tree", tree, "-m", f"Website of {git('rev-parse', '--short', 'HEAD')}")
    git("update-ref", f"refs/heads/{BRANCH}", commit)
    files = len(git("ls-tree", "-r", "--name-only", BRANCH).splitlines())
    print(f"branch {BRANCH}: {files} files, commit {commit[:7]}")
    if remote:
        # SKIP_CHECK: the pre-push hook builds the firmware, which this branch does not contain. check.py has run on the site.
        git("push", "--force", remote, f"refs/heads/{BRANCH}:refs/heads/{BRANCH}", SKIP_CHECK="1")
        print(f"pushed to {remote}")


if __name__ == "__main__":
    main()
