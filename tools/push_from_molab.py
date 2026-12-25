"""Push files from a molab (or any) notebook to GitHub with ordinary git commands.

The token is passed to git through an environment variable. It is never written
to a file, a URL or the output. Type it into a password box, never into a cell.
"""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

SECRET = re.compile(rb"hf_[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|PRIVATE KEY-----")
MAX_MB = 20


def push_to_github(token, repo, files, message, folder="", branch="main",
                   name="sefat101", email="142144068+sefat101@users.noreply.github.com", url=None):
    """repo: "owner/name". files: list of paths. folder: where to put them in the repo."""
    token = token.strip()
    if not token:
        raise ValueError("Type your GitHub token into the password box first.")
    files = [Path(f) for f in files]
    for f in files:                                    # check everything before touching GitHub
        if f.stat().st_size > MAX_MB * 1e6:
            raise ValueError(f"{f.name} is over {MAX_MB} MB. Put data and checkpoints on Hugging Face.")
        if SECRET.search(f.read_bytes()) or token.encode() in f.read_bytes():
            raise ValueError(f"{f.name} seems to contain a token or key. Remove it first.")

    with tempfile.TemporaryDirectory() as tmp:
        ask = Path(tmp, "ask.sh")                      # git runs this to ask for the login
        ask.write_text('#!/bin/sh\ncase "$1" in Username*) echo x-access-token;; *) echo "$PUSH_TOKEN";; esac\n')
        ask.chmod(0o700)
        env = {**os.environ, "GIT_ASKPASS": str(ask), "PUSH_TOKEN": token, "GIT_TERMINAL_PROMPT": "0"}
        work = Path(tmp, "repo")

        def git(*args, cwd=work):
            done = subprocess.run(["git", "-c", "credential.helper=", *args], cwd=cwd, env=env,
                                  capture_output=True, text=True)
            text = (done.stdout + done.stderr).replace(token, "[hidden]").strip()
            if done.returncode:
                raise RuntimeError(f"git {args[0]} failed:\n{text}")
            return text

        git("clone", "--depth", "1", "--branch", branch, url or f"https://github.com/{repo}.git", str(work), cwd=tmp)
        target = work / folder
        target.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, target / f.name)
        git("add", "--", *[str((target / f.name).relative_to(work)) for f in files])
        if not git("status", "--porcelain", "--untracked-files=no"):
            return "Nothing changed, so nothing was pushed."
        git("-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-m", message)
        git("push", "origin", branch)
        return f"Pushed {len(files)} file(s) as commit {git('rev-parse', '--short', 'HEAD')}."
