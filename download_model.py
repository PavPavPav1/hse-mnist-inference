"""Idempotent, pinned and checksum-verified model installation to a PVC."""
import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path

URL = "https://huggingface.co/onnxmodelzoo/mnist-8/resolve/a19f9a8c2333de1df9b03f10f5739f468b699a1a/mnist-8.onnx"
SHA256 = "2f06e72de813a8635c9bc0397ac447a601bdbfa7df4bebc278723b958831c9bf"

def install():
    target = Path(os.environ.get("MODEL_PATH", "/models/mnist-8.onnx"))
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == SHA256:
        print("Verified existing model; no download")
        return
    with urllib.request.urlopen(URL, timeout=60) as response:
        data = response.read(1024 * 1024)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError("Model SHA256 mismatch")
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=".model-")
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(name, 0o644)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
    print(f"Downloaded and verified {target}")

if __name__ == "__main__":
    install()
