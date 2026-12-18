import csv
import html
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("feed.json")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SYMBOL = "TSLA"
MAX_NEWS = 24
NEWS_DAYS = 10

RELEVANT = re.compile(
    r"tesla|tsla|cybertruck|cybercab|robotaxi|model [3sxy]\b|\bfsd\b|full self.driving|supercharg|optimus|gigafactory|megapack|powerwall|\bsemi\b",
    re.IGNORECASE,
)

NEWS_FEEDS = [
    ("Electrek", "https://electrek.co/guides/tesla/feed/"),
    ("Teslarati", "https://www.teslarati.com/feed/"),
    ("Google News", "https://news.google.com/rss/search?q=Tesla+when:7d&hl=en-US&gl=US&ceid=US:en"),
]


def get(url, tries=3, headers=None, timeout=20):
    last = None
    base = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}
    base.update(headers or {})
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=base)
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except urllib.error.HTTPError as err:
            last = err
            if err.code in (401, 403, 404, 429):
                break
            time.sleep(2 + attempt * 3)
        except Exception as err:
            last = err
            time.sleep(2 + attempt * 3)
    raise last


def num(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return float(text)
    except ValueError:
        return None


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def stock_from_yahoo():
    for host in ("query1", "query2"):
        url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=3mo&interval=1d"
        try:
            data = json.loads(get(url, tries=2))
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


def nasdaq_time(text):
    if not text:
        return None
    cleaned = re.sub(r"\s+(ET|EST|EDT)$", "", text.replace("DT:", "").strip())
    for fmt in ("%b %d, %Y %I:%M %p", "%b %d, %Y"):
        try:
            local = datetime.strptime(cleaned, fmt).replace(tzinfo=ZoneInfo("America/New_York"))
            if fmt == "%b %d, %Y":
                local = local.replace(hour=16)
            return local.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def nasdaq_json(path):
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.nasdaq.com",
        "Referer": "https://www.nasdaq.com/",
    }
    return json.loads(get("https://api.nasdaq.com/api/quote/" + path, tries=2, headers=headers))["data"]


def nasdaq_history():
    start = (datetime.now(timezone.utc) - timedelta(days=100)).date().isoformat()
    data = nasdaq_json(f"{SYMBOL}/historical?assetclass=stocks&fromdate={start}&limit=120")
    rows = data["tradesTable"]["rows"]
    out = []
    for row in rows:
        month, day, year = row["date"].split("/")
        out.append({"t": f"{year}-{month}-{day}", "c": round(num(row["close"]), 2)})
    out.sort(key=lambda r: r["t"])
    return out[-60:]


def stock_from_nasdaq():
    try:
        info = nasdaq_json(f"{SYMBOL}/info?assetclass=stocks")
        primary = info["primaryData"]
        summary = nasdaq_json(f"{SYMBOL}/summary?assetclass=stocks")["summaryData"]
        price = num(primary["lastSalePrice"])
        change = num(primary["netChange"])
        prev = num(summary.get("PreviousClose", {}).get("value")) or round(price - change, 2)
        day = str(summary.get("TodayHighLow", {}).get("value", "")).split("/")
        year = str(summary.get("FiftyTwoWeekHighLow", {}).get("value", "")).split("/")
        try:
            history = nasdaq_history()
        except Exception as err:
            print(f"nasdaq history failed: {err}")
            history = None
        return {
            "symbol": SYMBOL,
            "price": round(price, 2),
            "previous_close": round(prev, 2),
            "change": round(price - prev, 2),
            "change_pct": round((price - prev) / prev * 100, 2),
            "day_high": num(day[0]) if len(day) == 2 else None,
            "day_low": num(day[1]) if len(day) == 2 else None,
            "year_high": num(year[0]) if len(year) == 2 else None,
            "year_low": num(year[1]) if len(year) == 2 else None,
            "volume": int(num(summary.get("ShareVolume", {}).get("value")) or 0) or None,
            "currency": "USD",
            "as_of": nasdaq_time(primary.get("lastTradeTimestamp")) or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "history": history,
            "source": "Nasdaq",
        }
    except Exception as err:
        print(f"nasdaq failed: {err}")
        return None


def cnbc_history():
    try:
        raw = json.loads(get(f"https://ts-api.cnbc.com/harmony/app/charts/3M.json?symbol={SYMBOL}", tries=2))
        bars = raw["barData"]["priceBars"]
        out = []
        for bar in bars:
            stamp = str(bar["tradeTime"])
            out.append({
                "t": f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}",
                "c": round(num(bar["close"]), 2),
                "h": num(bar.get("high")),
                "l": num(bar.get("low")),
            })
        out.sort(key=lambda r: r["t"])
        return out
    except Exception as err:
        print(f"cnbc history failed: {err}")
        return []


def stock_from_cnbc():
    try:
        url = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
               f"?symbols={SYMBOL}&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
        quote = json.loads(get(url, tries=2))["FormattedQuoteResult"]["FormattedQuote"][0]
        price = num(quote["last"])
        prev = round(price - num(quote["change"]), 2)
        stamp = str(quote.get("last_time") or "")
        as_of = None
        for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(stamp, fmt)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(hour=16, tzinfo=ZoneInfo("America/New_York"))
                as_of = parsed.astimezone(timezone.utc).isoformat()
                break
            except ValueError:
                continue
        as_of = as_of or datetime.now(timezone.utc).isoformat(timespec="seconds")
        bars = cnbc_history()
        high = num(quote.get("high")) or None
        low = num(quote.get("low")) or None
        if bars and bars[-1]["t"] == as_of[:10] and not high:
            high, low = bars[-1]["h"], bars[-1]["l"]
        return {
            "symbol": SYMBOL,
            "price": round(price, 2),
            "previous_close": round(prev, 2),
            "change": round(price - prev, 2),
            "change_pct": round((price - prev) / prev * 100, 2),
            "day_high": high,
            "day_low": low,
            "year_high": num(quote.get("yrhiprice")),
            "year_low": num(quote.get("yrloprice")),
            "volume": int(num(quote.get("volume")) or 0) or None,
            "currency": "USD",
            "as_of": as_of,
            "history": [{"t": b["t"], "c": b["c"]} for b in bars[-60:]] or None,
            "source": "CNBC",
        }
    except Exception as err:
        print(f"cnbc failed: {err}")
        return None


def stock_from_stooq():
    try:
        raw = get("https://stooq.com/q/d/l/?s=tsla.us&i=d", tries=1, timeout=15).decode("utf-8", "ignore")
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
        if not RELEVANT.search(title):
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

    stock = None
    for source in (stock_from_yahoo, stock_from_cnbc, stock_from_nasdaq, stock_from_stooq):
        stock = source()
        if stock:
            break
    if stock and not stock.get("history"):
        previous = old.get("stock") or {}
        history = previous.get("history") or []
        if history:
            today = stock["as_of"][:10]
            history = [h for h in history if h["t"] < today][-59:]
            history.append({"t": today, "c": stock["price"]})
        stock["history"] = history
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
