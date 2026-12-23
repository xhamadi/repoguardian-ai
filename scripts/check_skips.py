"""Fail if pytest skipped tests that must run: python scripts/check_skips.py results.xml [--allow WORD]"""

import argparse
import sys
import xml.etree.ElementTree as ET

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("junit_xml")
parser.add_argument("--allow", default=None, help="a skip is accepted if its reason contains this word")
args = parser.parse_args()

cases = ET.parse(args.junit_xml).getroot().findall(".//testcase")
skips = [(f"{c.get('classname')}.{c.get('name')}", s.get("message", "")) for c in cases for s in c.findall("skipped")]
bad = [s for s in skips if not (args.allow and args.allow in s[1])]
for name, reason in bad:
    print(f"must not be skipped: {name}: {reason}")
print(f"{len(cases)} tests, {len(skips)} skipped, {len(bad)} not allowed")
sys.exit(1 if bad or not cases else 0)
