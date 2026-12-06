#!/usr/bin/env python3
"""Make a 'noisy estimate' from a GT pose file: chain the GT relative motions
with random-walk noise (1 cm / 0.2 deg per frame, seeded). Usage: perturb.py GT OUT"""
import sys

import numpy as np
from scipy.spatial.transform import Rotation as R

gt = np.loadtxt(sys.argv[1])
rng = np.random.default_rng(0)
T = [np.eye(4) for _ in gt]
for i, p in enumerate(gt):
    T[i][:3, :3] = R.from_quat(p[3:]).as_matrix()
    T[i][:3, 3] = p[:3]
est = [T[0].copy()]
for i in range(1, len(T)):
    rel = np.linalg.inv(T[i - 1]) @ T[i]
    N = np.eye(4)
    N[:3, :3] = R.from_rotvec(rng.normal(0, np.deg2rad(0.2), 3)).as_matrix()
    N[:3, 3] = rng.normal(0, 0.01, 3)
    est.append(est[-1] @ rel @ N)
with open(sys.argv[2], "w") as f:
    for E in est:
        f.write(" ".join("%.9e" % x for x in list(E[:3, 3]) + list(R.from_matrix(E[:3, :3]).as_quat())) + "\n")
print(f"[perturb] {len(est)} poses -> {sys.argv[2]}")
