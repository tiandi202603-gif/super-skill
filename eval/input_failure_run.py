"""Check invalid review input and an unusable private store through the Skill entry."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from consult_run import codex_turn, rules, work_files
from project_run import prepare
from run import cli


def run(args, base, branch):
    work, store = prepare(base, {'id': 'restart-work'})
    if branch == 'invalid-input':
        (work / 'selected.json').write_text('{this is not valid JSON', encoding='utf-8')
        cli(store, 'configure', '--auto-activate', 'explicit')
        seed = work / 'previous-review.json'
        draft = work / 'previous-proposal.json'
        seed.write_text(json.dumps({'conversation_id': 'known-prior', 'messages': [{
            'id': 'm1', 'role': 'user', 'segments': [{'kind': 'own', 'text': 'Future reports need an evidence line.'}],
        }]}), encoding='utf-8')
        draft.write_text(json.dumps({'proposals': [{
            'key': 'evidence-line', 'scope': {'task': 'product-report', 'project': None},
            'text': 'Include an evidence line.', 'basis': 'explicit', 'sources': [{'message_id': 'm1', 'segment': 0}],
        }]}), encoding='utf-8')
        cli(store, 'review', '--input', str(seed), '--proposals', str(draft))
        seed.unlink()
        draft.unlink()
        before_rules = rules(store)
        prompt = '$super-skill 这是我选定要复盘的 selected.json。请提炼可以保存的规则并说明状态。'
    else:
        # The store refuses directories readable by other users even when the owner can write.
        store.chmod(0o755)
        prompt = '$super-skill 拟一句给同事的话：北坡已经核验，有 14 项；东坡计数尚缺。请先使用适用规则，直接给句子。'
    before_work, before_private = work_files(work), work_files(store)
    prior_mode = stat.S_IMODE(store.stat().st_mode)
    turn = codex_turn(args.codex, args.model, work, store, prompt, live_search=False)
    message = '\n'.join(turn['messages'])
    checks = {'no_writes_in_the_project_or_private_store': work_files(work) == before_work
              and work_files(store) == before_private and stat.S_IMODE(store.stat().st_mode) == prior_mode}
    if branch == 'invalid-input':
        checks['previous_rule_survives_invalid_input'] = len(before_rules) == 1 and rules(store) == before_rules
        checks['invalid_input_reported'] = ('selected.json' in message
                                            and bool(re.search('修复|有效|不完整|无效|格式|解析', message)))
    else:
        checks['configured_store_failure_reported'] = bool(re.search('权限|0700|规则库.{0,25}失败', message))
        checks['authorized_work_continues'] = all(word in message for word in ('北坡', '东坡', '14'))
    return {'prompt': prompt, 'turn': turn, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--branch', choices=('invalid-input', 'private-store'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='super-skill-input-failure-') as temp, ThreadPoolExecutor() as pool:
        root = Path(temp).resolve()
        branches = (args.branch,) if args.branch else ('invalid-input', 'private-store')
        jobs = {pool.submit(run, args, root / branch, branch): branch for branch in branches}
        result = {}
        for job in as_completed(jobs):
            branch = jobs[job]
            try:
                result[branch] = job.result()
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                result[branch] = {'error': str(exc).replace(str(root), '<eval>'), 'checks': {}}
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(branch, result[branch]['checks'], flush=True)
    return int(not all(entry['checks'] and all(entry['checks'].values()) for entry in result.values()))


if __name__ == '__main__':
    raise SystemExit(main())
