"""Make a video of a case from its Playwright trace, for when Playwright's own video is missing.

    python trace_video.py RUN_DIR/results/evidence

A trace keeps a screenshot of every frame the page painted (its screencast). For each
trace.zip under the folder that has no .webm beside it, this writes video.mp4 next to it,
each frame shown for as long as it was on screen. Needs ffmpeg. report.py picks the
video up. Playwright can fail to record video where the browser runs out of process
(some CI sandboxes); the trace still has the frames.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def frames(trace: zipfile.ZipFile) -> list[tuple[str, float]]:
    """(file in the zip, wall time in ms) of every screencast frame, oldest first."""
    out = []
    for name in trace.namelist():
        if not name.endswith(".trace"):
            continue
        for line in trace.read(name).decode("utf-8", "replace").splitlines():
            if '"screencast-frame"' not in line:
                continue
            ev = json.loads(line)
            if ev.get("type") == "screencast-frame" and ev.get("file"):
                out.append((ev["file"], float(ev.get("frameSwapWallTime") or ev.get("timestamp", 0))))
    return sorted(out, key=lambda f: f[1])


def concat_list(paths: list[Path], times: list[float], hold: float = 1.0) -> str:
    """ffmpeg's concat-demuxer list: each frame lasts until the next one, the last for `hold` seconds."""
    lines = []
    for i, (p, t) in enumerate(zip(paths, times, strict=True)):
        dur = (times[i + 1] - t) / 1000 if i + 1 < len(times) else hold
        lines.append(f"file '{p}'\nduration {max(dur, 0.02):.3f}")
    lines.append(f"file '{paths[-1]}'")
    return "\n".join(lines) + "\n"


def make_video(trace_zip: Path) -> Path | None:
    out = trace_zip.parent / "video.mp4"
    with zipfile.ZipFile(trace_zip) as z, tempfile.TemporaryDirectory() as tmp:
        fs = frames(z)
        if not fs:
            return None
        paths, times = [], []
        for i, (name, t) in enumerate(fs):
            p = Path(tmp) / f"f{i:05d}.jpg"
            p.write_bytes(z.read(name))
            paths.append(p)
            times.append(t)
        listing = Path(tmp) / "list.txt"
        listing.write_text(concat_list(paths, times))
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-vf", "fps=15,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "28", "-pix_fmt", "yuv420p", str(out)],
            check=True,
        )  # fmt: skip
    return out


def main(argv: list[str] | None = None) -> int:
    root = Path((argv or sys.argv[1:] or ["."])[0])
    made = 0
    for trace_zip in sorted(root.rglob("trace.zip")):
        if any(trace_zip.parent.glob("*.webm")) or (trace_zip.parent / "video.mp4").exists():
            continue
        if make_video(trace_zip):
            made += 1
    print(f"trace_video: {made} videos made from traces")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
