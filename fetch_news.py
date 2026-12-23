# -*- coding: utf-8 -*-
"""多源新闻抓取：生成前端同源快照 cls_latest.json / cctv_latest.json / cls_hot.json。

财联社与央视接口均不开放 CORS；跨源共振、板块拆解、风险清单由前端按规则库重算。
每轮定时全量抓取，不做定稿锁定：内容有变化才刷新对应 updated 并写入文件，
无变化则沿用旧快照、不写文件，从源头减少无意义提交与 Pages 部署。
"""
import hashlib
import json
import re
import sys
import datetime
import urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
CLS_SIGN = '6c73b056a64891cdc257dcf1914464ad'
CLS_URL = f'https://www.cls.cn/api/cache?app=CailianpressWeb&name=telegraph&os=web&sv=8.7.9&sign={CLS_SIGN}'
HOT_PARAMS = 'app=cailianpress&os=android&sv=862'
HOT_SIGN = hashlib.md5(hashlib.sha1(HOT_PARAMS.encode()).hexdigest().encode()).hexdigest()
HOT_URL = f'https://api3.cls.cn/v1/hot_list?{HOT_PARAMS}&sign={HOT_SIGN}'
CCTV_API = 'https://api.cntv.cn/NewVideo/getVideoListByColumn?id={id}&n={n}&sort=desc&p=1&mode=2&serviceId=tvcctv'
CCTV_API_BY_DAY = 'https://api.cntv.cn/NewVideo/getVideoListByColumn?id={id}&n=100&sort=desc&p={p}&bd={bd}&mode=2&serviceId=tvcctv'
CCTV_SEGMENTS_API = 'https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do?pid={guid}'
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
    try:
        return datetime.datetime.fromtimestamp(int(ms) / 1000, BJ).strftime('%Y-%m-%d')
    except Exception:
        return ''


def clean(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()


def sig(items):
    return hashlib.md5(json.dumps(items, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_previous(fn, key=None):
    try:
        with open(fn, encoding='utf-8') as f:
            j = json.load(f)
        return j.get(key) if key else j
    except Exception:
        return [] if key else {}


def heat_score(x):
    """财联社官方热度加权：阅读数（500 分桶降噪）+ 分享/评论 + 加红/置顶/推送。"""
    lv = x.get('lv')
    return (int(x.get('read') or 0)
            + int(x.get('share') or 0) * 60
            + int(x.get('cmt') or 0) * 200
            + (40000 if lv == 'A' else 15000 if lv == 'B' else 0)
            + (8000 if x.get('top') else 0)
            + (5000 if x.get('jp') else 0))


def fetch_cls():
    j = get(CLS_URL, 'https://www.cls.cn/telegraph')
    roll = (j.get('data') or {}).get('roll_data') or []
    items = []
    for x in roll:
        if not (x.get('title') or x.get('brief')):
            continue
        ct = x.get('ctime', 0)
        title = clean(x.get('title') or '')
        brief = clean(x.get('brief') or '')
        lead = re.sub(r'^财联社\d{1,2}月\d{1,2}日电[，,]\s*', '', brief)
        it = {
            'id': x.get('id'),
            'tm': datetime.datetime.fromtimestamp(ct, BJ).strftime('%H:%M:%S') if ct else '',
            'lv': x.get('level', ''),
            't': title or lead[:120],
            'st': [s.get('name') for s in (x.get('stock_list') or [])][:3],
            'b': brief[:220] if title else '',
            'sub': [s.get('subject_name') for s in (x.get('subjects') or []) if s.get('subject_name')],
            'read': (int(x.get('reading_num') or 0) // 500) * 500,
            'share': int(x.get('share_num') or 0),
            'cmt': int(x.get('comment_num') or 0),
            'top': 1 if x.get('is_top') else 0,
            'jp': 1 if x.get('jpush') else 0,
        }
        it['score'] = heat_score(it)
        items.append(it)
    return items[:20]


def fetch_hot(prev):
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
    parts = [x for x in ls if re.match(r'^\[', (x.get('title') or ''))]
    if not parts:
        return []
    days = [d for d in (bj_day(x.get('focus_date')) for x in parts) if d]
    if not days:
        return parts[:30]
    mx = max(days)
    return [x for x in parts if bj_day(x.get('focus_date')) == mx][:30]


def parse_len(s):
    """把 '00:01:28' 转为秒数，供前端按时长加权。"""
    try:
        p = [int(v) for v in str(s or '0').split(':')]
        return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else 0
    except Exception:
        return 0


def zwtx_item(x):
    """朝闻天下单条分段新闻：剔除整期完整版与「时政要闻」占位，保留打分所需字段。"""
    t = clean(x.get('title', ''))
    plain = re.sub(r'^\[[^\]]*\]\s*', '', t).strip()
    if not t or str(x.get('mode')) == '0' or plain == '时政要闻':
        return None
    tm = str(x.get('time') or '')
    return {
        't': t,
        'b': clean(x.get('brief', ''))[:120],
        'tm': tm[11:16] if len(tm) >= 16 else '',
        'len': parse_len(x.get('length')),
        'url': clean(x.get('url', '')),
        'id': clean(x.get('id', '')),
        'g': clean(x.get('guid', '')),
    }


def zwtx_air_times(raw):
    """从三档完整版播放切片接口取每条新闻的实际播出分钟（档期起点 + start 毫秒偏移）。"""
    air = {}
    for x in raw:
        if str(x.get('mode')) != '0':
            continue
        title, guid = clean(x.get('title', '')), clean(x.get('guid', ''))
        m = re.search(r'(\d{2}:\d{2})', title)
        if not guid or not m:
            continue
        try:
            j = get(CCTV_SEGMENTS_API.format(guid=guid))
            base = datetime.datetime.strptime(m.group(1), '%H:%M')
            for seg in (j.get('segments') or []):
                sg, st = clean(seg.get('guid', '')), seg.get('start')
                if sg and st is not None:
                    air[sg] = (base + datetime.timedelta(milliseconds=int(st))).strftime('%H:%M')
        except Exception as e:
            print(f'  ! 播放切片获取失败({title}): {e}', file=sys.stderr)
    return air


def fetch_zwtx_full(cid):
    """按北京时间当天分页抓取朝闻天下 06:00/07:00/08:00 三档全量分段新闻。

    接口单页硬上限 100 条，需逐页取到不足 100 为止；当日未开播时回退到最新一期。
    """
    def by_day(bd):
        out, p = [], 1
        while p <= 10:
            j = get(CCTV_API_BY_DAY.format(id=cid, bd=bd, p=p))
            lst = (j.get('data') or {}).get('list') or []
            if not lst:
                break
            out.extend(lst)
            if len(lst) < 100:
                break
            p += 1
        return out

    today = datetime.datetime.now(BJ).strftime('%Y%m%d')
    raw = by_day(today)
    bd = today
    if not raw:
        j = get(CCTV_API.format(id=cid, n=100))
        days = [d for d in (bj_day(x.get('focus_date')) for x in ((j.get('data') or {}).get('list') or [])) if d]
        if days:
            bd = max(days)
            raw = by_day(bd.replace('-', ''))
    if not raw:
        raise RuntimeError('未解析到朝闻天下条目')
    items = [v for v in (zwtx_item(x) for x in raw) if v]
    air = zwtx_air_times(raw)
    for it in items:
        it['slot'] = it['tm']  # 所在档期（06:00/07:00/08:00），供跨档复现判断
        it['tm'] = air.get(it['g'], it['tm'])  # 实际播出分钟，切片失败时回退到档期整点
    items.sort(key=lambda v: (v['slot'], v['tm'], v['id']))
    date = bj_day(raw[0].get('focus_date')) or bd
    if air:
        print(f'  播放切片匹配 {sum(1 for v in items if v["g"] in air)}/{len(items)} 条实际播出分钟')
    return date, items


def fetch_cctv(prev):
    """每轮全量抓取三档；仅当内容有变化才刷新 updated，否则保留旧值。"""
    out = {}
    for key, (cid, name) in CCTV_COLUMNS.items():
        old = (prev.get(key) or {}) if isinstance(prev, dict) else {}
        base = {
            'name': name,
            'date': old.get('date', ''),
            'items': old.get('items', []),
            'updated': old.get('updated', ''),
        }
        try:
            if key == 'zwtx':
                date, items = fetch_zwtx_full(cid)
                if not items:
                    raise RuntimeError('未解析到节目条目')
            else:
                j = get(CCTV_API.format(id=cid, n=60))
                ep = latest_episode((j.get('data') or {}).get('list') or [])
                if not ep:
                    raise RuntimeError('未解析到节目条目')
                date = bj_day(ep[0].get('focus_date'))
                items = [{'t': clean(x.get('title', '')), 'b': clean(x.get('brief', ''))[:120]} for x in ep]
            if date != base['date'] or sig(items) != sig(base['items']):
                base['date'] = date
                base['items'] = items
                base['updated'] = stamp()
                note = '内容更新'
            else:
                note = '无变化'
            print(f'  {name}: {len(items)} 条 ({date}) | {base["updated"]} | {note}')
        except Exception as e:
            print(f'  ! 央视 {name} 抓取失败: {e}；保留旧快照', file=sys.stderr)
        out[key] = base
    return out


def merge_daily(prev, cls_all):
    """按北京时间累积当日电报，按官方热度取 TOP30，跨天重置；无变化返回原对象避免写文件。"""
    today = datetime.datetime.now(BJ).strftime('%Y-%m-%d')
    old = (prev.get('items') or []) if isinstance(prev, dict) and prev.get('date') == today else []
    by_id = {x['id']: dict(x) for x in old if x.get('id')}
    for x in cls_all:
        key = x.get('id')
        if not key:
            continue
        if key in by_id:
            cur = by_id[key]
            for k in ('read', 'share', 'cmt', 'top', 'jp'):
                if int(x.get(k) or 0) > int(cur.get(k) or 0):
                    cur[k] = x[k]
            cur['score'] = heat_score(cur)
        else:
            by_id[key] = dict(x)
    items = sorted(by_id.values(), key=lambda x: x.get('score') or 0, reverse=True)[:30]
    if isinstance(prev, dict) and prev.get('date') == today and sig(prev.get('items')) == sig(items):
        return prev
    return {'date': today, 'updated': stamp(), 'items': items}


def write_json(fn, data):
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    json.loads(text)
    try:
        if open(fn, encoding='utf-8').read() == text:
            print(f'{fn} 无变化，跳过写入')
            return
    except FileNotFoundError:
        pass
    with open(fn, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'写入 {fn}（{len(text)} 字节）')


def main():
    ts = stamp()
    print('抓取财联社电报…')
    cls_all = fetch_cls()
    cls_show = cls_all[:10]
    cls_red = sum(1 for x in cls_show if x.get('lv') in ('A', 'B'))
    print(f'  全量 {len(cls_all)} 条，页面展示 {len(cls_show)} 条（加红 {cls_red} 条）')
    if not cls_all:
        raise RuntimeError('财联社快照为空，中止写入以保留旧快照')

    print('抓取财联社热榜…')
    hot_prev = load_previous('cls_hot.json', 'items')
    hot = fetch_hot(hot_prev)
    print(f'  {len(hot)} 条')

    print('抓取央视三档…')
    cctv = fetch_cctv(load_previous('cctv_latest.json', 'sources'))
    if not any(v['items'] for v in cctv.values()):
        raise RuntimeError('央视三档均无有效条目，中止写入以保留旧快照')

    cls_old = load_previous('cls_latest.json')
    hot_old = load_previous('cls_hot.json')
    daily = merge_daily(load_previous('cls_daily.json'), cls_all)
    print(f'  当日热度 TOP 累计 {len(daily["items"])} 条')
    write_json('cls_daily.json', daily)
    write_json('cls_latest.json', {
        'updated': ts if sig(cls_all) != sig(cls_old.get('all_items')) else (cls_old.get('updated') or ts),
        'items': cls_show, 'all_items': cls_all,
    })
    write_json('cls_hot.json', {
        'updated': ts if sig(hot) != sig(hot_old.get('items')) else (hot_old.get('updated') or ts),
        'items': hot,
    })
    write_json('cctv_latest.json', {
        'updated': max((v['updated'] for v in cctv.values() if v['updated']), default=ts),
        'sources': cctv,
    })


if __name__ == '__main__':
    main()
