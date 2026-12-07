import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

_raw_target = os.getenv("TARGET_REPOSITORY")
if not _raw_target:
    raise ValueError("TARGET_REPOSITORY is not set in .env")

TARGET_REPO = Path(_raw_target).expanduser().resolve()

if not TARGET_REPO.is_dir():
    raise FileNotFoundError(
        f"TARGET_REPOSITORY does not exist or is not a directory: {TARGET_REPO}"
    )