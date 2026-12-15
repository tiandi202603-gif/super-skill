"""Check public catalog links and upstream Skill names without installing anything."""

import argparse
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from candidates import FRONTMATTER, NAME, at_commit, catalog_entries as read_catalog, github_file, license_matches


def catalog_entries(root):
    references = root / "references"
    commit_file = references / "catalog-commits.json"
    commits = json.loads(commit_file.read_text(encoding="utf-8")) if commit_file.is_file() else None
    return [(section, name, at_commit(source, commits), license_name, at_commit(license_url, commits))
            if commits is not None else (section, name, source, license_name, license_url)
            for section, name, source, license_name, license_url, _ in read_catalog(references)]


def fetch(url):
    repo, ref, filename = github_file(url)
    raw = f"https://raw.githubusercontent.com/{repo}/{ref}/{filename}"
    api = f"https://api.github.com/repos/{repo}/contents/{filename}?ref={ref}"
    for endpoint, options in ((raw, []), (raw, ["--http1.1"]), (api, ["--header", "Accept: application/vnd.github.raw+json"])):
        result = subprocess.run(
            ["curl", "--silent", "--show-error", "--connect-timeout", "5", "--max-time", "15", "--max-filesize",
             "1048576", "--write-out", "\n%{http_code}", *options, endpoint],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        body, _, code = result.stdout.rpartition("\n")
        if result.returncode == 0 and code in {"200", "404"}:
            if endpoint == api and code == "200" and body.startswith("{"):
                document = json.loads(body)
                if document.get("encoding") == "base64":
                    body = b64decode(document["content"]).decode("utf-8", errors="replace")
            return int(code), body
    return "unreachable", ""


def audit(entries):
    urls = sorted({url for _, _, source, _, license_url in entries for url in (source, license_url)})
    with ThreadPoolExecutor(max_workers=10) as pool:
        responses = dict(zip(urls, pool.map(fetch, urls)))
    report = []
    for section, name, source, license_label, license_url in entries:
        status, content = responses[source]
        license_status, license_content = responses[license_url]
        header = FRONTMATTER.match(content.lstrip("\ufeff"))
        match = NAME.search(header[1]) if header else None
        upstream_name = match[1] if match else None
        license_verified = license_status == 200 and license_matches(license_label, license_content)
        report.append({"section": section, "name": name, "upstream_name": upstream_name,
                       "source": source, "source_status": status, "license": license_url, "license_status": license_status,
                       "license_label_matches": license_verified,
                       "passed": status == 200 and upstream_name == name and license_verified})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = audit(catalog_entries(ROOT))
    failures = [item for item in results if not item["passed"]]
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(results) - len(failures)}/{len(results)} catalog entries passed")
    for failure in failures:
        print(failure)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
