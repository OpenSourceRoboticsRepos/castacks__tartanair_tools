---
venue: IROS
year: 2020
repo: castacks__tartanair_tools
url: https://github.com/castacks/tartanair_tools
commit: 841584a
paper: "TartanAir: A Dataset to Push the Limits of Visual SLAM"
languages: Python, Jupyter Notebook
ros: none
upstream_docker: none
replication_files: CLAUDE.md, Dockerfile, .dockerignore, docker/run_demo.sh, docker/fetch_trajectory.py, docker/validate_data.py, docker/azure_shim/azure/storage/blob/__init__.py, docker/rgbd_vo.py, docker/perturb.py, docker/eval_trajectories.py
base_image: python:3.10-slim-bookworm
gpu_required: "no"
data: "downloaded endofworld/Hard/P006 from the AirLab RGW mirror (346 frames; ~0.9 GB transferred, 1.8 GB on disk: left RGB/depth/seg all frames, right RGB/depth/seg + flow first 180 frames, flow masks all)"
demo: download one trajectory (upstream downloader + ranged zip extraction), validate all data types incl. flow vs depth+pose reprojection, execute TartanAir_Sample.ipynb headless, run the ATE/RPE/KITTI evaluator on GT, perturbed GT and a quick ORB VO
run_command: docker build --progress=plain -t osrr/castacks__tartanair_tools:demo . && docker run --rm --name osrr_tartanair -v <cache>:/data osrr/castacks__tartanair_tools:demo
result: partial
result_detail: "P006 data validated (14/14 checks, GT flow = depth+pose reprojection, median EPE 0.000 px); notebook executed headless (4 figures, 0 errors); evaluator: GT vs GT ATE 0, perturbed ATE 0.576 m, ORB+PnP RGB-D VO ATE 0.175 m / KITTI trans 0.87%, mono VO (scale=True) ATE 6.32 m; paper's SLAM benchmark (ORB-SLAM/DSO etc.) not reproduced"
fixes: Azure container used by the notebook is gone (DNS fails) -> local azure.storage.blob shim + nbconvert on a copy with python3 kernel and env/level/traj selection; downloader has no env filter and env zips are GBs -> filtered download_training_zipfiles.txt for the upstream script plus HTTP-range partial zip extraction of one trajectory
image_size: 898 MB
build_minutes: 3
work_minutes: 35
date: "2026-12-06"
---

## Summary

`tartanair_tools` is the toolkit of the TartanAir dataset (downloader, data-format docs, an Azure sample notebook, and the trajectory evaluation tool with ATE / RPE / KITTI metrics). Everything in it runs CPU-only in a `python:3.10-slim` image. The demo downloads one small trajectory (`endofworld/Hard/P006`, 346 frames) without fetching the multi-GB environment zips, validates every data type (including a physical check that the ground-truth optical flow equals the reprojection of the depth map with the poses and intrinsics, exact to 0.000 px), executes the sample notebook headless (with a local stand-in for the dead Azure container), and runs the evaluation tool on the bundled example, GT vs GT, perturbed GT, and two quick classical ORB VO estimates. All parts PASS. The result is logged as **partial** because the paper's SLAM benchmark results (ORB-SLAM, DSO and similar run on the full dataset) depend on third-party SLAM systems and the full data, and were not reproduced.

## Repository

- HEAD 841584a (merge of PR #74, AirLab RGW fast downloader). Python scripts plus one notebook; no Dockerfile, no ROS, no deep learning.
- `download_training.py`: AirLab Ceph RGW (default, boto3 unsigned), Hugging Face, Cloudflare backends; filters by data type, difficulty, camera, flow/mask; no environment filter; reads `download_training_zipfiles.txt` from the current directory.
- `TartanAir_Sample.ipynb`: Python 2 kernel metadata; reads from `https://tartanair.blob.core.windows.net/tartanair-release1` via `azure.storage.blob.ContainerClient`.
- `evaluation/`: `tartanair_evaluator.py` + TUM ATE/RPE + KITTI reimplementation, bundled `pose_gt.txt`/`pose_est.txt` (734 poses).

## Steps

1. Read README, `data_type.md`, the downloader, the notebook and the evaluator. The notebook's Azure host no longer exists: `curl: Could not resolve host: tartanair.blob.core.windows.net`. The AirLab RGW endpoint works (HTTP 200, `accept-ranges: bytes`); Hugging Face also serves the zips.
2. Smallest unit the downloader can fetch is a whole env/difficulty zip of one type: e.g. `endofworld/Hard/image_left.zip` 1.5 GB, `flow_flow.zip` 6.4 GB (all 5 trajectories). To keep to one trajectory: wrote `docker/fetch_trajectory.py`, a seekable HTTP-range file object for Python's `zipfile` that extracts only the members of one trajectory (optionally the first N frames). Picked `endofworld/Hard/P006` (shortest trajectory, 346 frames, 97.6 m). Transfers: image_left 198 MB, depth_left 69 MB, image_right (180 frames) 210 MB, depth_right 75 MB, seg_right 2 MB, flow (180 frames) 610 MB.
3. The upstream downloader is still exercised: the demo runs `download_training.py --seg --flow --only-mask --only-left --only-hard --unzip` from a temp dir with a copy of `download_training_zipfiles.txt` filtered to `endofworld/Hard/` (2 files, 20 MB total), then keeps P006's `seg_left/` and `flow/*_mask.npy`.
4. `docker/validate_data.py`: file counts, PNG 480x640x3 uint8, depth float32 (note: `data_type.md` says 16-bit, actual files are float32), seg uint8, flow float32 HxWx2, mask uint8, pose file 7 columns / one per image / unit quaternions, left-right baseline [0, 0.25, 0] m in the body frame, and GT flow vs reprojection of depth_left[k] with pose_left[k], pose_left[k+1] and fx=fy=320, cx=320, cy=240 (NED->optical rotation): median EPE 0.000 px on 10 sampled pairs.
5. Notebook: `docker/azure_shim/azure/storage/blob/__init__.py` implements the `ContainerClient` calls the notebook uses (`walk_blobs`, `list_blobs`, `get_blob_client().download_blob().content_as_bytes()`) over a local directory. The demo runs `jupyter nbconvert --execute` on a copy with kernelspec set to python3 and three selection lines changed (`diff_level='Hard'`, `env_ind=envlist.index('endofworld/')`, `traj_ind=0`), because the local root holds one trajectory instead of the full container. Otherwise the notebook code runs unchanged under Python 3; `data_ind = 173` is why right/flow data are fetched for 180 frames.
6. Evaluation: the bundled example runs as is. `docker/eval_trajectories.py` calls `TartanAirEvaluator.evaluate_one_trajectory` for GT vs GT, a seeded random-walk perturbation of GT (`docker/perturb.py`, 1 cm / 0.2 deg per frame), and `docker/rgbd_vo.py`: ORB (3000 features) frame-to-frame matching + PnP-RANSAC with 3D points from GT depth (metric, scale=False), and a `--mono` essential-matrix variant with unit-length steps (scale=True, monocular track). VO poses are converted from the camera optical frame to the NED body convention of `pose_left.txt`, because `trajectory_transform.py` has the NED<->camera conversion commented out.
7. Build took about 3 min; first full run passed (data cache volume mounted, about 1 min with data already present).

## Result

```
[validate] 346 left images, pose_left.txt (346, 7)
  info trajectory length 97.6 m, step mean 0.283 m, max 0.482 m
  ok   stereo baseline in body frame = [0.   0.25 0.  ] (expect [0, 0.25, 0])
  ok   depth_left: 346 files, float32 (480, 640), range [1.24, 15528.0] m
  ok   seg_left: 346 files, uint8 (480, 640), 3 distinct labels
  ok   flow: 180 files, float32 (480, 640, 2)
  ok   flow mask uint8 (480, 640), 1.8% masked
  ok   GT flow consistent with depth + poses + intrinsics (median EPE 0.000 px < 0.5)
[validate] RESULT: PASS
  nb> [azure-shim] serving container 'tartanair-release1' from local dir /data/tartanair
  nb> Find 1 environments..
  nb> Find 346 left images in endofworld//Hard/P006/
  nb> Find 180 flow files in endofworld//Hard/P006/
  nb> Find 345 flow mask files in endofworld//Hard/P006/
[demo] notebook: 4 figures saved to /data/demo_out, 0 errors
[demo] 4a. upstream example: evaluation/tartanair_evaluator.py (pose_gt.txt vs pose_est.txt, scale=True)
{'ate_score': 0.8344983411575012, 'rpe_score': (0.029809097865270844, 1.2250113484356546), 'kitti_score': (0.07987194481751003, 0.05710317871475973)}
[vo] rgbd-pnp: 346 poses written; 0 frames fell back to constant velocity; median inliers 913
[vo] mono: 346 poses written; 0 frames fell back to constant velocity; median inliers 864
[eval] gt_vs_gt: ATE=0.0000 m  RPE(rot)=0.0000 RPE(trans)=0.0000  KITTI(rot)=0.00000 KITTI(trans)=0.00000
[eval] perturbed: ATE=0.5760 m  RPE(rot)=0.0782 RPE(trans)=1.0491  KITTI(rot)=0.21629 KITTI(trans)=0.03660
[eval] vo_rgbd: ATE=0.1752 m  RPE(rot)=0.0175 RPE(trans)=0.2822  KITTI(rot)=0.05279 KITTI(trans)=0.00869
[eval] vo_mono: ATE=6.3196 m  RPE(rot)=0.8315 RPE(trans)=10.7035  KITTI(rot)=2.42922 KITTI(trans)=0.54286
[demo] RESULT: PASS
```

The four notebook figures (left/right RGB, depth, segmentation, flow with and without mask for frame 173) were checked visually and look right.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/castacks__tartanair_tools.git
cd castacks__tartanair_tools
docker build --progress=plain -t osrr/castacks__tartanair_tools:demo .
docker run --rm --name osrr_tartanair \
  -v /data/ecervera/replication_scratch/castacks__tartanair_tools/data:/data/tartanair \
  -v /data/ecervera/replication_scratch/castacks__tartanair_tools/out:/data/demo_out \
  osrr/castacks__tartanair_tools:demo
```

Without the volumes it downloads about 0.9 GB into the container on each run. Use `-e TA_ENV=... -e TA_LEVEL=... -e TA_TRAJ=...` to choose another trajectory. Build log: `/data/ecervera/replication_scratch/castacks__tartanair_tools/build.log`; run log: `.../run1.log`.

## Limitations / notes

- partial: the paper's benchmark (ORB-SLAM, DSO and similar on the whole dataset, Easy/Hard) needs those third-party SLAM systems and terabytes of data; not reproduced. The VO here is only a cheap check that the evaluator handles real estimates. The mono VO is deliberately naive (unit step length, no scale propagation), which is why its scale-aligned ATE is large.
- The notebook runs from a local shim, not Azure (the container no longer exists). Three selection lines of a copy are patched; the tracked notebook is untouched.
- `data_type.md` describes depth as 16-bit; the files are float32.
- In-container fetching of the ranged trajectory was tested on the host with the same script (the container run reused the cache: 0 new files, about 1 MB of zip directory reads). The upstream downloader ran fresh inside the container.
- The output files in the mounted volumes are owned by root.
- CPU only; GPU not needed.
