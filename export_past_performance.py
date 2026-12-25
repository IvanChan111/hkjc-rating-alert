#!/usr/bin/env python3
"""匯出全日出賽馬往績做 CSV，方便俾其他 AI agent／程式分析。

用法：
    python3 export_past_performance.py 2026/12/26 ST 11 [輸出資料夾]
    （日期、場地 ST=沙田 HV=跑馬地、場數；輸出資料夾預設 exports/<日期>_<場地>）

輸出三個檔案：
- past_performance.csv：逐仗往績，一行一仗（近三季，馬會往績頁範圍）
- runners.csv：今場出賽名單，一行一匹（場次、馬號、評分、後備標記）
- README_data.md：欄位說明、來源、覆蓋同限制
只用 Python 標準函式庫。
"""
import csv, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

H = {'User-Agent': 'Mozilla/5.0'}

def get(url):
    req = urllib.request.Request(url, headers=H)
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')

def cells(row):
    return [re.sub(r'<[^>]+>', '', c).strip()
            for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]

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
        if len(cs) == 27:
            out.append(dict(race=race, no=int(cs[0]), name=m.group(2), hid=m.group(1),
                            brand=cs[4], rating=int(cs[11]), reserve=0))
        elif len(cs) == 10:
            out.append(dict(race=race, no=int(cs[0]), name=m.group(2), hid=m.group(1),
                            brand=m.group(1).split('_')[-1], rating=int(cs[4]), reserve=1))
    return out

def history(r):
    html = get(f"https://racing.hkjc.com/zh-hk/local/information/horse?horseid={r['hid']}")
    starts = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        cs = cells(row)
        if len(cs) >= 18 and re.fullmatch(r'\d{2}/\d{2}/\d{2}', cs[2] or ''):
            d, m, y = cs[2].split('/')
            starts.append([r['hid'], r['name'], r['brand'], f'20{y}-{m}-{d}', cs[0],
                           cs[1].lstrip('0') or '0', cs[3].replace('&quot;', '"'),
                           cs[4], cs[5], cs[6], cs[7], cs[8], cs[9], cs[10], cs[11],
                           cs[12], cs[13], cs[14], cs[15], cs[16], cs[17]])
    starts.sort(key=lambda x: x[3])
    r['starts'] = starts
    return r

PP_HEADER = ['horse_id', 'horse_name', 'brand_no', 'race_date', 'race_no', 'place',
             'venue_course', 'distance_m', 'going', 'race_class', 'draw', 'rating',
             'trainer', 'jockey', 'lbw', 'win_odds', 'actual_wt_lbs',
             'running_position', 'finish_time', 'declared_wt_lbs', 'gear']

README = """# 往績數據說明

- 賽日：{date} {venue}，共 {nraces} 場
- 來源：香港賽馬會排位表同馬匹往績頁，匯出日期見檔案時間
- 覆蓋：正選 {nmain} 匹、後備 {nres} 匹；past_performance.csv 共 {nrows} 行往績

## 檔案
- `runners.csv`：今場出賽名單，一行一匹
  - race 場次、no 馬號、horse_id 馬匹編號、horse_name 馬名、brand_no 烙號
  - rating 今場評分、reserve 1=後備 0=正選
- `past_performance.csv`：逐仗往績，一行一仗，由舊至新
  - race_date 日期（YYYY-MM-DD）、race_no 賽事編號、place 名次
  - venue_course 馬場／跑道、distance_m 路程（米）、going 場地狀況
  - race_class 班次、draw 檔位、rating 該仗評分
  - trainer 練馬師、jockey 騎師、lbw 輸馬位（原文，如 3-1/4、頸位）
  - win_odds 獨贏賠率、actual_wt_lbs 實際負磅（磅）
  - running_position 沿途走位、finish_time 完成時間
  - declared_wt_lbs 排位體重（磅）、gear 配備

## 限制
- 往績頁只顯示近三季，更早嘅賽績唔喺度，唔好當係全部生涯紀錄。
- 海外賽績評分可能係「--」；初出馬往績係空。
- lbw 係原文文字，要計數先轉做數字（3-1/4 = 3.25）。
"""

def main():
    date, venue, nraces = sys.argv[1], sys.argv[2], int(sys.argv[3])
    outdir = sys.argv[4] if len(sys.argv) > 4 else \
        os.path.join('exports', f"{date.replace('/', '-')}_{venue}")
    os.makedirs(outdir, exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        runners = [r for rs in ex.map(race_runners,
                   [(date, venue, i) for i in range(1, nraces + 1)]) for r in rs]
    with ThreadPoolExecutor(8) as ex:
        runners = list(ex.map(history, runners))
    runners.sort(key=lambda r: (r['race'], r['reserve'], r['no']))
    with open(os.path.join(outdir, 'runners.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['race', 'no', 'horse_id', 'horse_name', 'brand_no', 'rating', 'reserve'])
        for r in runners:
            w.writerow([r['race'], r['no'], r['hid'], r['name'], r['brand'],
                        r['rating'], r['reserve']])
    nrows = 0
    with open(os.path.join(outdir, 'past_performance.csv'), 'w', newline='',
              encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(PP_HEADER)
        for r in runners:
            w.writerows(r['starts'])
            nrows += len(r['starts'])
    nmain = sum(1 for r in runners if not r['reserve'])
    with open(os.path.join(outdir, 'README_data.md'), 'w', encoding='utf-8') as f:
        f.write(README.format(date=date, venue=venue, nraces=nraces, nmain=nmain,
                              nres=len(runners) - nmain, nrows=nrows))
    print(f"已匯出到 {outdir}：正選 {nmain} 匹、後備 {len(runners)-nmain} 匹、"
          f"往績 {nrows} 行")

if __name__ == '__main__':
    main()
