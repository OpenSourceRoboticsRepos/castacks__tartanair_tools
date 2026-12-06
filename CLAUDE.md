# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Toolkit for the **TartanAir** dataset (IROS 2020, "TartanAir: A Dataset to Push the Limits of Visual SLAM"): photo-realistic AirSim/Unreal trajectories with stereo RGB, depth, segmentation, optical flow and camera poses. The repo holds no SLAM method and no training code, only:

- `download_training.py` - downloader for the per-environment / per-difficulty zip archives listed in `download_training_zipfiles.txt` (`<env>/<Easy|Hard>/<type>_<cam>.zip <size GB>`, ~3 TB in total). Backends: AirLab Ceph RGW (default, boto3 unsigned, `airlab-cloud.andrew.cmu.edu:8080`), `--huggingface` (`theairlabcmu/tartanair`), `--cloudflare`. Filters: `--rgb/--depth/--seg/--flow`, `--only-easy/--only-hard`, `--only-left/--only-right`, `--only-flow/--only-mask`, `--unzip`. It has **no environment filter** and reads `download_training_zipfiles.txt` from the current directory (so a filtered copy of that file restricts it to one env).
- `data_type.md` - formats: 640x480 PNG RGB; depth `float32` .npy in metres (sky ~1e4); seg `uint8` .npy; flow `float32` HxWx2 + `uint8` mask (left camera only, k->k+1); `pose_left/right.txt` lines `tx ty tz qx qy qz qw` in the **NED** frame (x forward, y right, z down). Intrinsics fx=fy=320, cx=320, cy=240; stereo baseline 0.25 m.
- `TartanAir_Sample.ipynb` - Python 2 era notebook that lists/loads/visualises one trajectory from the Azure blob container `tartanair.blob.core.windows.net/tartanair-release1` (**dead**: DNS no longer resolves).
- `evaluation/` - `tartanair_evaluator.py` (`TartanAirEvaluator.evaluate_one_trajectory(gt, est, scale)` -> ATE, RPE (rot, trans), KITTI (rot, trans)); `evaluator_base.py` wraps `evaluate_ate_scale.py` (TUM ATE with optional Umeyama scale), `evaluate_rpe.py` (TUM RPE), `evaluate_kitti.py` (KITTI segment metric); `trajectory_transform.py` shifts both trajectories to start at the origin (the NED<->camera conversion is commented out, so estimates must be given in the same NED body convention as the GT); `pose_gt.txt`/`pose_est.txt` are a bundled example pair. `scale=True` is the monocular track.
- `download_cvpr_slam_test.txt` - CVPR 2020 SLAM challenge test data URLs.

## Commands

```bash
pip install boto3 colorama numpy scipy opencv-python matplotlib
python download_training.py --output-dir OUT --rgb --only-left --only-easy --unzip   # whole dataset subset, GBs!
cd evaluation && python tartanair_evaluator.py                                        # bundled example
```

## Docker (replication)

Files added for the replication (untracked): `Dockerfile`, `.dockerignore`, `CLAUDE.md`, `docker/`.

```bash
docker build --progress=plain -t osrr/castacks__tartanair_tools:demo .
docker run --rm --name osrr_tartanair -v /path/to/cache:/data osrr/castacks__tartanair_tools:demo
```

`docker/run_demo.sh` (default CMD, CPU only) does:
1. Download `endofworld/Hard/P006` (346 frames): seg_left + flow_mask via the **upstream** `download_training.py` (filtered zip list, `--unzip`); image/depth left (all frames), image/depth/seg right and flow (first `FLOW_FRAMES`=180) via `docker/fetch_trajectory.py`, which opens the remote zips with HTTP range requests and extracts only that trajectory (~0.9 GB transferred instead of ~10 GB of env zips).
2. `docker/validate_data.py` - counts, shapes, dtypes, unit quaternions, stereo baseline, and GT flow == reprojection of depth with poses/intrinsics.
3. Runs `TartanAir_Sample.ipynb` with `jupyter nbconvert --execute` on a copy (kernel set to python3; env/difficulty/trajectory selection patched) with `docker/azure_shim/` standing in for `azure.storage.blob.ContainerClient` over the local folder (`TARTANAIR_LOCAL_ROOT`). Figures are saved to `/data/demo_out`.
4. Evaluation tool: upstream example, then `docker/eval_trajectories.py` on GT vs GT, `docker/perturb.py` (random-walk noise) and `docker/rgbd_vo.py` (ORB + PnP on GT depth; `--mono` essential-matrix VO evaluated with scale=True).

Ends with `[demo] RESULT: PASS|FAIL`. Env vars: `TA_ENV`, `TA_LEVEL`, `TA_TRAJ`, `FLOW_FRAMES`, `DATA`, `OUT`.
