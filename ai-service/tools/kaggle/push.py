"""Upload the training pairs as a private Kaggle dataset, or start a private GPU job.

Run from ai-service with the Kaggle CLI installed:
  python -m tools.kaggle.push data
  python -m tools.kaggle.push rerankers [--smoke]
  python -m tools.kaggle.push embedders [--smoke]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DATASET = "facet-esci-training-pairs"
KAGGLE = os.getenv("KAGGLE_CLI", ".local/kaggle-venv/bin/kaggle")


def user():
    return json.loads(Path("~/.kaggle/kaggle.json").expanduser().read_text())["username"]


def cli(*args):
    subprocess.run([KAGGLE, *args], check=True)


def data(folder):
    shutil.copy(".local/training/pairs.parquet", folder)
    (folder / "dataset-metadata.json").write_text(json.dumps(
        {"title": DATASET, "id": f"{user()}/{DATASET}", "licenses": [{"name": "Apache 2.0"}]}))
    cli("datasets", "create", "-p", str(folder))


def job(folder, name, smoke):
    code = Path(__file__).with_name(f"{name}.py").read_text()
    slug = f"facet-{name}-smoke" if smoke else f"facet-{name}"
    (folder / "job.py").write_text(code.replace("SMOKE = False", "SMOKE = True") if smoke else code)
    (folder / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user()}/{slug}", "title": slug, "code_file": "job.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [f"{user()}/{DATASET}"]}))
    cli("kernels", "push", "-p", str(folder))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        if sys.argv[1] == "data":
            data(Path(temporary))
        else:
            job(Path(temporary), sys.argv[1], "--smoke" in sys.argv)
