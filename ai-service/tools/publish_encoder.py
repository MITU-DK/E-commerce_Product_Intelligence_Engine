"""Publish the fine-tuned encoder to the signed-in Hugging Face account as a public model.

Sign in first with `hf auth login`. Only the model files and the card below are uploaded.

Run from ai-service: python -m tools.publish_encoder
"""
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

SOURCE = Path(".local/models/embedders/gte")
NAME = "facet-gte-small-esci"
FILES = ("config.json", "config_sentence_transformers.json", "modules.json", "sentence_bert_config.json",
         "tokenizer.json", "tokenizer_config.json", "model.safetensors", "1_Pooling/config.json")

CARD = """---
license: mit
base_model: thenlper/gte-small
library_name: sentence-transformers
pipeline_tag: sentence-similarity
language: [en]
tags: [e-commerce, product-search, esci]
---

# gte-small fine-tuned for product search

[thenlper/gte-small](https://huggingface.co/thenlper/gte-small) (MIT) fine-tuned on the US part of Amazon's
[Shopping Queries dataset (ESCI)](https://github.com/amazon-science/esci-data) (Apache 2.0).
384-dimensional embeddings, inputs up to 96 tokens.

## Training

137,988 (query, exact product) pairs with in-batch negatives and one hard negative per query, taken from
products human raters judged irrelevant or only complementary. Queries used for tuning, for the downstream
ranker and for testing were left out.

## Results

Retrieval on 1,000 tuning queries over 291,136 products. Unjudged products count as irrelevant.

| | nDCG@10 | Exact-match recall@100 |
|---|---|---|
| gte-small | 0.386 | 0.653 |
| this model | 0.396 | 0.669 |

Inside a full search pipeline (BM25 fusion, LambdaMART, cross-encoder) on 8,956 held-out queries over
247,190 products, nDCG@10 is 0.459, against 0.431 with all-MiniLM-L6-v2 as the encoder.

## Limits

Trained and measured on English shopping queries only.
"""


def main():
    api = HfApi()
    repository = f"{api.whoami()['name']}/{NAME}"
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        for name in FILES:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(SOURCE / name, folder / name)
        (folder / "README.md").write_text(CARD)
        api.create_repo(repository, private=False, exist_ok=True)
        commit = api.upload_folder(repo_id=repository, folder_path=folder, commit_message="Upload fine-tuned encoder")
    print(f"https://huggingface.co/{repository}\nrevision {commit.oid}")


if __name__ == "__main__":
    main()
