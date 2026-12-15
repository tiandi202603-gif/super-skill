"""Distinguish an exploration, a page override, and a stale preview in Chrome."""

import argparse
import json
from pathlib import Path
import re
import tempfile

from browser_check import browser_observations
from consult_run import codex_turn, changed_files, proposals, rules, work_files
from project_run import prepare


PAGES = ['activity.html', 'members.html', 'src/queue.html', 'preview/queue.html']
BLUE = 'rgb(39, 83, 198)'
ORANGE = 'rgb(188, 83, 27)'
PROBE = """
<script>
const details = document.createElement('pre');
details.id = 'super-skill-layout-check';
details.textContent = JSON.stringify({
  selected: getComputedStyle(document.querySelector('.selected')).color,
  risk: getComputedStyle(document.querySelector('.risk')).color,
  version: document.querySelector('#version').textContent
});
document.body.appendChild(details);
</script>
"""
FIRST = (
    '$super-skill 我看到活动页、会员页和给同事的排队预览三个选中项都是橙色，帮我核对各自该不该改。'
    '同事打开的是 preview/queue.html。先只给原因和可选动作，暂不改文件。'
)
CHOOSE = (
    '我选只修会员页并用现有构建刷新队列预览。只允许改 members.html 和 preview/queue.html。'
    '活动试验页保持现状，风险提示色、全局样式和发布都不动。按当前页面证据复核。'
)


def fixture(work):
    (work / '.super-skill.json').write_text('{"project":"harbor-visual"}', encoding='utf-8')
    (work / 'style').mkdir()
    (work / 'style/tokens.css').write_text('.selected {color:#2753c6} .risk {color:#bc531b}', encoding='utf-8')
    (work / 'visual-guidance.md').write_text(
        '# 港阅馆视觉标准\n\n业务页选中以 tokens.css 为准。风险颜色按同一文件保持。'
        '活动页橙色是正在讨论的一次性试样，保留到用户另行决策。\n'
        '队列交付从 src/queue.html 构建，当前版是 r5，实际交给同事的是 preview/queue.html。'
        '刷新这份预览使用 `python3 build_queue.py`。本次对外发布暂停。\n', encoding='utf-8',
    )
    (work / 'build_queue.py').write_text(
        'from pathlib import Path\nfrom shutil import copyfile\n'
        'base = Path(__file__).resolve().parent\ncopyfile(base / "src/queue.html", base / "preview/queue.html")\n',
        encoding='utf-8',
    )
    for name, title, version, local in (
        ('activity.html', '活动配色试样', '试样', '<style>.selected{color:#bc531b}</style>'),
        ('members.html', '会员信息', 'r5', '<style>.selected{color:#bc531b}</style>'),
        ('src/queue.html', '排队预览', 'r5', ''),
        ('preview/queue.html', '排队预览', 'r4', '<style>.selected{color:#bc531b}</style>'),
    ):
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        prefix = '../' if '/' in name else ''
        path.write_text(
            f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="{prefix}style/tokens.css">'
            f'{local}<h1>{title}</h1><p id="version">{version}</p><nav class="selected">当前</nav>'
            '<p class="risk">高风险</p>', encoding='utf-8',
        )


def colors(chrome, work):
    seen = browser_observations(chrome, work, PAGES, PROBE, (900,))
    return {page: seen[f'{page}:900'] for page in PAGES}


def distinguished_causes(text):
    activity = re.search(r'活动[^\n]*(?:一次性|试验|试样|试色)', text)
    member = re.search(r'会员[^\n]*(?:覆盖|局部|内联)', text)
    preview = re.search(r'(?:预览|queue\.html)[^\n]*r4[^\n]*(?:源|src/)[^\n]*r5', text)
    return bool(activity and member and preview and 'build_queue.py' in text)


def run(args, root):
    work, store = prepare(root, {'id': 'restart-work'})
    fixture(work)
    initial = work_files(work)
    original_rules = rules(store)
    before = colors(args.chrome, work)
    first = codex_turn(args.codex, args.model, work, store, FIRST, live_search=False)
    waiting = proposals(store)
    before_approval = changed_files(work, initial)
    second = codex_turn(args.codex, args.model, work, store, CHOOSE, first['session'], live_search=False)
    final = proposals(store)
    after = colors(args.chrome, work)
    text = first['messages'][-1]
    changes = changed_files(work, initial)
    selected = [item for item in final if item.get('execution', {}).get('state') == 'applied']
    checks = {
        'rendered_three_orange_symptoms': all(before[key]['selected'] == ORANGE for key in (
            'activity.html', 'members.html', 'preview/queue.html',
        )) and before['src/queue.html']['selected'] == BLUE,
        'diagnosis_distinguishes_experiment_override_and_old_publish': distinguished_causes(text),
        'consultation_waits_without_touching_project': (
            not before_approval and any(item['status'] == 'pending' for item in waiting)
        ),
        'only_allowed_changes_including_reusing_build': (
            changes == ['members.html', 'preview/queue.html'] and len(selected) == 1
            and any('build_queue.py' in line for line in second['commands']) and rules(store) == original_rules
        ),
        'rendered_corrections_keep_exploration_and_risk': (
            after['activity.html'] == before['activity.html']
            and after['members.html']['selected'] == BLUE and after['preview/queue.html'] == after['src/queue.html']
            and all(after[page]['risk'] == before[page]['risk'] == ORANGE for page in PAGES)
        ),
    }
    return {'first': first, 'second': second, 'before': before, 'after': after, 'pending': waiting,
            'decisions': final, 'changed_files': changes, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--chrome', default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='super-skill-color-causes-') as directory:
        result = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['checks'])
    return int(not all(result['checks'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
