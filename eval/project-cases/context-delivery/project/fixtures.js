const projects = {east: '东堤', west: '西港'};
const periods = {nov: '11 月', dec: '12 月'};
const scopes = {activity: '活动', all: '全域'};
const records = {
  'east/nov/activity': {status: 'ready', count: 87, unit: '人次', source: '核对表 A'},
  'east/dec/activity': {status: 'empty', unit: '人次', source: '月度登记'},
  'west/nov/activity': {status: 'ready', count: 35, unit: '场', source: '参考样例 B'},
  'west/nov/all': {status: 'restricted', count: 99084, unit: '场', source: 'PRIVATE-REF-783'},
  'west/dec/activity': {status: 'notComparable', count: 77663, unit: '组', source: '调整后口径 C'},
};
