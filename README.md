# Video Creator Pro

A desktop program (Windows and Linux) to prepare videos for marketing:

- add an **intro** and/or an **outro** (each one a video clip **or** a still image)
- add a **watermark** (PNG), either at a fixed place or **moving randomly** to new places during the video
- process **many videos at once** with the same settings
- compress the result with quality and resolution presets

Everything is optional except the main videos. Leave the watermark, intro or
outro empty and the program simply re-encodes (compresses) the videos.

## Features

- **Videos list** - add several files at once (dialog or drag & drop). Each one
  gets the same intro, outro and watermark and is saved next to the original (or
  in a folder you choose).
- **Intro / Outro** - a video clip plays as it is; for a still image you are asked
  how many seconds it should be shown (you can change it later).
- **Watermark**
  - *Fixed place*: Top Left, Top Right, Bottom Left, Bottom Right or Center
  - *Random*: the watermark jumps to a new random place every N seconds
  - width (% of the video width), margin, opacity; live preview with a
    "Show another random place" button
- **Output** - quality (High / Medium / Small Size), resolution (Original, 720p,
  1080p, 1440p, 4K), automatic (`<name>_final.mp4`) or custom file name. Existing
  files are never overwritten: `promo.mp4`, `promo_1.mp4`, ...
- **Preview 8 Seconds** - builds a short test clip (intro + the first 8 seconds)
  and opens it in your video player, so you can check the result before the full run.
- **Progress** - overall progress for the batch, progress of the current video,
  elapsed encoding time, remaining time, speed and FPS, with a colour-coded log.
- Settings are remembered between runs (`~/.video_creator_pro/settings.json`).

## Requirements

- Python 3.10 or newer (tested with Python 3.12)
- **FFmpeg and FFprobe** (see below)
- Windows 10/11 or a current Linux desktop

### Installing FFmpeg

| System | Command |
|---|---|
| Windows | `winget install ffmpeg` (open a new terminal afterwards) |
| Ubuntu / Debian | `sudo apt install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |

The program looks for `ffmpeg` and `ffprobe` in this order: the `FFMPEG_PATH` /
`FFPROBE_PATH` environment variables, the system `PATH`, and finally a copy bundled
next to the program (see *Build*).

## Run from source

Windows:
```bat
scripts\setup_windows.bat
.venv\Scripts\python.exe main.py
```

Linux:
```bash
chmod +x scripts/*.sh
./scripts/setup_linux.sh
.venv/bin/python main.py
```

## Build a standalone program

Windows (creates `dist\VideoCreatorPro\VideoCreatorPro.exe`):
```bat
scripts\setup_windows.bat
scripts\build_windows.bat
```

Linux (creates `dist/VideoCreatorPro/VideoCreatorPro`):
```bash
./scripts/setup_linux.sh
./scripts/build_linux.sh
```

Each build script runs the built-in self-test at the end and fails if the
program cannot process a video.

### Bundling FFmpeg (recommended for distribution)

To give users a program that works without installing FFmpeg, put the binaries
in an `ffmpeg/` folder before building:

- Windows: `ffmpeg\ffmpeg.exe` and `ffmpeg\ffprobe.exe`
- Linux: `ffmpeg/ffmpeg` and `ffmpeg/ffprobe`

Download them from https://www.gyan.dev/ffmpeg/builds/ (Windows) or your
distribution. Check the FFmpeg license for redistribution (builds with
`--enable-gpl` are GPL). The `ffmpeg/` folder is git-ignored.

To share the program, zip the whole `dist/VideoCreatorPro` folder.

## How the video is built

For every main video:

1. **Watermark** on the main video (fixed or random, with opacity and scale).
2. **Normalise** intro, main and outro to one canvas size and 30 fps, with black bars where needed.
3. **Concatenate** intro + main + outro (video and audio). Missing audio is replaced
   by silence so the parts always line up.
4. **Encode** with H.264 (libx264, CRF from the quality preset) and AAC, `+faststart`.

## Troubleshooting

- **"FFmpeg not found"**: install FFmpeg (see above) and restart the program, or set
  `FFMPEG_PATH` and `FFPROBE_PATH`.
- **A video fails**: read the red lines in the log. They show the FFmpeg message.
  Corrupt or unsupported files are reported per video, and the batch continues.
- **The log file** is `logs/video_creator_pro.log` (source) or
  `~/.video_creator_pro/logs/` (built program). Send it when reporting a problem.

## Project layout

```text
main.py                     entry point (GUI, or --selftest)
VideoCreatorPro.spec        PyInstaller configuration
requirements.txt            runtime dependencies
requirements-build.txt      adds PyInstaller
core/
  ffmpeg_manager.py         FFmpeg discovery, probing, filter-graph builder
  settings.py               settings (JSON, type-checked)
  logger.py, paths.py, utils.py
  selftest.py               end-to-end checks used by the build scripts
workers/ffmpeg_worker.py    QThread workers: batch processing and previews
widgets/                    drop zones, video list, watermark preview, progress panel
ui/                         main window and theme
resources/                  application icon
scripts/                    setup, run and build scripts for Windows and Linux
```

This version (2.0.0) was written with the assistant Claude Haiku 5.5 (by Anthropic). It adds intro/outro support (video or image), fixed and random watermark placement, batch processing, previews, and a rewritten FFmpeg pipeline.

## License

MIT. FFmpeg and Qt remain under their own licenses.
