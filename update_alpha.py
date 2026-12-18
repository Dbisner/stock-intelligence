#!/usr/bin/env python3
"""One daily Alpha Vantage snapshot, up to 25 tickers; no third-party packages."""
import datetime as dt, json, os, pathlib, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/'config.json').read_text())
DEST=ROOT/'data'/'latest.json'
KEY=os.environ.get('ALPHAVANTAGE_API_KEY','').strip()
if not KEY: raise SystemExit('Missing ALPHAVANTAGE_API_KEY. See setup instructions.')
TICKERS=CONFIG['tickers']
if len(TICKERS)>25: raise SystemExit('Free-tier safety limit: maximum 25 symbols per daily run.')
HEADERS={'User-Agent':'PersonalStockWatchlist/1.0 (personal research)'}
def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers=HEADERS),timeout=25) as r:return r.read()
def quote(symbol):
    out={'symbol':symbol,'price':None,'change_percent':None,'volume':None,'source':'Alpha Vantage daily close','as_of':None}
    params=urllib.parse.urlencode({'function':'TIME_SERIES_DAILY','symbol':symbol,'apikey':KEY})
    try:
        obj=json.loads(fetch('https://www.alphavantage.co/query?'+params))
        series=obj.get('Time Series (Daily)',{})
        if not series:
            out['error']=str(obj.get('Information') or obj.get('Note') or obj.get('Error Message') or 'No daily series')[:180]
            return out
        days=sorted(series,reverse=True)
        newest=series[days[0]]; close=float(newest['4. close']); prev=float(series[days[1]]['4. close']) if len(days)>1 else None
        out.update(price=round(close,2),change_percent=round((close/prev-1)*100,2) if prev else None,volume=int(newest['5. volume']),as_of=days[0])
    except Exception as exc:out['error']=type(exc).__name__
    return out
def news(symbol):
    url='https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':f'"{symbol}" stock when:2d','hl':'en-US','gl':'US','ceid':'US:en'})
    try:
        root=ET.fromstring(fetch(url)); result=[]
        for item in root.findall('.//item')[:3]:
            title=(item.findtext('title') or '').strip();link=(item.findtext('link') or '').strip()
            if title and link.startswith('https://'):
                source=item.find('source')
                result.append({'symbol':symbol,'title':title,'url':link,'source':source.text if source is not None else 'Google News','published':item.findtext('pubDate') or ''})
        return result
    except Exception:return []
def main():
    old={}
    if DEST.exists():
        try:old=json.loads(DEST.read_text())
        except Exception:pass
    # One request per ticker. Run no more than once per day under a 25-request/day free limit.
    stocks=[]
    for i,s in enumerate(TICKERS):
        stocks.append(quote(s))
        print(f'Price {i+1}/{len(TICKERS)}: {s} — '+('OK' if stocks[-1]['price'] is not None else 'unavailable'),flush=True)
        if i<len(TICKERS)-1:time.sleep(1)
    stories=[];seen=set()
    for s in TICKERS:
        for item in news(s):
            k=item['title'].lower()
            if k not in seen:seen.add(k);stories.append(item)
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    good=sum(x['price'] is not None for x in stocks)
    movers=sorted((x for x in stocks if x['change_percent'] is not None and abs(x['change_percent'])>=CONFIG.get('large_move_percent',5)),key=lambda x:abs(x['change_percent']),reverse=True)
    lines=[f'{good} of {len(stocks)} daily closing prices available; {len(stories)} headlines retrieved. Prices are not live.']
    if movers:lines.append('Large daily moves: '+', '.join(f"{x['symbol']} {x['change_percent']:+.2f}%" for x in movers[:8])+'.')
    else:lines.append('No large moves identified from available data.')
    lines.append('Analyst changes, earnings calendars and SEC filing feeds are not yet automated.')
    briefings=(old.get('briefings') or [])[-29:]+[{'title':'Daily closing-price snapshot','generated_at':now,'lines':lines}]
    DEST.parent.mkdir(exist_ok=True)
    DEST.write_text(json.dumps({'generated_at':now,'demo':False,'stocks':stocks,'news':stories,'briefings':briefings},indent=2,ensure_ascii=False))
    print(f'Finished: {good}/{len(stocks)} daily quotes, {len(stories)} headlines.')
if __name__=='__main__':main()
