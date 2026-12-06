#!/usr/bin/env python3
"""Minimal classical frame-to-frame visual odometry on a TartanAir trajectory
(replication helper; NOT part of the paper, which benchmarks ORB-SLAM/DSO).

ORB features (OpenCV) are matched between consecutive left images, lifted to
3D with depth_left[k] and the intrinsics from data_type.md, and the motion to
frame k+1 is solved with PnP + RANSAC. Poses are chained, converted from the
camera optical frame to the NED body frame used by pose_left.txt and written
as 'tx ty tz qx qy qz qw' lines, one per image (the format the evaluation tool
expects).

  --mono : ignore depth scale (monocular-style: essential matrix, unit-length
           steps), to be evaluated with scale=True.

Usage: rgbd_vo.py TRAJ_DIR OUT_POSE_TXT [--mono]
"""
import glob
import os
import sys

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

K = np.array([[320.0, 0, 320.0], [0, 320.0, 240.0], [0, 0, 1]])
R_BC = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], dtype=np.float64)


def main(traj, out, mono=False):
    imgs = sorted(glob.glob(os.path.join(traj, "image_left", "*_left.png")))
    depths = sorted(glob.glob(os.path.join(traj, "depth_left", "*_left_depth.npy")))
    orb = cv2.ORB_create(3000)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    T_wc = np.eye(4)
    T_last = np.eye(4)
    poses = [T_wc.copy()]
    prev = cv2.imread(imgs[0], cv2.IMREAD_GRAYSCALE)
    kp0, des0 = orb.detectAndCompute(prev, None)
    fails = 0
    inl = []
    for k in range(1, len(imgs)):
        cur = cv2.imread(imgs[k], cv2.IMREAD_GRAYSCALE)
        kp1, des1 = orb.detectAndCompute(cur, None)
        T_rel = None  # maps points of frame k-1 into frame k
        if des0 is not None and des1 is not None:
            m = bf.match(des0, des1)
            p0 = np.float32([kp0[x.queryIdx].pt for x in m])
            p1 = np.float32([kp1[x.trainIdx].pt for x in m])
            if mono and len(m) >= 8:
                E, msk = cv2.findEssentialMat(p0, p1, K, cv2.RANSAC, 0.999, 1.0)
                if E is not None and E.shape == (3, 3):
                    n, Rm, t, msk = cv2.recoverPose(E, p0, p1, K, mask=msk)
                    if n >= 15:
                        T_rel = np.eye(4)
                        T_rel[:3, :3] = Rm
                        T_rel[:3, 3] = t.ravel()  # unit length, scale unknown
                        inl.append(n)
            elif not mono and len(m) >= 6:
                d = np.load(depths[k - 1])
                u = np.clip(p0[:, 0].round().astype(int), 0, 639)
                v = np.clip(p0[:, 1].round().astype(int), 0, 479)
                z = d[v, u].astype(np.float64)
                ok = z < 80
                X = np.stack([(p0[:, 0] - K[0, 2]) / K[0, 0] * z, (p0[:, 1] - K[1, 2]) / K[1, 1] * z, z], -1)
                if ok.sum() >= 6:
                    res, rvec, tvec, idx = cv2.solvePnPRansac(X[ok], p1[ok].astype(np.float64), K, None,
                                                              reprojectionError=2.0, iterationsCount=200)
                    if res and idx is not None and len(idx) >= 15:
                        T_rel = np.eye(4)
                        T_rel[:3, :3] = cv2.Rodrigues(rvec)[0]
                        T_rel[:3, 3] = tvec.ravel()
                        inl.append(len(idx))
        if T_rel is None:  # constant-velocity fallback
            fails += 1
            T_rel = T_last
        T_last = T_rel
        T_wc = T_wc @ np.linalg.inv(T_rel)
        poses.append(T_wc.copy())
        kp0, des0 = kp1, des1

    with open(out, "w") as f:
        for T in poses:
            Rb = R_BC @ T[:3, :3] @ R_BC.T
            tb = R_BC @ T[:3, 3]
            q = R.from_matrix(Rb).as_quat()
            f.write(" ".join("%.9e" % x for x in list(tb) + list(q)) + "\n")
    print(f"[vo] {'mono' if mono else 'rgbd-pnp'}: {len(poses)} poses written to {out}; "
          f"{fails} frames fell back to constant velocity; median inliers {int(np.median(inl)) if inl else 0}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--mono" in sys.argv[3:])
