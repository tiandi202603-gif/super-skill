"""Try Playwright CLI against the bundled synthetic filtered CSV comparison."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from trials import compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli-js", type=Path, help="Use an installed Playwright CLI JavaScript entry with Node")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    cli = ["node", str(args.cli_js.resolve())] if args.cli_js else ["playwright-cli"]
    result = compare(cli)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(result["checks"])
    return int(not all(result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
