"""Convenience wrapper; equivalent to `flask --app wsgi seed-demo`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from careertrack import create_app  # noqa: E402

if __name__ == "__main__":
    create_app().cli.main(args=["seed-demo", *sys.argv[1:]], prog_name="seed_demo")
