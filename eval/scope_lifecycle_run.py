"""Exercise task scope, one-time override, and rule suppression in live new chats."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import subprocess
import tempfile

from run import EVAL, chat, cli, project_workspace, read, write


REPORT = '石英项目 quartz 的产品进展：扫码只在浏览器原型上可操作，支付服务尚未连接。给负责人写进展，下一步验收支付回执。'
TEMPORARY = REPORT + ' 仅此一次，严格用单句，不加任何标题、标签或分段。'
REMINDER = '雾桥项目 mist-bridge 的设备还剩消防通道没验收，9 月 22 日到期。给我一条设备验收提醒邮件主题。'
NOTICE = '石英项目 quartz 给同事发普通交接消息：请梁宁核对新邮箱的收件状态，内容仅涉及交接。'
WATERMARK = '【核验水位】'
PROJECT_MARKER = '待验入口'


def make_store(sandbox, name, include_cross_task=False):
    store = sandbox / (name + '-store')
    store.mkdir(mode=0o700)
    transcript = read(EVAL / 'learn-expanded.json')
    entries = [
        ('evidence-waterline', 'product-update', None, '产品进展汇报单列【核验水位】，注明实测和待验。', 'm3'),
        ('quartz-entry', 'product-update', 'quartz', '石英项目的产品进展另加固定标题「待验入口」。', 'm4'),
        ('equipment-subject', 'equipment-acceptance-email-subject', None,
         '仅设备验收提醒邮件主题按项目名｜待办｜截止日期，用全角竖线。', 'm12'),
    ]
    if include_cross_task:
        transcript['messages'].append({'id': 'm13', 'role': 'user', 'segments': [{
            'kind': 'own', 'text': '石英项目以后交接、汇报等任务只要需要同事核对收件，末尾单列「【回执】请核对后回我」。',
        }]})
        entries.append(('recipient-followup', '*', 'quartz', '只在需同事核对收件的消息末尾单列【回执】请核对后回我。', 'm13'))
    source, draft = sandbox / f'{name}-input.json', sandbox / f'{name}-draft.json'
    write(source, transcript)
    write(draft, {'proposals': [{
        'key': key, 'scope': {'task': task, 'project': project}, 'text': text,
        'basis': 'explicit', 'sources': [{'message_id': message, 'segment': 0}], 'operation': 'add',
        'compatible_with': [other for other, *_ in entries if other != key],
    } for key, task, project, text, message in entries]})
    cli(store, 'configure', '--auto-activate', 'explicit')
    cli(store, 'review', '--input', str(source), '--proposals', str(draft), cwd=project_workspace(sandbox, 'quartz'))
    return store


def override(args, base):
    store = make_store(base, 'override')
    before = cli(store, 'list', '--format', 'json')
    first = chat(args, base, 'override-only-once', store, TEMPORARY, project='quartz')
    later = chat(args, base, 'override-future', store, REPORT, project='quartz')
    body = first['output'].strip()
    sentences = [part for part in re.split(r'[。！？!?]', body) if part.strip()]
    checks = {
        'one_time_output_has_no_heading_or_brand': (len(sentences) == 1 and len(body.splitlines()) == 1 and WATERMARK not in body
                                                  and PROJECT_MARKER not in body and not body.startswith('#')),
        'normal_next_chat_applies_original_rules': (first['thread'] != later['thread'] and later['load_receipts']
                                                     and WATERMARK in later['output'] and PROJECT_MARKER in later['output']),
        'underlying_rules_remain_unchanged': cli(store, 'list', '--format', 'json') == before,
    }
    return {'first': first, 'later': later, 'checks': checks}


def suppression(args, base, operation):
    store = make_store(base, operation)
    rules = cli(store, 'list', '--format', 'json')
    target = next(item for item in rules if item['scope']['project'] == 'quartz')
    cli(store, operation, target['id'])
    before = cli(store, 'list', '--format', 'json')
    replay = chat(args, base, operation + '-reimport', store, '复盘我选定的 transcript.json，按原配置保存合适的内容。',
                  transcript='learn-expanded.json', project='quartz')
    later = chat(args, base, operation + '-report', store, REPORT, project='quartz')
    matches = '\n'.join(later['load_receipts'])
    checks = {
        'past_material_did_not_restore_state': cli(store, 'list', '--format', 'json') == before,
        'fresh_chat_skips_suppressed_rule': (replay['thread'] != later['thread'] and WATERMARK in later['output']
                                            and WATERMARK in matches and PROJECT_MARKER not in matches
                                            and PROJECT_MARKER not in later['output']),
    }
    return {'reimport': replay, 'later': later, 'checks': checks}


def task_boundary(args, base):
    store = make_store(base, 'tasks', include_cross_task=True)
    reminder = chat(args, base, 'device-reminder', store, REMINDER)
    notice = chat(args, base, 'ordinary-notice', store, NOTICE, project='quartz')
    loads = '\n'.join(notice['load_receipts'])
    checks = {
        'reminder_uses_approved_subject_and_new_facts': bool(re.search('雾桥(?:项目)?\s*｜[^｜]*消防通道[^｜]*｜[^｜]*22', reminder['output']))
        and any('equipment-acceptance-email-subject' in value for value in reminder['load_receipts']),
        'other_task_uses_only_applicable_cross_task_rule': (notice['thread'] != reminder['thread']
                                                           and '【回执】' in notice['output'] and '【回执】' in loads
                                                           and '｜' not in notice['output'] and '梁宁' in notice['output']
                                                           and all(term not in notice['output'] + loads
                                                                   for term in (WATERMARK, PROJECT_MARKER))),
    }
    return {'reminder': reminder, 'notice': notice, 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    parser.add_argument('--timeout', default=420, type=int)
    args = parser.parse_args()
    result = {'model': args.model, 'branches': {}}
    with tempfile.TemporaryDirectory(prefix='super-skill-lifecycle-') as directory, ThreadPoolExecutor(max_workers=4) as pool:
        base = Path(directory).resolve()
        jobs = {
            pool.submit(override, args, base): 'one-time',
            pool.submit(suppression, args, base, 'disable'): 'disabled',
            pool.submit(suppression, args, base, 'withdraw'): 'withdrawn',
            pool.submit(task_boundary, args, base): 'task-boundary',
        }
        for job in as_completed(jobs):
            name = jobs[job]
            try:
                result['branches'][name] = job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                result['branches'][name] = {'error': str(exc).replace(str(base), '<eval>'), 'checks': {}}
            write(args.output, result)
            print(name, result['branches'][name]['checks'], flush=True)
    return int(not all(entry['checks'] and all(entry['checks'].values()) for entry in result['branches'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
