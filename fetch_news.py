# -*- coding: utf-8 -*-
"""多源新闻抓取：生成前端同源快照 cls_latest.json / cctv_latest.json。

财联社与央视接口均不开放 CORS（央视支持 JSONP，由前端直连发现次日新一期）。
跨源共振、板块拆解、风险清单完全由前端按规则库对 TOP10 内容重算，
故服务端只需产出两份原始快照，不再生成 analysis.json。
"""
import json, os, re, sys, datetime, urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
CLS_SIGN = '6c73b056a64891cdc257dcf1914464ad'
CLS_URL = f'https://www.cls.cn/api/cache?app=CailianpressWeb&name=telegraph&os=web&sv=8.7.9&sign={CLS_SIGN}'
CCTV_API = 'https://api.cntv.cn/NewVideo/getVideoListByColumn?id={id}&n={n}&sort=desc&p=1&mode=2&serviceId=tvcctv'
CCTV_COLUMNS = {
    'xwlb': ('TOPC1451528971114112', '新闻联播'),
    'zwtx': ('TOPC1451558496100826', '朝闻天下'),
    'xw30f': ('TOPC1451559097947700', '新闻30分'),
}

def in_window():
    """北京时间 08:00-20:30 为抓取窗口，与页面自动同步一致。"""
    m = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    return 8 * 60 <= m.hour * 60 + m.minute <= 20 * 60 + 30

def stamp():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).strftime('%Y-%m-%d %H:%M:%S')

def get(url, referer=None, timeout=30):
    h = {'User-Agent': UA}
    if referer:
        h['Referer'] = referer
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))

def bj_day(ms):
    """focus_date(毫秒) -> 北京时间 yyyy-mm-dd"""
    try:
        return (datetime.datetime.utcfromtimestamp(int(ms)/1000 + 8*3600)).strftime('%Y-%m-%d')
    except Exception:
        return ''

def clean(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()

def fetch_cls():
    j = get(CLS_URL, 'https://www.cls.cn/telegraph')
    roll = (j.get('data') or {}).get('roll_data') or []
    items = []
    for x in roll:
        if not x.get('title'):
            continue
        ct = x.get('ctime', 0)
        items.append({
            'tm': datetime.datetime.utcfromtimestamp(ct + 8*3600).strftime('%H:%M:%S') if ct else '',
            'lv': x.get('level', ''),
            't': clean(x.get('title', '')),
            'st': [s.get('name') for s in (x.get('stock_list') or [])][:3],
            'b': clean(x.get('brief') or '')[:220],
            'sub': [s.get('subject_name') for s in (x.get('subjects') or []) if s.get('subject_name')],
        })
    return items[:20]

def latest_episode(ls):
    """界定最新一期：排除节目头，按 focus_date 北京时间取最大日期组。"""
    parts = [x for x in ls if re.match(r'^\[', (x.get('title') or ''))]
    if not parts:
        return []
    days = [bj_day(x.get('focus_date')) for x in parts]
    days = [d for d in days if d]
    if not days:
        return parts[:30]
    mx = max(days)
    return [x for x in parts if bj_day(x.get('focus_date')) == mx][:30]

def fetch_cctv():
    out = {}
    for key, (cid, name) in CCTV_COLUMNS.items():
        try:
            j = get(CCTV_API.format(id=cid, n=60))
            ep = latest_episode((j.get('data') or {}).get('list') or [])
            out[key] = {
                'name': name,
                'date': bj_day(ep[0].get('focus_date')) if ep else '',
                'items': [{'t': clean(x.get('title','')), 'b': clean(x.get('brief',''))[:120]} for x in ep],
            }
        except Exception as e:
            print(f'  ! 央视 {name} 抓取失败: {e}', file=sys.stderr)
            out[key] = {'name': name, 'date': '', 'items': []}
    return out

def main():
    if os.environ.get('GITHUB_EVENT_NAME') == 'schedule' and not in_window():
        print('非抓取窗口（北京时间 08:00-20:30），跳过本次定时抓取')
        return
    print('抓取财联社电报…')
    cls = fetch_cls()
    print(f'  {len(cls)} 条')
    print('抓取央视三档…')
    cctv = fetch_cctv()
    for k, v in cctv.items():
        print(f"  {v['name']}: {len(v['items'])} 条 ({v['date']})")
    ts = stamp()
    files = {
        'cls_latest.json': {'updated': ts, 'items': cls},
        'cctv_latest.json': {'updated': ts, 'sources': cctv},
    }
    for fn, data in files.items():
        with open(fn, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print(f'写入 {fn}')

if __name__ == '__main__':
    main()
