"""GPU transcription on Windows11 MSI Gaming (RTX 4060 Laptop 8GB).

usage: C:\\ai\\whisper\\Scripts\\python.exe C:\\ai\\whisper\\transcribe.py <audio> [--model large-v3-turbo] [--out out.txt]
Writes plain text with [mm:ss] timestamps to --out (default: <audio>.txt) and prints timing to stderr.
"""
import argparse
import os
import site
import sys
import time

# cuBLAS / cuDNN come from the nvidia-* pip wheels; make their DLLs loadable.
for sp in site.getsitepackages():
    for sub in ("nvidia/cublas/bin", "nvidia/cudnn/bin"):
        d = os.path.join(sp, *sub.split("/"))
        if os.path.isdir(d):
            os.add_dll_directory(d)
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")

import glob  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

import numpy as np  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402


def find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    hits = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe"))
    if not hits:
        sys.exit("ffmpeg not found (winget install Gyan.FFmpeg)")
    return hits[0]


def load_audio(path: str) -> np.ndarray:
    """Decode any audio/video to 16 kHz mono float32 with ffmpeg (PyAV is avoided: its new API breaks faster-whisper)."""
    raw = subprocess.run(
        [find_ffmpeg(), "-nostdin", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--language", default="ja")
    ap.add_argument("--out")
    a = ap.parse_args()

    t0 = time.time()
    model = WhisperModel(a.model, device="cuda", compute_type="float16")
    t1 = time.time()
    segments, info = model.transcribe(load_audio(a.audio), language=a.language, vad_filter=True, beam_size=5)
    lines = [f"[{int(s.start // 60):02d}:{int(s.start % 60):02d}] {s.text.strip()}" for s in segments]
    t2 = time.time()

    out = a.out or os.path.splitext(a.audio)[0] + ".txt"
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(
        f"model={a.model} load={t1 - t0:.1f}s transcribe={t2 - t1:.1f}s "
        f"audio={info.duration:.1f}s speed={info.duration / max(t2 - t1, 0.01):.1f}x out={out}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
