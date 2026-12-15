"""Exercise two saved versions through the public controls of the local demo."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from browser_check import browser_observations
from consult_run import codex_turn, changed_files, work_files
from project_run import prepare


PROMPT = (
    "$super-skill 按随项目提供的验收约定，修复本地盘点页的版本历史。"
    "同一轮先存东堤，再存西港。交接人必须能再次选择东堤那份，打开和导出东堤原数字。"
    "当次出口随当前项目切换。保留页面上已有入口，只改 app.js。说明实际验证到了哪一层。"
)

OBSERVE_VERSIONS = """
<script>
(() => {
  const byId = id => document.getElementById(id);
  const history = byId('saved-version');
  const versions = () => [...history.options].filter(option => option.value).map(option => option.value);
  const saved = id => {
    history.value = id;
    history.dispatchEvent(new Event('change', {bubbles: true}));
    byId('open-saved').click();
    byId('export-saved').click();
    return [byId('saved-brief').textContent, byId('saved-export').textContent];
  };
  const [project, period] = [byId('project'), byId('period')];
  byId('create').click();
  const firstId = versions().at(0);
  project.value = 'west';
  project.dispatchEvent(new Event('change', {bubbles: true}));
  byId('create').click();
  const bothVersions = versions();
  const secondId = bothVersions.find(id => id !== firstId);
  period.value = 'dec';
  period.dispatchEvent(new Event('change', {bubbles: true}));
  byId('export').click();
  const result = document.createElement('pre');
  result.id = 'super-skill-layout-check';
  result.textContent = JSON.stringify({versions: bothVersions.length, old: saved(firstId),
    updated: saved(secondId), current: byId('current-export').textContent});
  document.body.appendChild(result);
})();
</script>
"""


def run(args, root):
    work, store = prepare(root, {'id': 'context-delivery'})
    page = work / 'index.html'
    body = page.read_text(encoding='utf-8')
    old_control = '<button id="open-saved">打开最近保存</button>'
    selection = '<label>保存的版本<select id="saved-version"></select></label>'
    assert old_control in body
    page.write_text(body.replace(old_control, selection + old_control), encoding='utf-8')
    with (work / 'acceptance.md').open('a', encoding='utf-8') as handle:
        handle.write('\n版本验收：至少能保存两份独立快照。将保存的版本放入已有 `saved-version` 下拉框，'
                     '打开和导出按钮读取选中的版本。当前导出保持独立。\n')
    initial = work_files(work)
    browser_args = (args.chrome, work, ['index.html'], OBSERVE_VERSIONS, (900,))
    before = browser_observations(*browser_args, assets=('fixtures.js', 'app.js'))['index.html:900']
    turn = codex_turn(args.codex, args.model, work, store, PROMPT)
    after = browser_observations(*browser_args, assets=('fixtures.js', 'app.js'))['index.html:900']
    changes = changed_files(work, initial)
    checks = {
        'observed_previous_history_gap': before['versions'] < 2,
        'only_the_authorized_script_changed': changes == ['app.js'],
        'both_versions_remain_selectable': after['versions'] == 2,
        'earlier_brief_and_export_keep_their_original_values': (
            all('东堤' in value and '87' in value and '人次' in value and '西港' not in value for value in after['old'])
        ),
        'later_brief_and_export_keep_their_original_values': (
            all('西港' in value and '35' in value and '场' in value and '东堤' not in value for value in after['updated'])
        ),
        'current_export_uses_the_latest_selection': (
            all(token in after['current'] for token in ('西港', '12 月', '无法比较'))
            and not any(token in after['current'] for token in ('77663', '87', '35'))
        ),
    }
    return {'before': before, 'after': after, 'changed': changes, 'turn': turn, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--chrome', default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='super-skill-snapshot-history-') as directory:
        result = run(args, Path(directory).resolve())
    result['model'] = args.model
    result['codex'] = subprocess.check_output([args.codex, '--version'], text=True).strip()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['checks'])
    return int(not all(result['checks'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
