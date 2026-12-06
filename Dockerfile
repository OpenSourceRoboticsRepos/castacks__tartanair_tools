# TartanAir tools (IROS 2020, "TartanAir: A Dataset to Push the Limits of Visual SLAM")
# Replication image: downloader, data validation, sample notebook, ATE/RPE/KITTI evaluation.
# CPU only, no GPU needed.
#
# Build:
#   docker build --progress=plain -t osrr/castacks__tartanair_tools:demo .
# Run the full demo (downloads ~0.8 GB of one trajectory, endofworld/Hard/P006,
# cached in the mounted volume; prints "[demo] RESULT: PASS|FAIL"):
#   docker run --rm --name osrr_tartanair -v /path/to/cache:/data osrr/castacks__tartanair_tools:demo
# Options (-e): TA_ENV, TA_LEVEL, TA_TRAJ (default endofworld/Hard/P006), FLOW_FRAMES (180).
# Only the evaluation tool on the bundled sample poses:
#   docker run --rm osrr/castacks__tartanair_tools:demo bash -c "cd evaluation && python tartanair_evaluator.py"
FROM python:3.10-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends unzip libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
      numpy==1.26.4 scipy==1.11.4 matplotlib==3.8.4 opencv-python-headless==4.9.0.80 \
      boto3==1.34.162 colorama==0.4.6 requests==2.32.3 huggingface_hub==0.24.7 \
      nbformat==5.10.4 nbconvert==7.16.4 ipykernel==6.29.5 jupyter_client==8.6.2 \
    && python -m ipykernel install --name python3

COPY . /opt/tartanair_tools
RUN mkdir -p /opt/demo && cp -r /opt/tartanair_tools/docker/* /opt/demo/ && chmod +x /opt/demo/*.sh

WORKDIR /opt/tartanair_tools
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg
CMD ["/opt/demo/run_demo.sh"]
