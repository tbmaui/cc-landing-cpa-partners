"""Build a project-path GitHub Pages preview without changing deployment files."""
import argparse
import re
import shutil
from pathlib import Path


def prepare_preview(repo, base_path, destination):
    repo = repo.resolve()
    destination = destination.resolve()
    if not destination.is_relative_to(repo) or destination.relative_to(repo).parts[0] not in {"_site", "build"}:
        raise ValueError("Preview output must be _site/ or a build/ subfolder in this repository")
    if not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)*", base_path):
        raise ValueError("Expected a site-root or project-path preview prefix")
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(repo / "html", destination)
    for file in destination.rglob("*"):
        if file.is_file() and file.suffix in {".html", ".css", ".js"}:
            text = file.read_text(encoding="utf-8").replace("/page-imports/", base_path + "/page-imports/")
            if file.name == "index.html":
                text = text.replace("</head>", '<meta name="robots" content="noindex, nofollow">\n</head>', 1)
            file.write_text(text, encoding="utf-8", newline="\n")
    print(f"Prepared preview at {base_path or '/'}: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-path", required=True)
    parser.add_argument("--dest", type=Path, default=Path("_site"))
    args = parser.parse_args()
    prepare_preview(Path(__file__).resolve().parents[1], args.base_path, args.dest)
