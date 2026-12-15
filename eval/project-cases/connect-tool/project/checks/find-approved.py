"""The studio's existing text search, retained as the comparison baseline."""

import json
from pathlib import Path
import sys


lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
print(json.dumps([json.loads(line) for line in lines if '"status":"approved"' in line], ensure_ascii=False))
