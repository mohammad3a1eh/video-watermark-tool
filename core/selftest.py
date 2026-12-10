"""Built-in checks, run with ``--selftest`` (used by the build scripts).

It creates small test media with FFmpeg, runs the real pipeline for the main
feature combinations and verifies the outputs with FFprobe. No window opens.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from core.ffmpeg_manager import FFmpegManager, ProcessPlan, SegmentSpec


def _make_media(ffmpeg: str, directory: Path) -> dict[str, Path]:
    files = {
        "main": directory / "main.mp4",
        "teaser": directory / "teaser.mp4",
        "still": directory / "still.jpg",
        "wm": directory / "wm.png",
    }
    cmds = [
        [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25",
         "-f", "lavfi", "-i", "sine=f=440", "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(files["main"])],
        [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:size=320x240:rate=30",
         "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(files["teaser"])],
    ]
    for cmd in cmds:
        subprocess.run(cmd, check=True, capture_output=True)
    from PIL import Image

    Image.new("RGB", (800, 450), (30, 90, 160)).save(files["still"], "JPEG")
    Image.new("RGBA", (200, 80), (255, 255, 255, 220)).save(files["wm"], "PNG")
    return files


def run() -> int:
    manager = FFmpegManager()
    if not manager.available:
        print("FAIL: FFmpeg / FFprobe not found.")
        return 1
    with tempfile.TemporaryDirectory(prefix="vcp_selftest_") as tmp:
        work = Path(tmp)
        media = _make_media(manager.ffmpeg_path, work)
        main = manager.probe(media["main"])
        teaser = manager.probe(media["teaser"])

        cases = [
            ("compress only", {}, 6.0),
            ("fixed watermark", {"watermark": str(media["wm"]), "wm_position": "Top Left"}, 6.0),
            ("random watermark",
             {"watermark": str(media["wm"]), "wm_mode": "random", "wm_interval": 1.0}, 6.0),
            ("image intro + video outro",
             {"intro": SegmentSpec(str(media["still"]), "image", duration=2.0),
              "outro": SegmentSpec(str(media["teaser"]), "video", info=teaser)}, 6.0 + 2.0 + 2.0),
            ("everything + 720p",
             {"watermark": str(media["wm"]), "wm_mode": "random", "wm_interval": 2.0,
              "intro": SegmentSpec(str(media["teaser"]), "video", info=teaser),
              "outro": SegmentSpec(str(media["still"]), "image", duration=1.5),
              "resolution": "720p"}, 6.0 + 2.0 + 1.5),
        ]
        failures = 0
        for label, options, expected in cases:
            out = work / f"out_{label.replace(' ', '_').replace('+', 'p')}.mp4"
            plan = ProcessPlan(main=main, output=str(out), work_dir=work, **options)
            command, total = manager.build_command(plan)
            proc = subprocess.run(command, capture_output=True, text=True)
            if proc.returncode != 0 or not out.is_file():
                print(f"FAIL [{label}]: FFmpeg exit {proc.returncode}")
                print("\n".join(proc.stderr.splitlines()[-6:]))
                failures += 1
                continue
            got = manager.probe(out)
            ok = abs(got.duration - expected) < 0.25 and got.has_audio and got.has_video
            status = "OK  " if ok else "FAIL"
            print(f"{status} [{label}] expected {expected:.2f}s, got {got.duration:.2f}s, "
                  f"{got.width}x{got.height}, audio={got.has_audio}")
            failures += 0 if ok else 1

    if failures:
        print(f"SELF-TEST FAILED ({failures} problem(s))")
        return 1
    print("SELF-TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(run())
