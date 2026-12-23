# -*- coding: utf-8 -*-
"""多源新闻抓取：生成前端同源快照 cls_latest.json / cctv_latest.json。

财联社与央视接口均不开放 CORS（央视支持 JSONP，由前端直连发现次日新一期）。
跨源共振、板块拆解、风险清单完全由前端按规则库对 TOP10 内容重算，
故服务端只需产出两份原始快照，不再生成 analysis.json。
"""
import json
import re
import sys
import datetime
import urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
# 财联社 web 接口静态签名；若接口变更导致连续抓取失败，需在此更新签名
CLS_SIGN = '6c73b056a64891cdc257dcf1914464ad'
CLS_URL = f'https://www.cls.cn/api/cache?app=CailianpressWeb&name=telegraph&os=web&sv=8.7.9&sign={CLS_SIGN}'
CCTV_API = 'https://api.cntv.cn/NewVideo/getVideoListByColumn?id={id}&n={n}&sort=desc&p=1&mode=2&serviceId=tvcctv'
CCTV_COLUMNS = {
    'xwlb': ('TOPC1451528971114112', '新闻联播'),
    'zwtx': ('TOPC1451558496100826', '朝闻天下'),
    'xw30f': ('TOPC1451559097947700', '新闻30分'),
}
BJ = datetime.timezone(datetime.timedelta(hours=8))


def stamp():
    return datetime.datetime.now(BJ).strftime('%Y-%m-%d %H:%M:%S')


def get(url, referer=None, timeout=20):
    h = {'User-Agent': UA}
    if referer:
        h['Referer'] = referer
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def bj_day(ms):
    """focus_date(毫秒) -> 北京时间 yyyy-mm-dd"""
    try:
        return datetime.datetime.fromtimestamp(int(ms) / 1000, BJ).strftime('%Y-%m-%d')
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
            'tm': datetime.datetime.fromtimestamp(ct, BJ).strftime('%H:%M:%S') if ct else '',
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
    days = [d for d in (bj_day(x.get('focus_date')) for x in parts) if d]
    if not days:
        return parts[:30]
    mx = max(days)
    return [x for x in parts if bj_day(x.get('focus_date')) == mx][:30]


def load_previous_cctv():
    """读取上一份央视快照，单档失败时保留旧值，避免空数据覆盖。"""
    try:
        with open('cctv_latest.json', encoding='utf-8') as f:
            return json.load(f).get('sources') or {}
    except Exception:
        return {}


def fetch_cctv(prev):
    out = {}
    for key, (cid, name) in CCTV_COLUMNS.items():
        try:
            j = get(CCTV_API.format(id=cid, n=60))
            ep = latest_episode((j.get('data') or {}).get('list') or [])
            if not ep:
                raise RuntimeError('未解析到节目条目')
            out[key] = {
                'name': name,
                'date': bj_day(ep[0].get('focus_date')),
                'items': [{'t': clean(x.get('title', '')), 'b': clean(x.get('brief', ''))[:120]} for x in ep],
            }
        except Exception as e:
            old = prev.get(key) or {}
            print(f'  ! 央视 {name} 抓取失败: {e}；保留旧快照', file=sys.stderr)
            out[key] = {
                'name': name,
                'date': old.get('date', ''),
                'items': old.get('items', []),
            }
    return out


def main():
    print('抓取财联社电报…')
    cls = fetch_cls()
    print(f'  {len(cls)} 条')
    if not cls:
        raise RuntimeError('财联社快照为空，中止写入以保留旧快照')

    print('抓取央视三档…')
    cctv = fetch_cctv(load_previous_cctv())
    for k, v in cctv.items():
        print(f"  {v['name']}: {len(v['items'])} 条 ({v['date']})")
    if not any(v['items'] for v in cctv.values()):
        raise RuntimeError('央视三档均无有效条目，中止写入以保留旧快照')

    ts = stamp()
    files = {
        'cls_latest.json': {'updated': ts, 'items': cls},
        'cctv_latest.json': {'updated': ts, 'sources': cctv},
    }
    for fn, data in files.items():
        text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        json.loads(text)  # 写入前校验可解析
        with open(fn, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'写入 {fn}（{len(text)} 字节）')


if __name__ == '__main__':
    main()
