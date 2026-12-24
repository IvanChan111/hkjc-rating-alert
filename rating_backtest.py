#!/usr/bin/env python3
"""回測「低過贏馬／入位評分」訊號：用過去賽日賽果對返賽前分類。

用法：python3 rating_backtest.py
預設回測 2026 年 12 月七個賽日（2/6/9/13/16/20/23 日）。
做法：讀賽果頁攞名次同賠率；讀每匹馬往績頁，搵返嗰日嗰行，
佢之後嘅行就係賽前往績，用嚟計上次贏馬／入位評分，避免用到賽後資料。
"""
import json, re, statistics, urllib.request
from concurrent.futures import ThreadPoolExecutor

H = {'User-Agent': 'Mozilla/5.0'}
MEETINGS = [('2026/12/02', 'HV', 9), ('2026/12/06', 'ST', 11),
            ('2026/12/09', 'HV', 9), ('2026/12/13', 'ST', 11),
            ('2026/12/16', 'HV', 9), ('2026/12/20', 'ST', 11),
            ('2026/12/23', 'HV', 9)]

def get(url):
    req = urllib.request.Request(url, headers=H)
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')

def cells(row):
    return [re.sub(r'<[^>]+>', '', c).strip()
            for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]

def lbw(s):
    total = 0.0
    for p in s.strip().split('-'):
        if '/' in p:
            a, b = p.split('/'); total += int(a) / int(b)
        elif p.isdigit():
            total += int(p)
        else:
            return 99.0
    return total

def race_runners(args):
    date, venue, race = args
    html = get('https://racing.hkjc.com/zh-hk/local/information/localresults'
               f'?racedate={date}&Racecourse={venue}&RaceNo={race}')
    out = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        m = re.search(r'horseid=(HK_\d+_[A-Z]\d+)"[^>]*>([^<]+)</a>', row)
        if not m:
            continue
        cs = cells(row)
        if len(cs) < 12 or not cs[0].isdigit():
            continue
        out.append(dict(date=date, race=race, place=int(cs[0]), name=m.group(2),
                        hid=m.group(1), odds=cs[11]))
    return out

def history(hid):
    try:
        html = get(f'https://racing.hkjc.com/zh-hk/local/information/horse?horseid={hid}')
    except Exception:
        return hid, []
    starts = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        cs = cells(row)
        if len(cs) >= 13 and re.fullmatch(r'\d{2}/\d{2}/\d{2}', cs[2] or ''):
            starts.append(cs)
    return hid, starts

def num(s):
    return int(s) if s and s.isdigit() else None

def build_rows(runners):
    rows = []
    for r in runners:
        d = r['date']; key = f"{d[8:10]}/{d[5:7]}/{d[2:4]}"
        starts = r['starts']
        idx = [i for i, s in enumerate(starts) if s[2] == key]
        if not idx:
            continue
        i = idx[0]; cur = num(starts[i][8])
        if cur is None:
            continue
        prior = starts[i + 1:]   # 賽前往績，由近至遠
        def last(pred):
            return next((s for s in prior if pred(s) and num(s[8]) is not None), None)
        w = last(lambda s: s[1] == '01')
        p = last(lambda s: s[1] in ('01', '02', '03'))
        prev = prior[0] if prior else None
        rows.append(dict(place=r['place'], cur=cur,
                         odds=float(r['odds']) if r['odds'].replace('.', '').isdigit() else None,
                         wr=num(w[8]) if w else None, pr=num(p[8]) if p else None,
                         prevrating=num(prev[8]) if prev else None,
                         prevplace=int(prev[1]) if prev and prev[1].isdigit() else None,
                         prevlbw=lbw(prev[11]) if prev else None))
    return rows

def stat(name, sel):
    n = len(sel)
    if not n:
        print(f"{name}: n=0"); return
    wins = sum(x['place'] == 1 for x in sel)
    places = sum(x['place'] <= 3 for x in sel)
    odds = [x['odds'] for x in sel if x['odds']]
    print(f"{name}: n={n} 勝出 {wins} ({wins/n*100:.1f}%) "
          f"入位 {places} ({places/n*100:.1f}%) 中位賠率 {statistics.median(odds):.1f}")

def main():
    tasks = [(d, v, r) for d, v, n in MEETINGS for r in range(1, n + 1)]
    with ThreadPoolExecutor(8) as ex:
        runners = [r for rs in ex.map(race_runners, tasks) for r in rs]
    uniq = list({r['hid'] for r in runners})
    print(f"出賽馬 {len(runners)} 匹，獨立馬匹 {len(uniq)} 匹，讀往績中…")
    with ThreadPoolExecutor(10) as ex:
        done = dict(ex.map(history, uniq))
    for r in runners:
        r['starts'] = done[r['hid']]
    rows = build_rows(runners)
    print(f"成功配對 {len(rows)} 匹")
    stat('全部', rows)
    for label, key in [('贏馬評分', 'wr'), ('入位評分', 'pr')]:
        has = [x for x in rows if x[key] is not None]
        below = [x for x in has if x['cur'] <= x[key]]
        cross = [x for x in below if x['prevrating'] and x['prevrating'] > x[key]]
        close = lambda x: x['prevplace'] and (x['prevplace'] <= 5 or x['prevlbw'] < 5)
        print(f"\n-- 上次{label}（有紀錄 {len(has)} 匹）")
        stat(' 今場<=對照', below)
        stat(' 今場>對照', [x for x in has if x['cur'] > x[key]])
        stat(' 剛跌穿', cross)
        stat(' 剛跌穿＋上仗接近', [x for x in cross if close(x)])
        stat(' 剛跌穿＋上仗唔接近', [x for x in cross if not close(x)])

if __name__ == '__main__':
    main()
