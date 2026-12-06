#!/usr/bin/env python3
"""Fetch ONE TartanAir trajectory (or the first N frames of it) without
downloading the multi-GB per-environment zip archives.

The AirLab Ceph RGW mirror used by download_training.py supports HTTP range
requests, so we open each remote zip with a seekable HTTP file object and let
Python's zipfile extract only the members of the requested trajectory.

Usage:
  fetch_trajectory.py --env endofworld --level Hard --traj P000 \
      --types image_left,image_right,depth_left,seg_left,flow_flow,flow_mask \
      --max-frames 0 --output-dir /data/tartanair
"""
import argparse
import io
import os
import re
import sys
import time
import zipfile

import requests

BASE = ("https://airlab-cloud.andrew.cmu.edu:8080/swift/v1/"
        "AUTH_ac8533a83cff4d48bc8c608ad222d330/tartanair")


class HttpRangeFile(io.RawIOBase):
    """Read-only seekable file over HTTP range requests (with a small cache)."""

    def __init__(self, url, block=4 << 20):
        self.url = url
        self.sess = requests.Session()
        r = self.sess.head(url, timeout=60)
        r.raise_for_status()
        self.size = int(r.headers["Content-Length"])
        self.pos = 0
        self.block = block
        self.cache_start, self.cache = -1, b""
        self.bytes_fetched = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        if whence == 0:
            self.pos = off
        elif whence == 1:
            self.pos += off
        else:
            self.pos = self.size + off
        return self.pos

    def _get(self, start, end):
        for attempt in range(5):
            try:
                r = self.sess.get(self.url, headers={"Range": f"bytes={start}-{end - 1}"},
                                  timeout=120)
                r.raise_for_status()
                self.bytes_fetched += len(r.content)
                return r.content
            except Exception as e:  # noqa: BLE001
                print(f"  retry {attempt + 1}: {e}", file=sys.stderr)
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"range GET failed for {self.url}")

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        cs = self.cache_start
        if cs >= 0 and cs <= self.pos and self.pos + n <= cs + len(self.cache):
            out = self.cache[self.pos - cs:self.pos - cs + n]
        elif n >= self.block:
            out = self._get(self.pos, self.pos + n)
        else:
            end = min(self.size, self.pos + max(n, self.block))
            self.cache = self._get(self.pos, end)
            self.cache_start = self.pos
            out = self.cache[:n]
        self.pos += len(out)
        return out

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def frame_index(name):
    m = re.match(r"(\d{6})", os.path.basename(name))
    return int(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="endofworld")
    ap.add_argument("--level", default="Hard")
    ap.add_argument("--traj", default="P000")
    ap.add_argument("--types", default="image_left,image_right,depth_left,depth_right,"
                                       "seg_left,seg_right,flow_flow,flow_mask")
    ap.add_argument("--max-frames", type=int, default=0, help="0 = whole trajectory")
    ap.add_argument("--output-dir", default="/data/tartanair")
    ap.add_argument("--list-only", action="store_true")
    a = ap.parse_args()

    total = 0
    for t in a.types.split(","):
        url = f"{BASE}/{a.env}/{a.level}/{t}.zip"
        f = HttpRangeFile(url)
        zf = zipfile.ZipFile(io.BufferedReader(f, buffer_size=1 << 20))
        names = zf.namelist()
        trajs = sorted({n.split("/")[2] for n in names if n.count("/") >= 3})
        prefix = f"{a.env}/{a.level}/{a.traj}/"
        members = [n for n in names if n.startswith(prefix) and not n.endswith("/")]
        if a.max_frames > 0:
            members = [n for n in members
                       if frame_index(n) is None or frame_index(n) < a.max_frames]
        print(f"[fetch] {t}.zip: {f.size / 1e9:.3f} GB remote, trajectories {trajs}, "
              f"{len(members)} members of {a.traj} selected")
        if a.list_only:
            continue
        todo = [m for m in members if not os.path.isfile(os.path.join(a.output_dir, m))]
        for m in todo:
            zf.extract(m, a.output_dir)
        total += f.bytes_fetched
        print(f"[fetch]   extracted {len(todo)} new files ({f.bytes_fetched / 1e6:.1f} MB transferred)")
    print(f"[fetch] done, {total / 1e6:.1f} MB transferred in total")


if __name__ == "__main__":
    main()
