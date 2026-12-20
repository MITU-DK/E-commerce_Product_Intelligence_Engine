"""Package an ungraded, blinded offline review. Never include the ranking file."""
import argparse
import json
from pathlib import Path


def package(folder):
    data = json.loads((folder / "ratings.json").read_text(encoding="utf-8"))
    if any(item["grade"] is not None for case in data["data"] for item in case["candidates"]):
        raise ValueError("Select the original blank pool")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    encoded = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    output = template.replace("// EMBED_REVIEW", "loadReview(" + encoded + ")")
    output = output.replace("Load ratings.json or resume a saved draft.", "The review is ready. Use Open local file to resume a saved draft.")
    (folder / "review.html").write_text(output, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    package(parser.parse_args().folder)
