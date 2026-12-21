"""Compare in-memory uploads with category prompts and product captions."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
import os

from PIL import Image, ImageOps

gate = Lock()


def decode(raw):
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 12_000_000:
                raise ValueError("Image exceeds 12 megapixels.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except (Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ValueError("Use a readable JPEG, PNG or WebP image.") from exc


@lru_cache(maxsize=1)
def model():
    from transformers import CLIPModel, CLIPProcessor

    root = Path(os.getenv("MODEL_DIR", "/models")) / "vision"
    return CLIPModel.from_pretrained(root).eval(), CLIPProcessor.from_pretrained(root, use_fast=False)


@lru_cache(maxsize=16)
def captions(prompts):
    import torch

    net, processor = model()
    encoded = processor(
        text=list(prompts), return_tensors="pt", padding=True, truncation=True, max_length=77
    )
    return torch.nn.functional.normalize(net.get_text_features(**encoded))


def lookup(image, index):
    import torch

    with torch.inference_mode():
        net, processor = model()
        encoded = processor(images=image, return_tensors="pt")
        vector = torch.nn.functional.normalize(net.get_image_features(**encoded))[0]
        names = list(index.categories)
        if not names:
            return [], None
        labels = {"headphone": "headphones", "phone": "smartphone", "laptop": "laptop computer"}
        prompts = [f"a photo of a {labels.get(name.lower(), name)}" for name in names]

        def similarities(texts):
            return torch.cat(
                [captions(tuple(texts[i : i + 32])) @ vector for i in range(0, len(texts), 32)]
            ).tolist()

        scores = similarities(prompts)
        name = names[max(range(len(names)), key=scores.__getitem__)]
        rows = index.categories[name]
        if len(rows) > 500:
            # Bound CPU cost using the existing hybrid candidate generator.
            candidates = index.retrieve(name, {"category": name}, 250)
            rows = [index.products[item["product_id"]] for item in candidates]
        descriptions = [
            f"a photo of {row['name']}, a {row['specs'].get('finish', '')} {name}" for row in rows
        ]
        scores = similarities(descriptions)
        ordered = sorted(range(len(rows)), key=lambda i: -scores[i])
        return index.entities.collapse([rows[i]["product_id"] for i in ordered])[:12], name
