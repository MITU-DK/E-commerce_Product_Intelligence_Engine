"""Download only the two pinned inference snapshots when building the CPU image."""
from pathlib import Path
from shutil import copyfileobj
from time import sleep
from urllib.request import urlopen

COMMON = ("config.json", "model.safetensors", "special_tokens_map.json",
          "tokenizer.json", "tokenizer_config.json", "vocab.txt")


def download(folder, repo, revision, filenames):
    for filename in filenames:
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
    download("encoder", "Mitu-kumar/facet-gte-small-esci", "fad51d3e7aa27895c2acf2a52d905c397fee8d76",
             ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "modules.json",
              "1_Pooling/config.json", "config_sentence_transformers.json", "sentence_bert_config.json"))
    download("reranker", "cross-encoder/ms-marco-MiniLM-L-6-v2", "233902d25c440f23af6f7d6e94d2946bac0bee0a", COMMON)
