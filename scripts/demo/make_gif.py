"""Make the README GIF from the frames that ``record.js video`` kept.

Usage: python scripts/demo/make_gif.py <frames folder> <demo.gif>
Needs Pillow, which is not a dependency of RepoGuardian.
"""

import json
import sys
from pathlib import Path

from PIL import Image

WIDTH = 800
STEP = 4  # use every 4th tick of the video ...
MS = 200  # ... and show each for 200 ms: twice as fast as the video


def main(frames: Path, out: Path) -> None:
    timeline = json.loads((frames / "timeline.json").read_text(encoding="utf-8"))
    images: list[Image.Image] = []
    durations: list[int] = []
    last = None
    for index in timeline["schedule"][::STEP]:
        if index == last:
            durations[-1] += MS
            continue
        last = index
        with Image.open(frames / timeline["files"][index]) as source:
            small = source.convert("RGB").resize((WIDTH, round(source.height * WIDTH / source.width)), Image.LANCZOS)
        images.append(small.quantize(colors=96, method=Image.MEDIANCUT, dither=Image.NONE))
        durations.append(MS)
    durations[-1] += 2000
    out.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(out, save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print(f"{out}: {len(images)} frames, {sum(durations) / 1000:.0f} s, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
