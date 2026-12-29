#!/usr/bin/env python3
"""One-off: probe candidate RSS/Atom URLs for the Bible Nerd News source list.

Run on a GitHub runner (the dev container has no outbound access to news hosts).
For each source it tries candidate URLs in order and reports the first that
parses as a feed with at least one dated item. Delete this file once the
surviving feeds have been folded into index.html / build_news.py.
"""
import concurrent.futures as cf
import re
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ET

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

# (section_guess, display_name, [candidate urls])
CANDIDATES = [
    # ---- Bible in its context: voices, archaeology, translation ----
    ("bible", "BibleProject",        ["https://bibleproject.com/feed/",
                                      "https://bibleproject.com/blog/feed/"]),
    ("bible", "Walking The Text",    ["https://walkingthetext.com/feed/"]),
    ("bible", "Follow the Rabbi",    ["https://www.followtherabbi.com/feed",
                                      "https://www.followtherabbi.com/feed/"]),
    ("bible", "Danny the Digger",    ["https://www.dannythedigger.com/feed/",
                                      "https://dannythedigger.com/feed/"]),
    ("bible", "Naked Bible",         ["https://nakedbiblepodcast.com/feed/podcast/",
                                      "https://nakedbiblepodcast.com/feed/"]),
    ("bible", "ABR",                 ["https://biblearchaeology.org/feed",
                                      "https://www.biblearchaeology.org/feed"]),
    ("bible", "JUC",                 ["https://juc.edu/feed/"]),
    ("bible", "Apologetics Canada",  ["https://apologeticscanada.com/feed/"]),
    ("bible", "Biblical Arch. Soc.", ["https://www.biblicalarchaeology.org/feed/"]),
    ("bible", "BiblePlaces",         ["https://blog.bibleplaces.com/feeds/posts/default?alt=rss",
                                      "https://www.bibleplaces.com/blog/feed/"]),
    ("bible", "Bible Arch. Report",  ["https://biblearchaeologyreport.com/feed/"]),
    ("bible", "Times of Israel",     ["https://www.timesofisrael.com/feed/"]),
    ("bible", "Jerusalem Post",      ["https://www.jpost.com/rss/rssfeedsfrontpage.aspx",
                                      "https://www.jpost.com/rss/rssfeedsarchaeology"]),
    ("bible", "Wycliffe",            ["https://www.wycliffe.org/feed",
                                      "https://www.wycliffe.org/blog/feed"]),
    ("bible", "illumiNations",       ["https://illuminations.bible/feed/"]),
    ("bible", "Israel Antiquities",  ["https://www.antiquities.org.il/rss.aspx",
                                      "https://www.antiquities.org.il/feed"]),

    # ---- Faith: Christian news, research, youth, global church ----
    ("faith", "Religion Unplugged",  ["https://www.religionunplugged.com/news?format=rss"]),
    ("faith", "Premier Christian",   ["https://premierchristian.news/feed",
                                      "https://premierchristian.news/rss",
                                      "https://www.premierchristian.news/feed"]),
    ("faith", "Comment",             ["https://comment.org/feed/"]),
    ("faith", "Faith Today",         ["https://www.faithtoday.ca/feed/",
                                      "https://faithtoday.ca/feed/"]),
    ("faith", "Pew Religion",        ["https://www.pewresearch.org/religion/feed/",
                                      "https://www.pewresearch.org/feed/"]),
    ("faith", "Gallup",              ["https://news.gallup.com/poll/rss.aspx",
                                      "https://news.gallup.com/rss/rss.aspx"]),
    ("faith", "Barna",               ["https://www.barna.com/feed/"]),
    ("faith", "American Bible Soc.", ["https://www.americanbible.org/feed",
                                      "https://news.americanbible.org/feed"]),
    ("faith", "Lifeway Research",    ["https://research.lifeway.com/feed/"]),
    ("faith", "PRRI",                ["https://www.prri.org/feed/"]),
    ("faith", "Bible Society UK",    ["https://www.biblesociety.org.uk/feed/",
                                      "https://www.biblesociety.org.uk/news/feed/"]),
    ("faith", "Lausanne",            ["https://lausanne.org/feed",
                                      "https://lausanne.org/feed/"]),
    ("faith", "Open Doors",          ["https://www.opendoorsus.org/feed/",
                                      "https://www.opendoorsus.org/christian-persecution/stories/feed/"]),
    ("faith", "World Evangelical",   ["https://worldea.org/feed/"]),
    ("faith", "Angus Reid",          ["https://angusreid.org/feed/"]),
    ("faith", "Cardus",              ["https://www.cardus.ca/feed/",
                                      "https://www.cardus.ca/news/feed/"]),
    ("faith", "Canadian Bible Soc.", ["https://biblesociety.ca/feed/"]),
    ("faith", "Axis",                ["https://axis.org/feed/",
                                      "https://axis.org/blog/feed/"]),
    ("faith", "OneHope",             ["https://onehope.net/feed/"]),
    ("faith", "FEED",                ["https://feed.bible/feed/"]),
    ("faith", "Missional Labs",      ["https://missionallabs.co/feed/"]),
    ("faith", "Springtide",          ["https://springtideresearch.org/feed/"]),
    ("faith", "Fuller Youth Inst.",  ["https://fulleryouthinstitute.org/feed",
                                      "https://fulleryouthinstitute.org/blog/feed"]),
    ("faith", "Youth Worker Comm.",  ["https://youthworker.community/feed/"]),
    ("faith", "Church in Need",      ["https://www.churchinneed.org/feed/"]),
    ("faith", "Intl Christian Conc", ["https://www.persecution.org/feed/"]),
    ("faith", "Vatican News",        ["https://www.vaticannews.va/en.rss.xml"]),
    ("faith", "OSV News",            ["https://www.osvnews.com/feed/"]),
    ("faith", "ERLC",                ["https://erlc.com/feed/",
                                      "https://www.erlc.com/feed/"]),
    ("faith", "Trinity Forum",       ["https://www.ttf.org/feed/", "https://ttf.org/feed/"]),

    # ---- Top: major general news (free only) ----
    ("top", "AP",                    ["https://apnews.com/hub/ap-top-news.rss",
                                      "https://feedx.net/rss/ap.xml"]),
    ("top", "Axios",                 ["https://api.axios.com/feed/"]),
    ("top", "TIME",                  ["https://time.com/feed/"]),
    ("top", "CBC",                   ["https://www.cbc.ca/webfeed/rss/rss-topstories"]),
    ("top", "Reuters",               ["https://www.reutersagency.com/feed/",
                                      "https://www.reuters.com/rssFeed/worldNews"]),
    ("top", "Mo News",               ["https://monews.substack.com/feed",
                                      "https://www.mo.news/feed"]),

    # ---- Money & Tech ----
    ("tech", "MIT Tech Review",      ["https://www.technologyreview.com/feed/"]),
    ("tech", "Wired",                ["https://www.wired.com/feed/rss"]),
    ("tech", "Popular Science",      ["https://www.popsci.com/feed/"]),
    ("tech", "AI and Faith",         ["https://aiandfaith.org/feed/"]),
    ("tech", "Humane Tech",          ["https://www.humanetech.com/feed",
                                      "https://www.humanetech.com/news?format=rss"]),
]


def probe(url):
    """Return (n_items, sample_title) or raise."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    })
    raw = urllib.request.urlopen(req, timeout=25, context=CTX).read()
    if not raw.strip():
        raise ValueError("empty body")
    # strip a BOM / leading junk before the first tag
    i = raw.find(b"<")
    if i > 0:
        raw = raw[i:]
    root = ET.fromstring(raw)
    items = root.findall(".//item") or root.findall(
        ".//{http://www.w3.org/2005/Atom}entry")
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
    for u in urls:
        try:
            n, title = probe(u)
            return (True, section, name, u, n, title)
        except Exception as e:
            last = "%s: %s" % (type(e).__name__, str(e)[:60])
    return (False, section, name, urls[0], 0, last)


def main():
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(run, CANDIDATES))
    ok = [r for r in results if r[0]]
    bad = [r for r in results if not r[0]]
    print("=" * 72)
    print("WORKING (%d)" % len(ok))
    print("=" * 72)
    for _, sec, name, u, n, title in sorted(ok, key=lambda r: (r[1], r[2])):
        print("%-7s %-22s %-3d %s" % (sec, name, n, u))
        print("%-7s %-22s     e.g. %s" % ("", "", title))
    print()
    print("=" * 72)
    print("FAILED (%d)" % len(bad))
    print("=" * 72)
    for _, sec, name, u, _, err in sorted(bad, key=lambda r: (r[1], r[2])):
        print("%-7s %-22s %s" % (sec, name, u))
        print("%-7s %-22s     %s" % ("", "", err))
    return 0


if __name__ == "__main__":
    sys.exit(main())
