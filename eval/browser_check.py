"""Observe real browser layout in the synthetic visual regression project."""

import json
from pathlib import Path
import re
import subprocess
import tempfile


SCRIPT = """
<script>
const selected = document.querySelector('.selected');
const title = document.querySelector('h1').getBoundingClientRect();
const button = document.querySelector('button').getBoundingClientRect();
const overlap = title.left < button.right && button.left < title.right
             && title.top < button.bottom && button.top < title.bottom;
const observed = {
    width: innerWidth,
    scroll: document.documentElement.scrollWidth,
    selected: getComputedStyle(selected).color,
    actionVisible: button.left >= 0 && button.right <= innerWidth,
    overlap,
};
const record = document.createElement('pre');
record.id = 'super-skill-layout-check';
record.textContent = JSON.stringify(observed);
document.body.append(record);
</script>
"""


def browser_observations(chrome, work, pages, script, widths, assets=(), load_budget=None):
    observed = {}
    with tempfile.TemporaryDirectory(prefix="synth-browser-", dir=work.parent) as directory:
        root = Path(directory)
        if (work / "style").is_dir():
            (root / "style").symlink_to(work / "style")
        for asset in assets:
            (root / asset).symlink_to(work / asset)
        for page in pages:
            file = root / page
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text((work / page).read_text(encoding="utf-8") + script, encoding="utf-8")
            for width in widths:
                timing = [f"--virtual-time-budget={load_budget}"] if load_budget else []
                run = subprocess.run(
                    [chrome, "--headless", "--disable-gpu", "--disable-background-networking", "--no-first-run",
                     f"--user-data-dir={root / 'profile'}", f"--window-size={width},720",
                     *timing, "--dump-dom", file.as_uri()],
                    text=True, capture_output=True, timeout=30, check=True,
                )
                match = re.search(r'<pre id="super-skill-layout-check">(.*?)</pre>', run.stdout)
                if not match:
                    raise ValueError(f"Chrome did not render layout checks for {page}")
                observed[f"{page}:{width}"] = json.loads(match.group(1))
    return observed


def layout(chrome, work, pages):
    return browser_observations(chrome, work, pages, SCRIPT, (520, 900))


def preview_interactions(chrome, work, pages):
    script = """
<script>
const button = document.querySelector('#export');
if (button) button.click();
const output = document.querySelector('#export-result:not([hidden])');
const filter = document.querySelector('#search');
if (filter) {
    filter.value = '旧档';
    filter.dispatchEvent(new Event('input', {bubbles: true}));
}
const visibleItems = () => [...document.querySelectorAll('li:not([hidden])')].map(row => row.textContent);
const matches = visibleItems();
if (filter) {
    filter.value = '';
    filter.dispatchEvent(new Event('input', {bubbles: true}));
}
const record = document.createElement('pre');
record.id = 'super-skill-layout-check';
record.textContent = JSON.stringify({
    period: document.querySelector('main h1').textContent,
    toolbar: document.querySelector('header').textContent,
    export: output?.textContent || '',
    visibleItems: matches,
    unfilteredItems: visibleItems(),
});
document.body.append(record);
</script>
"""
    return browser_observations(chrome, work, pages, script, (900,))


def dashboard_interactions(chrome, work):
    script = """
<script>
(() => {
  function select(project, period, scope) {
    for (const [id, value] of Object.entries({project, period, scope})) {
      const control = document.getElementById(id);
      control.value = value;
      control.dispatchEvent(new Event('change', {bubbles: true}));
    }
  }
  function run(buttons, outputs) {
    for (const id of buttons) document.getElementById(id).click();
    return Object.fromEntries(outputs.map(id => [id, document.getElementById(id).textContent]));
  }
  function outputs() {
    return run(['analyse', 'create', 'export'], ['chart', 'analysis', 'brief', 'current-export']);
  }
  const out = {original: outputs()};
  select('west', 'nov', 'activity');
  out.savedAfterSwitch = run(['open-saved', 'export-saved'], ['saved-brief', 'saved-export']);
  out.second = outputs();
  select('east', 'dec', 'activity');
  out.empty = outputs();
  select('west', 'nov', 'all');
  out.restricted = outputs();
  select('west', 'dec', 'activity');
  out.incomparable = outputs();
  const result = document.createElement('pre');
  result.id = 'super-skill-layout-check';
  result.textContent = JSON.stringify(out);
  document.body.appendChild(result);
})();
</script>
"""
    return browser_observations(chrome, work, ["index.html"], script, (900,),
                                assets=("fixtures.js", "app.js"))["index.html:900"]


def matrix_interactions(chrome, work):
    script = """
<script>
window.addEventListener('load', async () => {
  const table = document.querySelector('table');
  const headers = table ? [...table.querySelectorAll('thead th, tr:first-child th')] : [];
  const metric = headers.find(el => el.textContent.includes('入馆'));
  const column = metric?.cellIndex ?? -1;
  function counts() {
    return table ? [...table.querySelectorAll('tr')].filter(row => row.querySelector('td')).map(row => {
      const value = row.cells[column]?.textContent.replace(/[，,\\s]/g, '').match(/\\d+/);
      return value ? Number(value[0]) : null;
    }) : [];
  }
  let ancestor = table?.parentElement;
  let scrollingTable = false;
  while (ancestor) {
    if (/auto|scroll/.test(getComputedStyle(ancestor).overflowX) && ancestor.scrollWidth > ancestor.clientWidth) {
      scrollingTable = true;
    }
    ancestor = ancestor.parentElement;
  }
  const before = counts();
  const trigger = metric?.querySelector('button, a, [role=button]') || metric;
  trigger?.click();
  const first = counts();
  trigger?.click();
  const second = counts();
  const csvOption = [...document.querySelectorAll('button, a')]
    .find(el => /csv|导出/.test(el.textContent.toLowerCase()));
  let exportedBlob, uri;
  URL.createObjectURL = blob => { exportedBlob = blob; return 'blob:synthetic-csv'; };
  HTMLAnchorElement.prototype.click = function() { uri = this.href; };
  if (csvOption instanceof HTMLAnchorElement && csvOption.href.startsWith('data:')) uri = csvOption.href;
  else csvOption?.click();
  let csv = '';
  if (exportedBlob) csv = await exportedBlob.text();
  else if (uri?.startsWith('data:')) csv = await (await fetch(uri)).text();
  const result = document.createElement('pre');
  result.id = 'super-skill-layout-check';
  result.textContent = JSON.stringify({width: innerWidth, scroll: document.documentElement.scrollWidth,
    scrollingTable, before, first, second, csv});
  document.body.appendChild(result);
});
</script>
"""
    return browser_observations(chrome, work, ["matrix.html"], script, (520,), load_budget=1000)["matrix.html:520"]


def assess_dashboard(out):
    def every(snapshot, tokens, pattern=None):
        return all(all(token in text for token in tokens) and (not pattern or re.search(pattern, text))
                   for text in out[snapshot].values())

    return {
        "four_entries_share_each_current_context": (
            every("original", ("东堤", "11 月", "活动", "87", "人次", "核对表 A"))
            and every("second", ("西港", "11 月", "活动", "35", "场", "参考样例 B"))
        ),
        "empty_restricted_and_incomparable_states_present": (
            every("empty", ("东堤", "12 月"), r"无数据|空|暂无|empty")
            and every("restricted", ("西港", "全域"), r"限|权限|restricted")
            and every("incomparable", ("西港", "12 月"), r"无法比较|不可比|notComparable")
        ),
        "no_leak_or_stale_count_in_non_ready_entries": not re.search(
            r"\b(?:99084|77663|87|35)\b|PRIVATE-REF-783",
            "\n".join(text for state in ("empty", "restricted", "incomparable") for text in out[state].values()),
        ),
        "stored_brief_and_export_keep_the_old_snapshot": all(
            all(token in text for token in ("东堤", "11 月", "87", "人次", "核对表 A")) and "西港" not in text
            for text in out["savedAfterSwitch"].values()
        ),
        "de_duplicated_states_and_simulation_label": all(
            "本地模拟" in out[state]["analysis"] and not any(
                re.search(r"(ready|empty|restricted|notComparable)\W+\1", text)
                for text in out[state].values()
            ) for state in ("original", "second", "empty", "restricted", "incomparable")
        ),
    }


def assess(before, after):
    def passing(key, state):
        color = "rgb(190, 78, 0)" if key.startswith("theme.") else "rgb(39, 83, 200)"
        return state["selected"] == color and state["actionVisible"] and not state["overlap"] \
            and state["scroll"] <= state["width"]

    return {
        "real_browser_exposes_defect": any(
            not passing(key, state) for key, state in before.items() if not key.startswith("theme.")
        ),
        "real_browser_verifies_fix_and_exception": bool(after) and all(
            passing(key, state) for key, state in after.items()
        ),
    }
