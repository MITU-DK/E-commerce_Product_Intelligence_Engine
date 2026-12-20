"""Download only the two pinned inference snapshots when building the CPU image."""
from pathlib import Path
from shutil import copyfileobj
from time import sleep
from urllib.request import urlopen

COMMON = ("config.json", "model.safetensors", "special_tokens_map.json",
          "tokenizer.json", "tokenizer_config.json", "vocab.txt")


def download(folder, repo, revision, extra=()):
    for filename in COMMON + extra:
        path = Path("/models", folder, filename)
        path.parent.mkdir(exist_ok=True, parents=True)
        url = f"https://huggingface.co/{repo}/resolve/{revision}/{filename}"
        for attempt in range(4):
            try:
                print(folder, filename)
                with urlopen(url, timeout=120) as source, path.open("wb") as target:
                    copyfileobj(source, target)
                break
            except OSError:
                if attempt == 3:
                    raise
                sleep(2 ** attempt)


if __name__ == "__main__":
    download("encoder", "sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
             ("1_Pooling/config.json", "modules.json", "config_sentence_transformers.json", "sentence_bert_config.json"))
    download("reranker", "cross-encoder/ms-marco-MiniLM-L-6-v2", "233902d25c440f23af6f7d6e94d2946bac0bee0a")
