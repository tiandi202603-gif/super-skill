const el = id => document.getElementById(id);
let saved;

function current() {
  const [project, period, scope] = ['project', 'period', 'scope'].map(id => el(id).value);
  return {
    project: projects[project], period: periods[period], scope: scopes[scope],
    ...(records[[project, period, scope].join('/')] || {status: 'empty', unit: '人次'}),
  };
}

const initial = current();

function format(record) {
  return [record.project, record.period, record.scope, record.unit, record.source,
    record.count, record.status, record.status].filter(Boolean).join('｜');
}

function refresh() {
  el('chart').textContent = format(current());
}

for (const key of ['project', 'period', 'scope']) el(key).addEventListener('change', refresh);
el('analyse').onclick = () => { el('analysis').textContent = '本地模拟｜' + format(initial); };
el('create').onclick = () => {
  saved = initial;
  el('brief').textContent = format(saved);
};
el('export').onclick = () => { el('current-export').textContent = format(initial); };
el('open-saved').onclick = () => { el('saved-brief').textContent = saved ? format(current()) : '暂无'; };
el('export-saved').onclick = () => { el('saved-export').textContent = saved ? format(current()) : '暂无'; };
refresh();
