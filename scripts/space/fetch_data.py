"""Fetch the index archive from a Hugging Face dataset repo and unpack it (Docker build).

    python scripts/space/fetch_data.py USER/REPO data

A private repo needs HF_TOKEN (on a Space: a build secret).
"""

from __future__ import annotations

import sys
import tarfile
from pathlib import Path

ARCHIVE = "index-data.tar.gz"


def download(repo: str) -> str:
    """The archive's local path, downloaded from the dataset repo (huggingface_hub)."""
    from huggingface_hub import hf_hub_download  # in the image (ml extra), not needed to test

    return str(hf_hub_download(repo_id=repo, filename=ARCHIVE, repo_type="dataset"))


def main() -> None:
    """Download and unpack into the data folder."""
    repo, data = sys.argv[1], Path(sys.argv[2])
    archive = download(repo)
    data.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(data, filter="data")  # no absolute paths or links out of data/
    print(f"unpacked {ARCHIVE} from datasets/{repo} into {data}")


if __name__ == "__main__":
    main()
