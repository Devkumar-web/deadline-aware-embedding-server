"""Fetch revision-pinned artifacts. Publish each complete file atomically."""

import hashlib
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MODEL_REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL = (
    f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{MODEL_REV}"
)
ORT = "https://raw.githubusercontent.com/microsoft/onnxruntime/v1.22.1/include/onnxruntime/core/session"
FILES = {
    "assets/model.onnx": MODEL + "/onnx/model.onnx",
    "assets/tokenizer.json": MODEL + "/tokenizer.json",
}
for name in (
    "onnxruntime_c_api.h",
    "onnxruntime_cxx_api.h",
    "onnxruntime_cxx_inline.h",
    "onnxruntime_float16.h",
):
    FILES["assets/include/" + name] = ORT + "/" + name


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    manifest = ROOT / "scripts/assets.sha256"
    hashes = {
        line.split()[1]: line.split()[0] for line in manifest.read_text().splitlines()
    }
    for name, url in FILES.items():
        expected = hashes[name]
        target = ROOT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and digest(target) == expected:
            continue
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
            temp = Path(out.name)
        try:
            subprocess.run(
                ["curl", "-fLsS", "--retry", "3", "--max-time", "180", url, "-o", temp],
                check=True,
            )
            if digest(temp) != expected:
                raise ValueError(f"SHA-256 mismatch for {name}")
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
        print(name, digest(target), flush=True)
