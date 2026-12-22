#!/usr/bin/env python3
"""Prints `--press FRAME:BUTTON:HOLD` arguments for the headless runners (toe_ps1, toe_psp) to play a Tales game blindly.

  toe_ps1 ... $(tools/play_script.py --end 200000 --start 9700 --confirm circle --walk-from 80000 --seed 1)

Presses START at the given frames, then the confirm button every --every frames until --walk-from (dialogue, cutscenes, title menus), then a seeded
random walk (d-pad direction held, confirm now and then) that leads into random encounters. Same arguments give the same inputs, so a state
reached in a long run can be replayed and extended with extra --press options.
"""
import argparse
import random

p = argparse.ArgumentParser()
p.add_argument("--end", type=int, required=True, help="last frame")
p.add_argument("--start", type=int, nargs="*", default=[1250, 1450, 1650], help="frames where START is pressed (none: --start with no value)")
p.add_argument("--begin", type=int, help="first frame of the confirm presses (default: 200 frames after the last START)")
p.add_argument("--confirm", default="cross", help="confirm button (circle on the Japanese PlayStation release, cross elsewhere)")
p.add_argument("--every", type=int, default=22, help="frames between confirm presses")
p.add_argument("--walk-from", type=int, default=45000, help="frame where the random walk begins")
p.add_argument("--seed", type=int, default=1)
a = p.parse_args()

rnd = random.Random(a.seed)
out = [f"--press {f}:start:6" for f in a.start if f < a.end]
f = a.begin if a.begin is not None else max(a.start, default=0) + 200
while f < min(a.walk_from, a.end):
    out.append(f"--press {f}:{a.confirm}:4")
    f += a.every
while f < a.end:
    out.append(f"--press {f}:{rnd.choice(['up', 'down', 'left', 'right'])}:{rnd.randint(30, 120)}")
    f += rnd.randint(20, 60)
    if rnd.random() < 0.3:
        out.append(f"--press {f}:{a.confirm}:4")
        f += 10
print(" ".join(out))
