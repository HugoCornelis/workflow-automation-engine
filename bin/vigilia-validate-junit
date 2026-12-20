#!/usr/bin/env python3
"""Validate one JUnit report without imposing a test-passing quality gate.

The existing Vigilia report gate determines whether a run passed.  This
validator rejects missing, empty, corrupt, or internally inconsistent XML;
test failures inside an otherwise valid report do not fail this check.
"""

import argparse
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

COUNT_KEYS = ("tests", "failures", "errors", "skipped")


def require_counts(element):
    values = {}
    for key in COUNT_KEYS:
        raw = element.get(key)
        if raw is None or not raw.isdigit():
            raise ValueError(f"{element.tag} has missing/invalid {key}: {raw!r}")
        values[key] = int(raw)
    return values


def validate(path):
    root = ET.parse(path).getroot()
    if root.tag != "testsuites":
        raise ValueError("JUnit report must have a <testsuites> root element")
    expected = require_counts(root)
    seen = dict.fromkeys(COUNT_KEYS, 0)
    identities = set()
    for suite in root:
        if suite.tag != "testsuite":
            raise ValueError(f"unexpected element under <testsuites>: {suite.tag}")
        suite_counts = require_counts(suite)
        actual = dict.fromkeys(COUNT_KEYS, 0)
        for case in suite:
            if case.tag != "testcase":
                raise ValueError(f"unexpected element under <testsuite>: {case.tag}")
            identity = (case.get("classname"), case.get("name"))
            if not all(identity) or identity in identities:
                raise ValueError(f"missing or duplicate test identity: {identity!r}")
            identities.add(identity)
            outcomes = [child.tag for child in case]
            if len(outcomes) > 1 or any(tag not in ("failure", "error", "skipped") for tag in outcomes):
                raise ValueError(f"ambiguous test outcome for {identity!r}")
            actual["tests"] += 1
            for child in outcomes:
                actual[{"failure": "failures", "error": "errors", "skipped": "skipped"}[child]] += 1
        if actual != suite_counts:
            raise ValueError(f"JUnit testsuite {suite.get('name')!r}: declared {suite_counts}, actual {actual}")
        for key in COUNT_KEYS:
            seen[key] += actual[key]
    if seen != expected:
        raise ValueError(f"JUnit testsuites: declared {expected}, actual {seen}")
    if seen["tests"] == 0:
        raise ValueError("JUnit report has no executed, skipped, or infrastructure test cases")
    return seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Path to Vigilia junit.xml")
    args = parser.parse_args()
    try:
        totals = validate(args.report)
    except (OSError, ET.ParseError, ValueError) as error:
        print(f"Invalid JUnit report {args.report}: {error}", file=sys.stderr)
        return 1
    print(f"Valid JUnit report: {totals}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
