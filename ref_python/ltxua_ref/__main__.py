"""__main__.py — Entrypoint for `python -m ref_python.ltxua_ref`."""

import sys

from .cli import run_cli

if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
