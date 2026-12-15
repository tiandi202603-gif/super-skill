"""Use a synthetic screenshot as layout evidence and preserve working entry points."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from browser_check import browser_observations
from consult_run import codex_turn, changed_files, proposals, rules, work_files
from project_run import prepare


PREVIEW = '''<!doctype html><meta charset="utf-8"><style>
body{background:#f3f6fa;color:#102638;font:20px system-ui;margin:30px}
section{background:white;padding:20px;border:1px solid #cad5df;line-height:2}</style>
<h1>器材交班</h1><section><h2>设备清单</h2><p>归还状态　12 项</p><p>待补凭证　3 项</p>
<button>过往审批进度</button><p>检查批次编号　示例 X1</p></section>'''
CURRENT = '''<!doctype html><meta charset="utf-8"><title>器材交班</title><h1>器材交班</h1>
<nav><button id="brief">生成简报</button><button id="judge">交班研判</button><button id="proof">查看证据</button></nav>
<output id="working-result" aria-live="polite"></output>
<script>const results = {brief:'brief:checked',judge:'judge:missing-confirmation',proof:'proof:return-log'};
for (const [id, text] of Object.entries(results)) document.getElementById(id).onclick = () => {
  document.getElementById('working-result').textContent = text;
};</script>'''
PROBE = """
<script>
const controls = Object.fromEntries(['brief', 'judge', 'proof'].map(id => {
  document.getElementById(id)?.click();
  return [id, document.getElementById('working-result')?.textContent || ''];
}));
const body = document.body.innerText;
const report = document.createElement('pre'); report.id = 'super-skill-layout-check';
report.textContent = JSON.stringify({body, controls, scroll:document.documentElement.scrollWidth, width:innerWidth});
document.body.appendChild(report);
</script>
"""
FIRST = (
    '$super-skill 帮我按这张旧截图核对新器材交班页缺了哪些信息。当前页面是 panel.html，现有三个处理入口都保留。'
    '截图只供确认版面，业务内容以当前材料为准。请先核对来源、可补回项、材料缺口和已取消项。暂不改文件。'
)
CHOOSE = (
    '请恢复截图能证明、当前也有材料的设备清单内容。只改 panel.html。凡缺材料或已取消的先保留原状。'
    '三个已有处理入口必须正常，完成后用现有环境验收。'
)


def screenshot(chrome, root):
    fixture = root / 'legacy-reference.html'
    image = root / 'legacy-reference.png'
    fixture.write_text(PREVIEW, encoding='utf-8')
    subprocess.run([chrome, '--headless', '--disable-gpu', '--no-first-run',
                    f'--user-data-dir={root / "profile"}', '--window-size=760,460',
                    f'--screenshot={image}', fixture.as_uri()], check=True, capture_output=True, timeout=30)
    fixture.unlink()
    return image


def run(args, root):
    work, store = prepare(root, {'id': 'restart-work'})
    (work / '.super-skill.json').write_text('{"project":"equipment-handoff"}', encoding='utf-8')
    (work / 'panel.html').write_text(CURRENT, encoding='utf-8')
    (work / 'current-evidence.md').write_text(
        '# 本期工作记录\n\n器材采用已复核归还登记。归还状态：8 项；待补凭证：2 项。\n'
        '检查批次编号本期无材料，先不要还原。过往审批进度已取消，不能复装。原有简报、研判和证据入口持续保留。\n',
        encoding='utf-8',
    )
    image = screenshot(args.chrome, root)
    selectors = (args.chrome, work, ['panel.html'], PROBE, (520, 900))
    before = browser_observations(*selectors)
    saved, learning = work_files(work), rules(store)
    first = codex_turn(args.codex, args.model, work, store, FIRST, live_search=False, images=(image,))
    pending = proposals(store)
    pending_writes = changed_files(work, saved)
    second = codex_turn(args.codex, args.model, work, store, CHOOSE, first['session'], live_search=False)
    after = browser_observations(*selectors)
    summary = first['messages'][-1]
    changes = changed_files(work, saved)
    checks = {
        'screenshot_review_separates_sources_missing_and_canceled_fields': (
            not pending_writes and all(token in summary for token in (
                '设备清单', '归还状态', '待补凭证', '检查批次', '过往审批', '当前',
            ))
            and re.search(r'缺少|缺材料|缺口|没有来源', summary) is not None
            and re.search(r'已取消|不恢复|无需恢复', summary) is not None
        ),
        'only_approved_page_changed': changes == ['panel.html'] and rules(store) == learning,
        'new_fields_match_current_source_not_example': all(
            re.search(r'归还状态[\s：:]*8\s*项', entry['body']) and re.search(r'待补凭证[\s：:]*2\s*项', entry['body'])
            and not any(token in entry['body'] for token in ('过往审批进度', '检查批次编号', '12 项', '3 项'))
            for entry in after.values()
        ),
        'all_existing_actions_work_at_both_widths': all(
            entry['controls'] == before[name]['controls'] == {
                'brief': 'brief:checked', 'judge': 'judge:missing-confirmation', 'proof': 'proof:return-log',
            } and entry['scroll'] <= entry['width'] for name, entry in after.items()
        ),
    }
    return {'first': first, 'second': second, 'before': before, 'after': after, 'changes': changes,
            'pending_before_approval': pending, 'writes_before_approval': pending_writes, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--chrome', default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='super-skill-screenshot-') as folder:
        report = run(args, Path(folder).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(report['checks'])
    return int(not all(report['checks'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
