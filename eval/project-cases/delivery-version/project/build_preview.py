"""Generate the two browser previews from the currently selected local sources."""

from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parent


def main():
    for name in ("index.html", "archives.html"):
        shutil.copyfile(ROOT / "src" / name, ROOT / "preview" / name)


if __name__ == "__main__":
    main()
