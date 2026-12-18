import csv
import html
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("feed.json")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SYMBOL = "TSLA"
MAX_NEWS = 24
NEWS_DAYS = 10

NEWS_FEEDS = [
    ("Electrek", "https://electrek.co/guides/tesla/feed/"),
    ("Teslarati", "https://www.teslarati.com/feed/"),
    ("Google News", "https://news.google.com/rss/search?q=Tesla+when:7d&hl=en-US&gl=US&ceid=US:en"),
]


def get(url, tries=3):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=25) as res:
                return res.read()
        except Exception as err:
            last = err
            time.sleep(2 + attempt * 3)
    raise last


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def stock_from_yahoo():
    for host in ("query1", "query2"):
        url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=3mo&interval=1d"
        try:
            data = json.loads(get(url))
            result = data["chart"]["result"][0]
            meta = result["meta"]
            closes = result["indicators"]["quote"][0]["close"]
            stamps = result["timestamp"]
            series = [(t, round(c, 2)) for t, c in zip(stamps, closes) if c is not None]
            price = meta.get("regularMarketPrice") or series[-1][1]
            prev = series[-2][1] if len(series) > 1 else meta.get("chartPreviousClose")
            return {
                "symbol": SYMBOL,
                "price": round(price, 2),
                "previous_close": prev,
                "change": round(price - prev, 2),
                "change_pct": round((price - prev) / prev * 100, 2),
                "day_high": meta.get("regularMarketDayHigh"),
                "day_low": meta.get("regularMarketDayLow"),
                "year_high": meta.get("fiftyTwoWeekHigh"),
                "year_low": meta.get("fiftyTwoWeekLow"),
                "volume": meta.get("regularMarketVolume"),
                "currency": meta.get("currency", "USD"),
                "as_of": iso(meta.get("regularMarketTime") or series[-1][0]),
                "history": [{"t": datetime.fromtimestamp(t, tz=timezone.utc).date().isoformat(), "c": c} for t, c in series[-60:]],
                "source": "Yahoo Finance",
            }
        except Exception as err:
            print(f"yahoo {host} failed: {err}")
    return None


def stock_from_stooq():
    try:
        raw = get("https://stooq.com/q/d/l/?s=tsla.us&i=d").decode("utf-8", "ignore")
        rows = [r for r in csv.DictReader(io.StringIO(raw)) if r.get("Close")]
        if len(rows) < 2:
            return None
        year = rows[-252:]
        last, prev = rows[-1], rows[-2]
        price = float(last["Close"])
        prev_close = float(prev["Close"])
        return {
            "symbol": SYMBOL,
            "price": round(price, 2),
            "previous_close": round(prev_close, 2),
            "change": round(price - prev_close, 2),
            "change_pct": round((price - prev_close) / prev_close * 100, 2),
            "day_high": float(last["High"]),
            "day_low": float(last["Low"]),
            "year_high": max(float(r["High"]) for r in year),
            "year_low": min(float(r["Low"]) for r in year),
            "volume": int(float(last.get("Volume") or 0)) or None,
            "currency": "USD",
            "as_of": last["Date"] + "T21:00:00+00:00",
            "history": [{"t": r["Date"], "c": round(float(r["Close"]), 2)} for r in rows[-60:]],
            "source": "Stooq",
        }
    except Exception as err:
        print(f"stooq failed: {err}")
        return None


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def key_for(title):
    return re.sub(r"[^a-z0-9]", "", title.lower())[:70]


def read_feed(name, url):
    items = []
    root = ET.fromstring(get(url))
    cutoff = datetime.now(timezone.utc) - timedelta(days=NEWS_DAYS)
    for item in root.iter("item"):
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except Exception:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < cutoff:
            continue
        source = name
        src = item.find("source")
        if src is not None and src.text:
            source = clean(src.text)
            suffix = " - " + source
            if title.endswith(suffix):
                title = title[: -len(suffix)]
        if name == "Google News" and "tesla" not in title.lower() and "musk" not in title.lower() and "cybertruck" not in title.lower():
            continue
        items.append({"title": title, "url": link, "source": source, "published": published.astimezone(timezone.utc).isoformat()})
    return items


def load_news():
    seen = set()
    merged = []
    status = {}
    for name, url in NEWS_FEEDS:
        try:
            found = read_feed(name, url)
            status[name] = len(found)
        except Exception as err:
            print(f"{name} failed: {err}")
            status[name] = "failed"
            continue
        for entry in found:
            k = key_for(entry["title"])
            if k in seen:
                continue
            seen.add(k)
            merged.append(entry)
    merged.sort(key=lambda e: e["published"], reverse=True)
    return merged[:MAX_NEWS], status


def main():
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text())
        except Exception:
            old = {}

    stock = stock_from_yahoo() or stock_from_stooq()
    news, status = load_news()

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stock": stock or old.get("stock"),
        "stock_fresh": stock is not None,
        "news": news or old.get("news", []),
        "news_fresh": bool(news),
        "news_sources": status,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"stock: {'ok' if stock else 'kept old'} | news: {len(news)} items {status}")
    if not stock and not news:
        sys.exit(1)


if __name__ == "__main__":
    main()
