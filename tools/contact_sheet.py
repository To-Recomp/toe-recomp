#!/usr/bin/env python3
"""Tiles up to 12 screenshots (`PREFIX<frame>.png` from --shot-every) into one 3x4 picture to read a long run at a glance.

  tools/contact_sheet.py "/var/tmp/run/d*.png" sheet.png [STEP]     # every STEP-th picture, in frame order
"""
import glob
import sys

from PIL import Image

pattern, out = sys.argv[1], sys.argv[2]
step = int(sys.argv[3]) if len(sys.argv) > 3 else 1
files = sorted(glob.glob(pattern), key=lambda f: int("".join(c for c in f.split("/")[-1] if c.isdigit()) or 0))[::step][:12]
sheet = Image.new("RGB", (960, 816))
for i, f in enumerate(files):
    sheet.paste(Image.open(f).convert("RGB").resize((320, 204)), ((i % 3) * 320, (i // 3) * 204))
sheet.save(out)
print(len(files), "pictures:", files[0] if files else "-", files[-1] if files else "-")
