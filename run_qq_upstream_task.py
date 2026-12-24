"""Run the independent QQ upstream (existing NTQQ refresh) from a windowless scheduled task."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if not (root / "qq_wechat_reader").is_dir():
        root = root.parent
    sys.path.insert(0, str(root))
    from qq_wechat_reader.cli import load_settings
    from qq_wechat_reader.qq_upstream import run_qq_upstream

    run_qq_upstream(load_settings(args.config), once=args.once)


if __name__ == "__main__":
    main()
