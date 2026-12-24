"""Send concurrent requests to SketchCart's web app and count what answered.

Shows: which replica answered each request (the page's "Answered by" line; on AKS it is the pod's name), so you can watch
       replicas join as the app scales.
Needs: the app's URL. Nothing to install: the Python standard library is enough.
Run:   python load.py https://<your-app-fqdn> [--seconds 30] [--workers 10] [--count "Answered by"]
       --count takes any line of the page, for example "Message" to tell revisions apart.
"""
import argparse
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--seconds", type=int, default=30, help="how long to keep sending")
parser.add_argument("--workers", type=int, default=10, help="requests in flight at the same time")
parser.add_argument("--count", default="Answered by", help="the page line to count")
args = parser.parse_args()

line = re.compile(rf"<p>{re.escape(args.count)}: (.*?)</p>")
stop = time.time() + args.seconds


def keep_asking(_):
    answers = Counter()
    while time.time() < stop:
        try:
            with urlopen(args.url, timeout=60) as response:
                match = line.search(response.read().decode())
            answers[match.group(1) if match else "no such line"] += 1
        except Exception as error:
            answers[f"failed: {type(error).__name__}"] += 1
    return answers


with ThreadPoolExecutor(args.workers) as pool:
    total = sum(pool.map(keep_asking, range(args.workers)), Counter())

for name, number in total.most_common():
    print(f"{number:6}  {name}")
print(f"{sum(total.values())} requests in {args.seconds} seconds from {args.workers} workers")
