#!/usr/bin/env python3
"""Validate one downloaded TartanAir trajectory folder against data_type.md.

Checks file counts, shapes, dtypes and value ranges of RGB images, depth,
segmentation, optical flow + mask and the pose files, and does a physical
consistency check: the ground-truth optical flow of frame k->k+1 must match the
flow obtained by back-projecting depth_left[k] with the camera intrinsics and
moving it with pose_left[k], pose_left[k+1].

Usage: validate_data.py TRAJ_DIR      (e.g. /data/tartanair/endofworld/Hard/P006)
Prints "[validate] RESULT: PASS|FAIL".
"""
import glob
import os
import sys

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

FX = FY = 320.0
CX, CY = 320.0, 240.0
W, H = 640, 480
# NED body frame (x fwd, y right, z down) <- camera optical frame (x right, y down, z fwd)
R_BC = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], dtype=np.float64)

fails = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def pose_to_T(p):
    T = np.eye(4)
    T[:3, :3] = R.from_quat(p[3:7]).as_matrix()
    T[:3, 3] = p[:3]
    return T


def cam_T(p):
    """world <- optical camera transform from a NED pose line."""
    T = pose_to_T(p)
    Tc = np.eye(4)
    Tc[:3, :3] = T[:3, :3] @ R_BC
    Tc[:3, 3] = T[:3, 3]
    return Tc


def flow_from_depth(depth, p0, p1):
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    z = depth.astype(np.float64)
    X = np.stack([(u - CX) / FX * z, (v - CY) / FY * z, z, np.ones_like(z)], -1)
    T = np.linalg.inv(cam_T(p1)) @ cam_T(p0)
    Y = X @ T.T
    u1 = FX * Y[..., 0] / Y[..., 2] + CX
    v1 = FY * Y[..., 1] / Y[..., 2] + CY
    return np.stack([u1 - u, v1 - v], -1), Y[..., 2]


def main(traj):
    print(f"[validate] trajectory {traj}")
    imgs_l = sorted(glob.glob(os.path.join(traj, "image_left", "*_left.png")))
    poses_l = np.loadtxt(os.path.join(traj, "pose_left.txt"))
    n = len(imgs_l)
    print(f"[validate] {n} left images, pose_left.txt {poses_l.shape}")

    # poses
    check(poses_l.ndim == 2 and poses_l.shape[1] == 7, "pose_left.txt has 7 columns (tx ty tz qx qy qz qw)")
    check(poses_l.shape[0] == n, f"pose_left.txt has one pose per left image ({poses_l.shape[0]} == {n})")
    qn = np.linalg.norm(poses_l[:, 3:], axis=1)
    check(np.allclose(qn, 1, atol=1e-4), f"quaternions are unit (|q| in [{qn.min():.6f}, {qn.max():.6f}])")
    step = np.linalg.norm(np.diff(poses_l[:, :3], axis=0), axis=1)
    print(f"  info trajectory length {step.sum():.1f} m, step mean {step.mean():.3f} m, max {step.max():.3f} m")
    pr = os.path.join(traj, "pose_right.txt")
    if os.path.isfile(pr):
        poses_r = np.loadtxt(pr)
        # right camera is 0.25 m to the right (body +y) of the left camera
        base = []
        for a, b in zip(poses_l[:50], poses_r[:50]):
            Ta, Tb = pose_to_T(a), pose_to_T(b)
            base.append((np.linalg.inv(Ta) @ Tb)[:3, 3])
        base = np.mean(base, 0)
        check(np.allclose(base, [0, 0.25, 0], atol=1e-3), f"stereo baseline in body frame = {np.round(base, 4)} (expect [0, 0.25, 0])")

    # images
    for side in ("left", "right"):
        files = sorted(glob.glob(os.path.join(traj, f"image_{side}", f"*_{side}.png")))
        if not files:
            continue
        sample = files[:: max(1, len(files) // 10)]
        ok = all((im := cv2.imread(f, cv2.IMREAD_UNCHANGED)) is not None and im.shape == (H, W, 3) and im.dtype == np.uint8
                 for f in sample)
        check(ok, f"image_{side}: {len(files)} files, sampled {len(sample)} are 480x640x3 uint8 PNG")

    # depth
    for side in ("left", "right"):
        files = sorted(glob.glob(os.path.join(traj, f"depth_{side}", f"*_{side}_depth.npy")))
        if not files:
            continue
        d = np.load(files[len(files) // 2])
        check(d.shape == (H, W) and np.isfinite(d).all() and d.min() > 0,
              f"depth_{side}: {len(files)} files, {d.dtype} {d.shape}, range [{d.min():.2f}, {d.max():.1f}] m")

    # segmentation
    for side in ("left", "right"):
        files = sorted(glob.glob(os.path.join(traj, f"seg_{side}", f"*_{side}_seg.npy")))
        if not files:
            continue
        s = np.load(files[len(files) // 2])
        check(s.shape == (H, W) and s.dtype == np.uint8,
              f"seg_{side}: {len(files)} files, {s.dtype} {s.shape}, {len(np.unique(s))} distinct labels")

    # flow
    flows = sorted(glob.glob(os.path.join(traj, "flow", "*_flow.npy")))
    masks = sorted(glob.glob(os.path.join(traj, "flow", "*_mask.npy")))
    if masks:
        check(len(masks) == n - 1, f"flow masks: {len(masks)} files (expect {n - 1})")
    if flows:
        f0 = np.load(flows[0])
        check(f0.shape == (H, W, 2) and f0.dtype == np.float32, f"flow: {len(flows)} files, {f0.dtype} {f0.shape}")
        m0 = np.load(masks[0]) if masks else np.zeros((H, W), np.uint8)
        check(m0.dtype == np.uint8 and m0.shape == (H, W), f"flow mask {m0.dtype} {m0.shape}, {np.mean(m0 > 0) * 100:.1f}% masked")
        # physical consistency: flow == reprojection of depth with the poses
        depth_files = sorted(glob.glob(os.path.join(traj, "depth_left", "*_left_depth.npy")))
        epes = []
        for k in range(0, min(len(flows), len(depth_files) - 1), max(1, len(flows) // 10)):
            fk = np.load(flows[k])
            mk = np.load(masks[k]) if k < len(masks) else np.zeros((H, W), np.uint8)
            fp, z1 = flow_from_depth(np.load(depth_files[k]), poses_l[k], poses_l[k + 1])
            d = np.load(depth_files[k])
            valid = (mk == 0) & (d < 100) & (z1 > 0.1)
            epes.append(np.median(np.linalg.norm(fk - fp, axis=-1)[valid]))
        print(f"  info median end-point error flow vs depth+pose reprojection per sampled pair: {np.round(epes, 3)}")
        check(np.median(epes) < 0.5, f"GT flow consistent with depth + poses + intrinsics (median EPE {np.median(epes):.3f} px < 0.5)")

    print(f"[validate] {len(fails)} failed checks")
    print("[validate] RESULT: " + ("PASS" if not fails else "FAIL"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
