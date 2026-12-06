#!/usr/bin/env python3
"""Run the upstream TartanAirEvaluator (evaluation/tartanair_evaluator.py,
ATE / RPE / KITTI metrics) on several estimated trajectories vs one GT file.

Usage: eval_trajectories.py GT_POSE_TXT NAME=EST_TXT[:scale] [NAME=EST_TXT ...]
Writes nothing; prints one line per trajectory:
  [eval] NAME: ATE=.. m  RPE(rot)=.. RPE(trans)=..  KITTI(rot)=.. KITTI(trans)=..
"""
import sys

sys.path.insert(0, "/opt/tartanair_tools/evaluation")
from tartanair_evaluator import TartanAirEvaluator  # noqa: E402


def main(gt, specs):
    ev = TartanAirEvaluator()
    out = {}
    for spec in specs:
        name, path = spec.split("=", 1)
        scale = path.endswith(":scale")
        path = path[:-6] if scale else path
        print(f"[eval] --- {name} ({path}, scale={scale})")
        r = ev.evaluate_one_trajectory(gt, path, scale=scale)
        out[name] = r
        print(f"[eval] {name}: ATE={r['ate_score']:.4f} m  RPE(rot)={r['rpe_score'][0]:.4f} RPE(trans)={r['rpe_score'][1]:.4f}  "
              f"KITTI(rot)={r['kitti_score'][0]:.5f} KITTI(trans)={r['kitti_score'][1]:.5f}")
    return out


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
