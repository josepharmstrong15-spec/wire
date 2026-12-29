#!/usr/bin/env python3
"""One-off: round 3 — find the *right* feed for sources where round 1 matched a
feed that works but carries the wrong content (JPost front page instead of
archaeology, an unofficial AP mirror, ABS daily devotionals instead of research,
all-topic Pew instead of religion).

Run on a GitHub runner; the dev container has no outbound access to news hosts.
Delete this file once the surviving feeds are folded into the app.
"""
import concurrent.futures as cf
import re
import ssl
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

BROWSER = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
PLAIN = "wire-headline-reader (github.com/josepharmstrong15-spec/wire)"
AGENTS = [("browser", BROWSER), ("plain", PLAIN)]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

CANDIDATES = [
    ("bible", "JPost Archaeology", [
        "https://www.jpost.com/rss/rssfeedsarchaeology",
        "https://www.jpost.com/Rss/RssFeedsArchaeology.aspx",
        "https://www.jpost.com/rss/rssfeedsarchaeology.aspx"]),
    ("top", "AP (official)", [
        "https://apnews.com/index.rss",
        "https://feeds.apnews.com/rss/apf-topnews",
        "https://apnews.com/apf-topnews?format=rss",
        "https://apnews.com/hub/world-news.rss"]),
    ("faith", "ABS News", [
        "https://news.americanbible.org/feed",
        "https://www.americanbible.org/news/feed",
        "https://www.americanbible.org/state-of-the-bible/feed",
        "https://stateofthebible.org/feed"]),
    ("faith", "Pew Religion", [
        "https://www.pewresearch.org/topic/religion/feed/",
        "https://www.pewresearch.org/religion/feed",
        "https://www.pewresearch.org/short-reads/feed/"]),
    ("bible", "BibleProject", [
        "https://feeds.megaphone.fm/bibleproject",
        "https://feeds.simplecast.com/HZxMichF",
        "https://bibleproject.com/podcasts/the-bible-project-podcast/feed/"]),
    ("faith", "Open Doors (recheck)", [
        "https://www.opendoorsus.org/feed/"]),
]


def probe(url, ua):
    req = urllib.request.Request(url, headers={
        "User-Agent": ua,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        "Accept-Language": "en-US,en;q=0.9",
    })
    raw = urllib.request.urlopen(req, timeout=25, context=CTX).read()
    if not raw.strip():
        raise ValueError("empty body")
    for marker in (b"<?xml", b"<rss", b"<feed"):
        i = raw.find(marker)
        if i >= 0:
            raw = raw[i:]
            break
    root = ET.fromstring(raw)
    items = (root.findall(".//item")
             or root.findall(".//{http://www.w3.org/2005/Atom}entry"))
    if not items:
        raise ValueError("parsed but 0 items")
    titles = []
    for it in items[:4]:
        for child in it:
            if re.sub(r"\{.*\}", "", child.tag) == "title":
                titles.append((child.text or "").strip()[:62])
                break
    return len(items), titles


def run(row):
    section, name, urls = row
    tried = []
    for u in urls:
        for label, ua in AGENTS:
            try:
                n, titles = probe(u, ua)
                return (True, section, name, u, label, n, titles)
            except Exception as e:
                tried.append("%s [%s] %s" % (u.split("/")[-1][:28], label, str(e)[:34]))
            time.sleep(0.4)
    return (False, section, name, urls[0], "", 0, tried[-2:])


def main():
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(run, CANDIDATES))
    for ok, sec, name, u, ua, n, payload in results:
        print("=" * 70)
        if ok:
            print("OK   %-6s %-20s  %d items  [%s]" % (sec, name, n, ua))
            print("     %s" % u)
            for t in payload:
                print("       - %s" % t)
        else:
            print("FAIL %-6s %-20s" % (sec, name))
            for t in payload:
                print("       %s" % t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
