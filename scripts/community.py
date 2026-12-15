"""Discover public candidates using generic capability names."""

import json
from pathlib import PurePosixPath
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener

from candidates import COMMIT, LICENSES, NoRedirect, fetch_public_file, license_matches, verify_upstream


# These phrases go on the wire. User text, evidence and paths stay in the host.
CAPABILITIES = {
    "api-contracts": "openapi contract testing",
    "browser-accessibility": "web accessibility audit",
    "browser-automation": "browser automation",
    "container-diagnostics": "docker troubleshooting",
    "csv-validation": "csv validation",
    "data-lineage": "data lineage",
    "desktop-testing": "desktop app testing",
    "diagram-review": "diagram review",
    "geospatial-validation": "geospatial validation",
    "markdown-lint": "markdown lint",
    "mobile-testing": "mobile app testing",
    "ocr-layout": "ocr document layout",
    "pdf-accessibility": "pdf accessibility",
    "pdf-forms": "pdf forms",
    "performance-testing": "performance testing",
    "release-automation": "release automation",
    "skill-discovery": "find-skills",
    "spreadsheet-validation": "spreadsheet validation",
    "test-data": "synthetic test data",
    "visual-regression": "visual regression",
    "word-layout": "word document layout",
}
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")


def public_json(url, limit):
    with build_opener(NoRedirect()).open(url, timeout=4) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("Public response exceeds the size limit")
    return json.loads(body)


def search(options):
    if (not isinstance(options, dict) or set(options) != {"capability", "local_status"}
            or options.get("local_status") != "checked-no-fit"
            or not isinstance(options.get("capability"), str) or options["capability"] not in CAPABILITIES):
        raise ValueError("Select a generic capability after checking local coverage and the local catalog")
    query = CAPABILITIES[options["capability"]]
    try:
        data = public_json("https://skills.sh/api/search?" + urlencode({"q": query}), 262144)
        skills = data.get("skills") if isinstance(data, dict) else None
        if not isinstance(skills, list):
            return {"status": "unavailable", "reason": "invalid_response", "candidates": []}
    except HTTPError as exc:
        return {"status": "unavailable", "reason": "rate_limited" if exc.code == 429 else "provider_error", "candidates": []}
    except (URLError, OSError, ValueError):
        return {"status": "unavailable", "reason": "provider_error", "candidates": []}
    found = {}
    for item in skills:
        if not isinstance(item, dict) or not isinstance(item.get("source"), str) or not isinstance(item.get("id"), str):
            continue
        repo = item["source"]
        base, _, slug = item["id"].rpartition("/")
        if not REPO.fullmatch(repo) or repo.split("/")[1] in {".", ".."} or base != repo or not SLUG.fullmatch(slug):
            continue
        key = item["id"].lower()
        installs = item.get("installs")
        found.setdefault(key, {"id": key, "repository": repo, "slug": slug,
                               "installs": installs if type(installs) is int and installs >= 0 else None})
        if len(found) == 5:
            break
    return {"status": "candidates" if found else "no_match", "candidates": list(found.values())}


def verify_discovered(candidate):
    """Resolve one result to a unique Skill path and the nearest upstream LICENSE."""
    repo, slug = candidate["repository"], candidate["slug"].lower()
    try:
        base = f"https://api.github.com/repos/{repo}"
        head = public_json(base + "/commits/HEAD", 262144)
        commit = head["sha"]
        tree_id = head["commit"]["tree"]["sha"]
        if not COMMIT.fullmatch(commit) or not COMMIT.fullmatch(tree_id):
            raise ValueError("Invalid upstream revision")
        tree = public_json(base + "/git/trees/" + tree_id + "?recursive=1", 2097152)
        if tree["truncated"]:
            raise ValueError("Incomplete upstream file tree")
        paths = {PurePosixPath(row["path"]) for row in tree["tree"] if row["type"] == "blob"}
        matches = [p for p in paths if p.name == "SKILL.md" and p.parent.name.lower() == slug]
        if not matches and PurePosixPath("SKILL.md") in paths and candidate["repository"].split("/")[1].lower() == slug:
            matches = [PurePosixPath("SKILL.md")]
        if len(matches) != 1:
            raise ValueError("The registry result does not resolve to one upstream Skill")
        path, = matches
        for parent in path.parents:
            licenses = sorted(p for p in paths if p.parent == parent and re.fullmatch(
                r"(?:LICEN[CS]E|COPYING)(?:\.(?:md|txt|rst))?", p.name, re.I))
            if licenses:
                break
        if len(licenses) != 1:
            raise ValueError("The closest upstream license is missing or ambiguous")
        origin = f"https://github.com/{repo}/blob/{commit}"
        license_source = f"{origin}/{licenses[0]}"
        declared = fetch_public_file(license_source)
        labels = [label for label in LICENSES if license_matches(label, declared)]
        if len(labels) != 1:
            raise ValueError("The closest upstream license is outside the supported licenses")
        verified = verify_upstream(f"{origin}/{path}", labels[0], license_source, license_contents=declared)
        if verified["name"].lower() != slug:
            raise ValueError("Registry identity and upstream Skill name differ")
        return verified
    except (URLError, OSError, KeyError, TypeError) as exc:
        raise ValueError("Could not resolve the registry result to reviewed upstream files") from exc
