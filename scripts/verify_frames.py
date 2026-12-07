"""Fail loudly on a missing or duplicated frame. Exit 2 = bad frame set, 0 = clean."""

import argparse
import os
import re
import sys

PAT = re.compile(r"frame_(\d{6})\.png$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="public/out")
    ap.add_argument("--total", type=int, required=True, help="expected frame count (index 0..total-1)")
    args = ap.parse_args()

    seen = {}
    for name in os.listdir(args.dir) if os.path.isdir(args.dir) else []:
        m = PAT.match(name)
        if m:
            seen.setdefault(int(m.group(1)), 0)
            seen[int(m.group(1))] += 1

    missing = [i for i in range(args.total) if i not in seen]
    dupes = [i for i in seen if seen[i] > 1]

    if missing or dupes:
        if missing:
            print(f"MISSING {len(missing)} frames: {missing[:20]}{' ...' if len(missing) > 20 else ''}")
        if dupes:
            print(f"DUPLICATE frames: {dupes[:20]}")
        return 2

    print(f"OK {args.total} frames contiguous 0..{args.total - 1}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
