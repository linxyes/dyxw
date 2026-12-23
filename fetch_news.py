# -*- coding: utf-8 -*-
"""多源新闻抓取：生成前端同源快照 cls_latest.json / cctv_latest.json / cls_hot.json。

财联社与央视接口均不开放 CORS（央视支持 JSONP，由前端直连发现次日新一期）。
跨源共振、板块拆解、风险清单完全由前端按规则库重算，
故服务端只需产出原始快照，不再生成 analysis.json。

财联社口径：
- cls_latest.json.items：仅 A/B 级加红电报（展示层）
- cls_latest.json.all_items：全量电报（分析层）
- cls_hot.json：财联社热点资讯榜 TOP20（带阅读量，分析层 + 热榜模块）
"""
import hashlib
import json
import re
import sys
import datetime
import urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
# 财联社 web 接口静态签名；若接口变更导致连续抓取失败，需在此更新签名
CLS_SIGN = '6c73b056a64891cdc257dcf1914464ad'
CLS_URL = f'https://www.cls.cn/api/cache?app=CailianpressWeb&name=telegraph&os=web&sv=8.7.9&sign={CLS_SIGN}'
# 财联社热榜前端签名算法：sign = md5(sha1(params))
HOT_PARAMS = 'app=cailianpress&os=android&sv=862'
HOT_SIGN = hashlib.md5(hashlib.sha1(HOT_PARAMS.encode()).hexdigest().encode()).hexdigest()
HOT_URL = f'https://api3.cls.cn/v1/hot_list?{HOT_PARAMS}&sign={HOT_SIGN}'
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


def load_previous(fn, key):
    """读取上一份快照的指定字段，单源失败时保留旧值，避免空数据覆盖。"""
    try:
        with open(fn, encoding='utf-8') as f:
            return json.load(f).get(key) or []
    except Exception:
        return []


def fetch_hot(prev):
    """财联社热点资讯榜 TOP20（每 30 分钟更新一次）。"""
    try:
        j = get(HOT_URL, 'https://api3.cls.cn/quote/toplist?app=cailianpress&sv=862&os=android')
        if j.get('errno') != 0:
            raise RuntimeError('errno=' + str(j.get('errno')))
        items = []
        for x in (j.get('data') or []):
            t = clean(x.get('title', ''))
            if not t:
                continue
            ct = x.get('ctime', 0)
            items.append({
                't': t,
                'b': clean(x.get('brief') or '')[:300],
                'n': x.get('readNum', 0),
                'tm': datetime.datetime.fromtimestamp(ct, BJ).strftime('%H:%M') if ct else '',
                'st': [s.get('name') for s in (x.get('stock_list') or []) if s.get('name')][:3],
            })
        if not items:
            raise RuntimeError('榜单为空')
        return items[:20]
    except Exception as e:
        print(f'  ! 财联社热榜抓取失败: {e}；保留旧快照', file=sys.stderr)
        return prev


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


def write_json(fn, data):
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    json.loads(text)  # 写入前校验可解析
    with open(fn, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'写入 {fn}（{len(text)} 字节）')


def main():
    print('抓取财联社电报…')
    cls_all = fetch_cls()
    cls_red = [x for x in cls_all if x.get('lv') in ('A', 'B')]
    print(f'  全量 {len(cls_all)} 条，加红 {len(cls_red)} 条')
    if not cls_all:
        raise RuntimeError('财联社快照为空，中止写入以保留旧快照')

    print('抓取财联社热榜…')
    hot = fetch_hot(load_previous('cls_hot.json', 'items'))
    print(f'  {len(hot)} 条')

    print('抓取央视三档…')
    cctv = fetch_cctv(load_previous('cctv_latest.json', 'sources'))
    for k, v in cctv.items():
        print(f"  {v['name']}: {len(v['items'])} 条 ({v['date']})")
    if not any(v['items'] for v in cctv.values()):
        raise RuntimeError('央视三档均无有效条目，中止写入以保留旧快照')

    ts = stamp()
    write_json('cls_latest.json', {'updated': ts, 'items': cls_red, 'all_items': cls_all})
    write_json('cls_hot.json', {'updated': ts, 'items': hot})
    write_json('cctv_latest.json', {'updated': ts, 'sources': cctv})


if __name__ == '__main__':
    main()
