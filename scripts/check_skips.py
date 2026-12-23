"""Fail if pytest skipped tests that must run: python scripts/check_skips.py results.xml [--allow WORD]

Failed tests are printed as GitHub annotations, because the full log can only be read after signing in to GitHub.
"""

import argparse
import sys
import xml.etree.ElementTree as ET

MAX_ANNOTATIONS = 9  # GitHub shows 10 per step


def annotate(title: str, text: str) -> None:
    text = text[-3000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::error title={title.replace(',', ' ').replace(':', ' ')}::{text}")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("junit_xml")
parser.add_argument("--allow", default=None, help="a skip is accepted if its reason contains this word")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8")

cases = ET.parse(args.junit_xml).getroot().findall(".//testcase")
name = {id(c): f"{c.get('classname')}.{c.get('name')}" for c in cases}
failed = [(name[id(c)], f.text or f.get("message", "")) for c in cases for f in [*c.findall("failure"), *c.findall("error")]]
skips = [(name[id(c)], s.get("message", "")) for c in cases for s in c.findall("skipped")]
bad = [s for s in skips if not (args.allow and args.allow in s[1])]
if failed:
    annotate("Failed tests", "\n".join(n for n, _ in failed))
for test, text in failed[: MAX_ANNOTATIONS - 1]:
    annotate(test, text)
for test, reason in bad:
    print(f"must not be skipped: {test}: {reason}")
print(f"{len(cases)} tests, {len(failed)} failed, {len(skips)} skipped, {len(bad)} not allowed")
sys.exit(1 if failed or bad or not cases else 0)
