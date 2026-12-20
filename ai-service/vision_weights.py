"""Fetch the pinned CLIP CPU checkpoint and its processor."""
from hashlib import file_digest
from pathlib import Path
from urllib.request import urlopen
from shutil import copyfileobj
import time

root = Path('/models/vision')
root.mkdir(exist_ok=True)
revision = '3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268'
for filename in ('config.json', 'preprocessor_config.json', 'merges.txt', 'vocab.json',
                 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'pytorch_model.bin'):
    for attempt in range(4):
        try:
            path = root / filename
            print(filename, flush=True)
            with urlopen(f'https://huggingface.co/openai/clip-vit-base-patch32/resolve/{revision}/{filename}', timeout=180) as response, path.open('wb') as f:
                copyfileobj(response, f)
            if filename.endswith('.bin'):
                with path.open('rb') as model:
                    if file_digest(model, 'sha256').hexdigest() != 'a63082132ba4f97a80bea76823f544493bffa8082296d62d71581a4feff1576f':
                        raise OSError('Model digest mismatch')
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2**attempt)
