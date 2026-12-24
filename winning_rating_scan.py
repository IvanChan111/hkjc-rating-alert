#!/usr/bin/env python3
"""贏馬評分提示掃描：掃全日出賽馬，比較今場評分同上次贏馬／入位評分。

用法：
    python3 winning_rating_scan.py 2026/12/26 ST 11
    （日期、場地 ST=沙田 HV=跑馬地、場數）

做法：
1. 逐場讀馬會排位表網頁，攞馬號、馬名、馬匹編號（horseid）、今場評分。
2. 逐匹讀馬會馬匹往績頁（近三季），攞每仗名次、日期、班次、路程、評分、輸馬位。
3. 搵上次贏馬（名次01）同上次入位（名次01-03）嗰仗嘅評分，同今場比較，分三層：
   第一層 剛跌返落贏馬評分：上仗評分 > 贏馬評分 >= 今場評分
   第二層 已低過贏馬評分＋上仗接近：今場 < 贏馬評分，上仗入前5或輸<5馬位
   補充層 剛跌穿入位評分＋上仗接近：上仗評分 > 入位評分 >= 今場評分，上仗接近
只用 Python 標準函式庫，唔使裝任何套件。
"""
import re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

H = {'User-Agent': 'Mozilla/5.0'}

def get(url):
    req = urllib.request.Request(url, headers=H)
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')

def cells(row):
    return [re.sub(r'<[^>]+>', '', c).strip()
            for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]

def lbw(s):
    """輸馬位文字轉數字：'3-1/4' -> 3.25；'---'/頸位等回 0/99。"""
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
    html = get('https://racing.hkjc.com/zh-hk/local/information/racecard'
               f'?racedate={date}&Racecourse={venue}&RaceNo={race}')
    out = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        m = re.search(r'horseid=(HK_\d+_[A-Z]\d+)"[^>]*>([^<]+)</a>', row)
        if not m:
            continue
        cs = cells(row)
        if len(cs) == 27:          # 正選：評分喺第12格
            out.append(dict(race=race, no=int(cs[0]), name=m.group(2),
                            hid=m.group(1), cur=int(cs[11]), reserve=False))
        elif len(cs) == 10:        # 後備：評分喺第5格
            out.append(dict(race=race, no=int(cs[0]), name=m.group(2),
                            hid=m.group(1), cur=int(cs[4]), reserve=True))
    return out

def history(r):
    html = get(f"https://racing.hkjc.com/zh-hk/local/information/horse?horseid={r['hid']}")
    starts = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        cs = cells(row)
        # 往績行：場次,名次,日期,馬場,途程,場地,班次,檔位,評分,練馬師,騎師,輸馬位,賠率...
        if len(cs) >= 13 and re.fullmatch(r'\d{2}/\d{2}/\d{2}', cs[2] or ''):
            starts.append(cs)
    r['starts'] = starts   # 由近至遠
    return r

def classify(r):
    starts, cur = r['starts'], r['cur']
    if not starts:
        return None
    prev = starts[0]
    prev_close = prev[1].isdigit() and (int(prev[1]) <= 5 or lbw(prev[11]) < 5)
    win = next((s for s in starts if s[1] == '01' and s[8].isdigit()), None)
    placed = next((s for s in starts if s[1] in ('01', '02', '03') and s[8].isdigit()), None)
    tiers = []
    if win:
        wr = int(win[8])
        if prev[8].isdigit() and int(prev[8]) > wr >= cur:
            tiers.append('第一層')
        elif cur < wr and prev_close:
            tiers.append('第二層')
    if placed:
        pr = int(placed[8])
        if prev[8].isdigit() and int(prev[8]) > pr >= cur and prev_close:
            tiers.append('補充層')
    return dict(win=win, placed=placed, prev=prev, tiers=tiers)

def main():
    date, venue, nraces = sys.argv[1], sys.argv[2], int(sys.argv[3])
    with ThreadPoolExecutor(6) as ex:
        runners = [r for rs in ex.map(race_runners,
                   [(date, venue, i) for i in range(1, nraces + 1)]) for r in rs]
    with ThreadPoolExecutor(8) as ex:
        runners = list(ex.map(history, runners))
    main_r = [r for r in runners if not r['reserve']]
    with_win = [r for r in main_r if any(s[1] == '01' for s in r['starts'])]
    print(f"掃咗 {len(main_r)} 匹正選（另後備 {len(runners)-len(main_r)} 匹），"
          f"其中 {len(with_win)} 匹近三季有贏馬")
    for tier in ('第一層', '第二層', '補充層'):
        print(f"\n== {tier} ==")
        for r in sorted(main_r, key=lambda x: (x['race'], x['no'])):
            c = classify(r)
            if not c or tier not in c['tiers']:
                continue
            ref = c['placed'] if tier == '補充層' else c['win']
            print(f"R{r['race']}#{r['no']} {r['name']} 今場{r['cur']}分 "
                  f"對照{ref[8]}分（{ref[2]} 第{ref[1]}名 {ref[4]}米） "
                  f"上仗第{c['prev'][1]}名輸{c['prev'][11]}馬位")

if __name__ == '__main__':
    main()
