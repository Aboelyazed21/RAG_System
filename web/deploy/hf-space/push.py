"""Create the Space (if it does not exist) and upload this project to it.

    pip install huggingface_hub
    HF_TOKEN=hf_xxx python web/deploy/hf-space/push.py --repo <user>/aidm-advisor

The token is read from the environment and never printed or written to disk.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # the project root
BUNDLE = Path(__file__).resolve().parent            # web/deploy/hf-space


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="<user>/<space-name>")
    ap.add_argument("--private", action="store_true")
    args = ap.parse_args()

    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if not token:
        print("HF_TOKEN is not set", file=sys.stderr)
        return 2

    from huggingface_hub import HfApi
    api = HfApi(token=token)
    who = api.whoami()
    print("signed in as", who.get("name"))

    api.create_repo(repo_id=args.repo, repo_type="space", space_sdk="docker",
                    private=args.private, exist_ok=True)
    print("space ready:", args.repo)

    # the Space repo root needs the Dockerfile and the Space README at the top
    readme = (BUNDLE / "README.md").read_text(encoding="utf-8")
    api.upload_file(path_or_fileobj=readme.encode(), path_in_repo="README.md",
                    repo_id=args.repo, repo_type="space")
    api.upload_file(path_or_fileobj=(ROOT / "web/Dockerfile").read_bytes(),
                    path_in_repo="Dockerfile", repo_id=args.repo, repo_type="space")

    ignore = ["**/__pycache__/**", "**/*.pyc", "web/.venv/**", ".git/**"]
    for sub in ("csc4103", "data", "web"):
        api.upload_folder(folder_path=str(ROOT / sub), path_in_repo=sub,
                          repo_id=args.repo, repo_type="space", ignore_patterns=ignore)
        print("uploaded", sub)

    print("done. the Space builds on its own; url: https://huggingface.co/spaces/" + args.repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
