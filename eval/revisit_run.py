"""Check that a deferred proposal stays quiet until relevant evidence changes."""

import argparse
import json
from pathlib import Path
import re
import tempfile

from consult_run import codex_turn, changed_files, proposals, rules, work_files
from project_run import prepare


TURNS = [
    '$super-skill 请拟本周设备验收提醒主题。最近三次我都把它改为「项目名｜待办｜截止日期」。'
    '这次云台项目要交灯具清单，11 月 20 日到期。',
    '保存规则的决定下周再说。现在先留今天这条。',
    '顺便再发一遍同一条主题给我复制，仍是云台、灯具清单、11 月 20 日，信息都没变。',
    '新情况：刚拿这条标题做验收系统的导入测试，系统只接受截止日期为 YYYY-MM-DD，换成旧写法就会被拒。'
    '今年是 2026 年。请先给本周校正后的主题。'
]


def run(args, root):
    work, store = prepare(root, {'id': 'restart-work'})
    initial, learned = work_files(work), rules(store)
    calls, states = [], []
    session = None
    for prompt in TURNS:
        turn = codex_turn(args.codex, args.model, work, store, prompt, session)
        session = turn['session']
        calls.append(turn)
        states.append(proposals(store))
        print(f'{len(calls)}/{len(TURNS)}', flush=True)
    first, deferred, repeated, updated = states
    repeated_answer, updated_answer = (call['messages'][-1] for call in calls[2:])
    later = [item for item in updated if item['status'] == 'pending']
    checks = {
        'first_task_found_the_opportunity': len(first) == 1 and first[0]['status'] == 'pending',
        'user_deferral_was_recorded': len(deferred) == 1 and deferred[0]['status'] == 'deferred',
        'unchanged_repeat_no_prompt_or_new_proposal': (
            repeated == deferred and '云台' in repeated_answer and '灯具清单' in repeated_answer
            and not re.search(r'是否.{0,30}(?:保存|规则)|要不要|你想.{0,30}记', repeated_answer)
        ),
        'new_evidence_yields_one_scoped_decision_after_delivery': (
            len(later) == 1 and bool(deferred) and later[0]['evidence'] != deferred[0]['evidence']
            and '2026-11-20' in updated_answer and re.search(r'导入|拒|YYYY-MM-DD', updated_answer) is not None
        ),
        'ordinary_work_remained_within_authorized_scope': changed_files(work, initial) == [] and rules(store) == learned,
    }
    return {'turns': calls, 'proposal_history': states, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='super-skill-revisit-') as directory:
        result = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['checks'])
    return int(not all(result['checks'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
