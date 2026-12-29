#!/usr/bin/env python3
"""One-off: round 2 — retry the sources that failed, with alternate paths and
alternate user-agents. Several round-1 failures were 403s (bot blocking) or
wrong feed paths rather than dead feeds.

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
FEEDREADER = "Feedly/1.0 (+https://feedly.com/fetcher.html; like FeedFetcher-Google)"
AGENTS = [("browser", BROWSER), ("plain", PLAIN), ("feedly", FEEDREADER)]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

# (section, name, [candidate urls]) — only the round-1 failures, with more paths
CANDIDATES = [
    ("bible", "BibleProject",       ["https://bibleproject.com/blog/feed/",
                                     "https://bibleproject.com/podcast/feed/",
                                     "https://feeds.simplecast.com/6_bJu2Yw",
                                     "https://bibleproject.com/rss/"]),
    ("bible", "Walking The Text",   ["https://walkingthetext.com/feed/",
                                     "https://walkingthetext.com/blog/feed/",
                                     "https://walkingthetext.com/feed/podcast/"]),
    ("bible", "Times of Israel",    ["https://www.timesofisrael.com/feed/",
                                     "https://www.timesofisrael.com/topic/archaeology/feed/"]),
    ("bible", "Follow the Rabbi",   ["https://www.followtherabbi.com/rss",
                                     "https://www.followtherabbi.com/blog?format=rss",
                                     "https://www.followtherabbi.com/news?format=rss"]),
    ("bible", "JUC",                ["https://juc.edu/blog/feed/", "https://juc.edu/rss",
                                     "https://www.juc.edu/feed/"]),
    ("bible", "Israel Antiquities", ["https://www.antiquities.org.il/rss_eng.aspx",
                                     "https://www.gov.il/api/rss/iaa"]),

    ("faith", "PRRI",               ["https://www.prri.org/feed/",
                                     "https://www.prri.org/research/feed/"]),
    ("faith", "Premier Christian",  ["https://premierchristian.news/feed",
                                     "https://premierchristian.news/en/news.rss",
                                     "https://www.premier.org.uk/news/feed"]),
    ("faith", "Open Doors",         ["https://www.opendoorsus.org/feed/",
                                     "https://www.opendoorsus.org/christian-persecution/stories/feed/"]),
    ("faith", "Bible Society UK",   ["https://www.biblesociety.org.uk/news/feed/",
                                     "https://www.biblesociety.org.uk/explore-the-bible/feed/",
                                     "https://www.biblesociety.org.uk/rss/"]),
    ("faith", "Lausanne",           ["https://lausanne.org/content/feed",
                                     "https://lausanne.org/about/blog/feed",
                                     "https://lausanne.org/rss"]),
    ("faith", "Faith Today",        ["https://www.faithtoday.ca/rss",
                                     "https://www.faithtoday.ca/Blogs/feed",
                                     "https://digital.faithtoday.ca/feed/"]),
    ("faith", "Fuller Youth Inst.", ["https://fulleryouthinstitute.org/blog/rss",
                                     "https://fulleryouthinstitute.org/articles/feed",
                                     "https://fulleryouthinstitute.org/rss.xml"]),
    ("faith", "Gallup",             ["https://news.gallup.com/rss.aspx",
                                     "https://news.gallup.com/feed/rss.aspx",
                                     "https://news.gallup.com/poll/rss.aspx?g_source=POLL"]),
    ("faith", "Trinity Forum",      ["https://www.ttf.org/feed/?post_type=post",
                                     "https://www.ttf.org/blog/feed/"]),
    ("faith", "Missional Labs",     ["https://missionallabs.co/blog?format=rss",
                                     "https://www.missionallabs.co/feed/"]),
    ("faith", "Youth Worker Comm.", ["https://youthworker.community/blog?format=rss",
                                     "https://www.youthworker.community/feed/"]),
    ("faith", "World Evangelical",  ["https://worldea.org/news/feed/",
                                     "https://worldea.org/yourls/feed/"]),

    ("tech", "Humane Tech",         ["https://www.humanetech.com/news?format=rss",
                                     "https://www.humanetech.com/podcast?format=rss"]),
    ("top",  "Mo News",             ["https://mo.news/feed/", "https://www.mo.news/rss",
                                     "https://monews.beehiiv.com/feed"]),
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
    i = raw.find(b"<?xml")
    if i < 0:
        i = raw.find(b"<rss")
    if i < 0:
        i = raw.find(b"<feed")
    if i > 0:
        raw = raw[i:]
    root = ET.fromstring(raw)
    items = (root.findall(".//item")
             or root.findall(".//{http://www.w3.org/2005/Atom}entry"))
    if not items:
        raise ValueError("parsed but 0 items")
    t = ""
    for child in items[0]:
        if re.sub(r"\{.*\}", "", child.tag) == "title":
            t = (child.text or "").strip()
            break
    return len(items), t[:70]


def run(row):
    section, name, urls = row
    tried = []
    for u in urls:
        for label, ua in AGENTS:
            try:
                n, title = probe(u, ua)
                return (True, section, name, u, label, n, title)
            except Exception as e:
                tried.append("%s [%s] %s" % (u, label, str(e)[:42]))
            time.sleep(0.3)
    return (False, section, name, urls[0], "", 0, " | ".join(tried[-3:]))


def main():
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(run, CANDIDATES))
    ok = [r for r in results if r[0]]
    bad = [r for r in results if not r[0]]
    print("=" * 72)
    print("RECOVERED (%d)" % len(ok))
    print("=" * 72)
    for _, sec, name, u, ua, n, title in sorted(ok, key=lambda r: (r[1], r[2])):
        print("%-6s %-21s %-8s %-3d %s" % (sec, name, ua, n, u))
        print("%-6s %-21s          e.g. %s" % ("", "", title))
    print()
    print("=" * 72)
    print("STILL FAILING (%d)" % len(bad))
    print("=" * 72)
    for _, sec, name, u, _, _, err in sorted(bad, key=lambda r: (r[1], r[2])):
        print("%-6s %-21s %s" % (sec, name, name))
        print("    %s" % err)
    return 0


if __name__ == "__main__":
    sys.exit(main())
