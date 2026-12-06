#!/usr/bin/env bash
# TartanAir tools replication demo (CPU only, headless, self-terminating).
#  1. download one small trajectory sample (endofworld/Hard/P006):
#     - seg_left + flow_mask of the env with the UPSTREAM download_training.py
#       (restricted to one env by a filtered download_training_zipfiles.txt)
#     - images/depth/flow of P006 only, extracted with HTTP range reads from the
#       same AirLab server (docker/fetch_trajectory.py)
#  2. validate the data (docker/validate_data.py)
#  3. execute TartanAir_Sample.ipynb headless (nbconvert) via a local Azure shim
#  4. evaluation tool (ATE/RPE/KITTI): upstream sample pair, GT vs GT,
#     perturbed GT, and a quick classical RGB-D / mono VO on the images.
# Data is cached in $DATA (mount a volume at /data to keep it).
set -u
DATA=${DATA:-/data/tartanair}
ENV=${TA_ENV:-endofworld}; LEVEL=${TA_LEVEL:-Hard}; TRAJ=${TA_TRAJ:-P006}
FLOW_FRAMES=${FLOW_FRAMES:-180}
SRC=/opt/tartanair_tools
OUT=${OUT:-/data/demo_out}
TD=$DATA/$ENV/$LEVEL/$TRAJ
mkdir -p "$DATA" "$OUT"
status=0
fail() { echo "[demo] FAIL: $*"; status=1; }

echo "[demo] ===== 1. download $ENV/$LEVEL/$TRAJ into $DATA ====="
W=$(mktemp -d); cp $SRC/download_training.py "$W"/
grep "^$ENV/$LEVEL/" $SRC/download_training_zipfiles.txt > "$W"/download_training_zipfiles.txt
( cd "$W" && python download_training.py --output-dir "$W" --seg --flow --only-mask --only-left \
     --only-$(echo $LEVEL | tr A-Z a-z) --workers 2 --unzip ) || fail "upstream download_training.py"
# keep only our trajectory from the env-wide zips
for d in seg_left flow; do
  if [ -d "$W/$ENV/$LEVEL/$TRAJ/$d" ]; then mkdir -p "$TD"; cp -rn "$W/$ENV/$LEVEL/$TRAJ/$d" "$TD"/; fi
done
ls "$W"/*.zip 2>/dev/null | xargs -r -n1 du -h
rm -rf "$W"
python /opt/demo/fetch_trajectory.py --env $ENV --level $LEVEL --traj $TRAJ \
   --types image_left,depth_left --output-dir "$DATA" || fail "fetch left"
python /opt/demo/fetch_trajectory.py --env $ENV --level $LEVEL --traj $TRAJ \
   --types image_right,depth_right,seg_right,flow_flow --max-frames $FLOW_FRAMES --output-dir "$DATA" || fail "fetch right/flow"
du -sh "$TD"; for d in "$TD"/*; do echo "  $(basename $d): $( [ -d $d ] && ls $d | wc -l || echo file)"; done

echo "[demo] ===== 2. validate data ====="
python /opt/demo/validate_data.py "$TD" | tee "$OUT/validate.log"
grep -q "RESULT: PASS" "$OUT/validate.log" || fail "data validation"

echo "[demo] ===== 3. run TartanAir_Sample.ipynb headless ====="
NB=$(mktemp -d)
cp $SRC/TartanAir_Sample.ipynb $SRC/seg_rgbs.txt "$NB"/
# only the sample selection differs from the original (the notebook picks
# env 0 / Easy / traj 1 of the full Azure container; we have one trajectory)
python - "$NB/TartanAir_Sample.ipynb" "$ENV" "$LEVEL" <<'EOF'
import sys, nbformat
p, env, level = sys.argv[1:]
nb = nbformat.read(p, 4)
for c in nb.cells:
    if c.cell_type == 'code':
        c.source = (c.source.replace("diff_level = 'Easy'", "diff_level = %r" % level)
                            .replace("env_ind = 0", "env_ind = envlist.index(%r)" % (env + '/'))
                            .replace("traj_ind = 1", "traj_ind = 0"))
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbformat.write(nb, p)
EOF
( cd "$NB" && TARTANAIR_LOCAL_ROOT="$DATA" PYTHONPATH=/opt/demo/azure_shim MPLBACKEND=Agg \
  jupyter nbconvert --to notebook --execute --ExecutePreprocessor.timeout=600 \
  --output executed.ipynb TartanAir_Sample.ipynb ) || fail "notebook execution"
if [ -f "$NB/executed.ipynb" ]; then
  python - "$NB/executed.ipynb" "$OUT" <<'EOF'
import sys, base64, nbformat
nb = nbformat.read(sys.argv[1], 4); out = sys.argv[2]; n = 0; err = 0
for c in nb.cells:
    for o in c.get('outputs', []):
        if o.output_type == 'stream': print('  nb> ' + o.text.rstrip().replace('\n', '\n  nb> '))
        if o.output_type == 'error': err += 1; print('  nb ERROR', o.ename, o.evalue)
        if 'data' in o and 'image/png' in o.data:
            n += 1; open('%s/notebook_fig%d.png' % (out, n), 'wb').write(base64.b64decode(o.data['image/png']))
print('[demo] notebook: %d figures saved to %s, %d errors' % (n, out, err))
sys.exit(1 if err or n < 4 else 0)
EOF
  [ $? -eq 0 ] || fail "notebook outputs"
  cp "$NB/executed.ipynb" "$OUT/TartanAir_Sample.executed.ipynb"
fi
rm -rf "$NB"

echo "[demo] ===== 4. evaluation tool (ATE / RPE / KITTI) ====="
echo "[demo] 4a. upstream example: evaluation/tartanair_evaluator.py (pose_gt.txt vs pose_est.txt, scale=True)"
( cd $SRC/evaluation && python tartanair_evaluator.py ) || fail "upstream tartanair_evaluator.py"
GT=$TD/pose_left.txt
python /opt/demo/perturb.py "$GT" "$OUT/pose_perturbed.txt"
python /opt/demo/rgbd_vo.py "$TD" "$OUT/pose_vo_rgbd.txt" || fail "rgbd vo"
python /opt/demo/rgbd_vo.py "$TD" "$OUT/pose_vo_mono.txt" --mono || fail "mono vo"
python /opt/demo/eval_trajectories.py "$GT" gt_vs_gt="$GT" perturbed="$OUT/pose_perturbed.txt" \
  vo_rgbd="$OUT/pose_vo_rgbd.txt" vo_mono="$OUT/pose_vo_mono.txt:scale" | tee "$OUT/eval.log" || fail "evaluation"
python - "$OUT/eval.log" <<'EOF' || fail "metric sanity"
import re, sys
r = {m.group(1): float(m.group(2)) for m in re.finditer(r"\[eval\] (\w+): ATE=([\d.eE+-]+)", open(sys.argv[1]).read())}
print('[demo] ATE summary:', r)
assert set(r) == {'gt_vs_gt', 'perturbed', 'vo_rgbd', 'vo_mono'}
assert r['gt_vs_gt'] < 1e-6, 'GT vs GT should give zero ATE'
assert r['perturbed'] > 1e-3 and r['vo_rgbd'] > 1e-3
EOF

echo "[demo] outputs in $OUT"
if [ $status -eq 0 ]; then echo "[demo] RESULT: PASS"; else echo "[demo] RESULT: FAIL"; fi
exit $status
