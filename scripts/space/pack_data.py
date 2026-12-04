"""Pack the built index into one archive for a Hugging Face dataset repo.

    uv run python scripts/space/pack_data.py                     # writes dist/index-data.tar.gz
    uv run python scripts/space/pack_data.py --upload USER/REPO   # and uploads it (needs a token)

The archive holds data/index (BM25 + index manifest), data/qdrant (dense vectors) and
data/processed (the chunks). The Docker build fetches it with fetch_data.py when built with
--build-arg HF_DATA_REPO=USER/REPO. Rebuild and re-upload it after `mlrag index`.
"""

from __future__ import annotations

import argparse
import hashlib
import tarfile
from pathlib import Path

PARTS = ("index", "qdrant", "processed")
ARCHIVE = "index-data.tar.gz"


def pack(data: Path, out: Path) -> Path:
    """Write the archive; skip Qdrant's lock file."""
    out.mkdir(parents=True, exist_ok=True)
    target = out / ARCHIVE
    with tarfile.open(target, "w:gz") as tar:
        for part in PARTS:
            folder = data / part
            if not folder.is_dir():
                raise SystemExit(f"missing {folder}: run mlrag index first")
            tar.add(folder, arcname=part, filter=lambda t: None if t.name.endswith(".lock") else t)
    return target


def main() -> None:
    """Pack, then upload when asked."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("dist"))
    parser.add_argument("--upload", metavar="REPO", help="a Hugging Face dataset repo id")
    args = parser.parse_args()
    target = pack(args.data, args.out)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()[:16]
    print(f"{target}: {target.stat().st_size / 2**20:.1f} MiB, sha256 {digest}")
    if args.upload:
        from huggingface_hub import HfApi

        api = HfApi()
        api.create_repo(args.upload, repo_type="dataset", private=True, exist_ok=True)
        api.upload_file(
            path_or_fileobj=target, path_in_repo=ARCHIVE, repo_id=args.upload, repo_type="dataset"
        )
        print(f"uploaded to datasets/{args.upload}")


if __name__ == "__main__":
    main()
