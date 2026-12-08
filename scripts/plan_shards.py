"""Split the frame range into contiguous shards sized to a wall-clock budget.

The probe render measures real seconds-per-frame on the runner, so shard count is
locked to a measurement instead of a guess.
"""

import argparse
import json
import math


def build_plan(total, per_frame, budget, max_shards):
    per_shard = max(1, int(budget / per_frame))
    shards = max(1, math.ceil(total / per_shard))
    shards = min(shards, max_shards, total)
    size = math.ceil(total / shards)

    plan = []
    start = 0
    shard_id = 0
    while start < total:
        end = min(start + size - 1, total - 1)
        plan.append({"id": shard_id, "start": start, "end": end,
                     "frames": end - start + 1})
        start = end + 1
        shard_id += 1
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", type=float, required=True,
                    help="wall-clock seconds the probe render took")
    ap.add_argument("--probe-frames", type=int, default=2)
    ap.add_argument("--total", type=int, required=True)
    ap.add_argument("--budget", type=int, default=8400,
                    help="seconds of rendering per shard (default 140 min)")
    ap.add_argument("--max-shards", type=int, default=20)
    args = ap.parse_args()

    per_frame = max(args.probe / max(args.probe_frames, 1), 0.01)
    plan = build_plan(args.total, per_frame, args.budget, args.max_shards)
    covered = sum(shard["frames"] for shard in plan)
    if covered != args.total:
        raise SystemExit(f"plan covers {covered} of {args.total} frames")

    print(json.dumps(plan))


if __name__ == "__main__":
    main()
