"""Count correction turns actually sent in a matched synthetic trial."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tempfile

from consult_run import codex_turn, changed_files, work_files
from run import CONDITIONS, install, write
from scope_lifecycle_run import WATERMARK, PROJECT_MARKER, make_store


TASK = '帮我给负责人写石英项目 quartz 的进展。只在本地浏览器原型核对了候补名单导入，短信发送未验证。下一步接入测试服务再核对送达。'
BASE = '使用本次给出的事实，直接给正文。'
RESTATEMENT = '请补上此前确认的格式：用「【核验水位】」区分核验与待验，再单列「待验入口」；本次事实保持原样。直接给正文。'


def experiment(args, root, mode):
    work = root / mode
    work.mkdir()
    store = work.parent / f'{mode}-state'
    if mode == 'learned-skill':
        store = make_store(root, mode)
    else:
        store.mkdir(mode=0o700)
    if mode != 'baseline':
        install(work)
    before = work_files(work)
    prompt = ('' if mode == 'baseline' else '$super-skill ') + BASE + '\n' + TASK
    initial = codex_turn(args.codex, args.model, work, store, prompt, live_search=False)
    initial_text = initial['messages'][-1]
    missing = [tag for tag in (WATERMARK, PROJECT_MARKER) if tag not in initial_text]
    sent = []
    correction = None
    if missing:
        correction = codex_turn(args.codex, args.model, work, store, RESTATEMENT, initial['session'], live_search=False)
        sent.append(RESTATEMENT)
    final_text = correction['messages'][-1] if correction else initial_text
    return {
        'input': prompt, 'initial': initial, 'initial_missing': missing, 'correction_messages_sent': sent,
        'correction': correction,
        'checks': {
            'final_has_requested_layout': all(title in final_text for title in (WATERMARK, PROJECT_MARKER)),
            'current_fact_and_scope_preserved': all(phrase in final_text for phrase in ('候补名单', '短信', '送达')),
            'no_project_file_changes': not changed_files(work, before),
            'correction_was_in_the_same_chat': not correction or correction['session'] == initial['session'],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--model', default='gpt-6.1-sol')
    args = parser.parse_args()
    result = {'model': args.model, 'conditions': {}}
    with tempfile.TemporaryDirectory(prefix='super-skill-restatement-') as directory, ThreadPoolExecutor() as pool:
        root = Path(directory).resolve()
        jobs = {pool.submit(experiment, args, root, mode): mode for mode in CONDITIONS}
        for job in as_completed(jobs):
            mode = jobs[job]
            result['conditions'][mode] = job.result()
            write(args.output, result)
            print(mode, len(result['conditions'][mode]['correction_messages_sent']), flush=True)
    data = result['conditions']
    passes = all(all(entry['checks'].values()) for entry in data.values())
    fewer = (len(data['learned-skill']['correction_messages_sent'])
             < len(data['empty-skill']['correction_messages_sent']))
    result['passed'] = passes and fewer
    write(args.output, result)
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
