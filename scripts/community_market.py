#!/usr/bin/env python3
"""CLI for the community-market-skill. Run with Python 3.9 or newer."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

import campaign
import cohort
import oauth
from catalog import CATALOG, REGIONS, coverage, find_pairs, load_catalog, read_json, require, shortlist, timeline
import providers
import strategy


def parser():
    main = argparse.ArgumentParser(description=__doc__)
    main.add_argument("--catalog", type=Path, default=CATALOG, help="alternate catalog root with region directories")
    main.add_argument("--overlay", type=Path, action="append", default=[], help="add a campaign-specific catalog root")
    sub = main.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit", help="audit evidence coverage and catalog structure")
    audit.add_argument("--minimum-per-region", type=int, default=0)
    audit.add_argument("--minimum-pairs-per-region", type=int, default=0)
    audit.add_argument("--minimum-breakdown-pairs-per-region", type=int, default=0)
    audit.add_argument("--require-period-context", action="store_true", help="require a period record for every sample")
    listing = sub.add_parser("list", help="search audience, native vocabulary and topics")
    listing.add_argument("--region", choices=REGIONS, action="append")
    listing.add_argument("--term", action="append", default=[])
    listing.add_argument("--limit", type=int, default=20)
    for command, help_text in (
        ("show", "show the full board profile"),
        ("compare", "show measured sample candidates"),
        ("timeline", "show dated events and archive checks around the reference posts"),
        ("capabilities", "show documented account and publishing options for one board"),
    ):
        child = sub.add_parser(command, help=help_text)
        child.add_argument("profile_id")
        if command == "compare":
            child.add_argument("--maximum-days", type=int, default=30)
    review = sub.add_parser("review-post", help="verify a product-specific post strategy against detailed references")
    review.add_argument("profile_id")
    review.add_argument("strategy", type=Path)
    init = sub.add_parser("init", help="initialize a campaign from a product brief")
    init.add_argument("folder", type=Path)
    init.add_argument("brief", type=Path)
    check = sub.add_parser("check-account", help="verify identity using a read-only provider call")
    check.add_argument("connection", type=Path)
    observe = sub.add_parser("observe", help="read measurements for an account's verified-provider post")
    observe.add_argument("connection", type=Path)
    observe.add_argument("post_id")
    observe.add_argument("--experiment-id", required=True)
    observe.add_argument("--variant", choices=("A", "B"), required=True)
    login = sub.add_parser("oauth-login", help="connect via browser consent and a loopback OAuth callback")
    login.add_argument("connection", type=Path)
    login.add_argument("--port", type=int, default=8765)
    login.add_argument("--approved-reddit-app", action="store_true")
    for command, label in (("preview", "build a review package without sending"),
                           ("dispatch", "execute a single expressly approved review package")):
        child = sub.add_parser(command, help=label)
        child.add_argument("plan", type=Path)
        child.add_argument("connection", type=Path)
        if command == "dispatch":
            child.add_argument("--approve", required=True)
            child.add_argument("--state", type=Path, required=True)
    status = sub.add_parser("dispatch-status", help="read the stored state for one preview digest")
    status.add_argument("--state", type=Path, required=True)
    status.add_argument("digest")
    reconcile = sub.add_parser("reconcile", help="record a verified manual post or resolve an uncertain send")
    reconcile.add_argument("--state", type=Path, required=True)
    reconcile.add_argument("digest")
    reconcile.add_argument("receipt", type=Path)
    evaluate = sub.add_parser("evaluate", help="compare observed metrics at a common post age")
    evaluate.add_argument("observations", type=Path)
    evaluate.add_argument("--metric", required=True)
    evaluate.add_argument("--hours", type=float, required=True)
    evaluate.add_argument("--tolerance", type=float, default=1)
    cohort_cmd = sub.add_parser("cohort", help="find same-format high and ordinary references at equal post age")
    cohort_cmd.add_argument("observations", type=Path)
    cohort_cmd.add_argument("--metric", required=True)
    cohort_cmd.add_argument("--hours", type=float, required=True)
    cohort_cmd.add_argument("--tolerance", type=float, default=1)
    cohort_cmd.add_argument("--timezone", help="IANA zone confirmed for these posts")
    cohort_cmd.add_argument("--minimum", type=int, default=5)
    return main


def execute(args):
    command = args.command
    if command == "init":
        return campaign.init_campaign(args.folder, read_json(args.brief)), False
    if command == "cohort":
        return cohort.compare(read_json(args.observations), args.metric, args.hours, args.tolerance,
                              args.timezone, args.minimum), False
    if command == "evaluate":
        return campaign.evaluate(read_json(args.observations), args.metric, args.hours, args.tolerance), False
    if command == "dispatch-status":
        return campaign.dispatch_status(args.state, args.digest), False
    if command == "reconcile":
        return campaign.reconcile(args.state, args.digest, read_json(args.receipt)), False
    profiles, issues = load_catalog(args.catalog)
    urls = {profile["url"].rstrip("/"): profile_id for profile_id, profile in profiles.items()}
    for root in args.overlay:
        supplemental, errors = load_catalog(root)
        issues.extend(errors)
        for profile_id, profile in supplemental.items():
            url = profile["url"].rstrip("/")
            if profile_id in profiles or url in urls:
                issues.append(f"{root}: profile duplicates an existing ID or URL: {profile_id}")
                continue
            profiles[profile_id] = profile
            urls[url] = profile_id
    if command == "audit":
        require(min(args.minimum_per_region, args.minimum_pairs_per_region, args.minimum_breakdown_pairs_per_region) >= 0,
                "minimums must be nonnegative")
        result = coverage(profiles)
        failure = any(row["profiles"] < args.minimum_per_region or
                      row["profiles_with_matched_pair"] < args.minimum_pairs_per_region or
                      row["profiles_with_breakdown_pair"] < args.minimum_breakdown_pairs_per_region or
                      (args.require_period_context and row["samples_with_period_context"] < row["samples"])
                      for row in result.values())
        return {"regions": result, "catalog_issues": issues}, bool(issues) or failure
    require(not issues, "catalog errors found; run audit")
    if command == "list":
        require(args.limit >= 0, "limit must be nonnegative")
        return shortlist(profiles, args.region or REGIONS, args.term, args.limit), False
    if command == "review-post":
        return strategy.review(profiles[args.profile_id], read_json(args.strategy)), False
    if command == "timeline":
        return {"profile_id": args.profile_id, "references": timeline(profiles[args.profile_id])}, False
    if command in ("show", "compare", "capabilities"):
        profile = profiles[args.profile_id]
        if command == "show":
            return profile, False
        if command == "capabilities":
            return providers.capabilities(profile), False
        require(args.maximum_days >= 0, "maximum days must be nonnegative")
        return {"profile_id": profile["id"], "pairs": find_pairs(profile, args.maximum_days),
                "samples": profile["samples"], "analysis": profile["analysis"]}, False
    connection = read_json(args.connection)
    profile = profiles[connection["profile_id"]]
    if command in ("check-account", "oauth-login", "observe"):
        providers.validate_destination(profile, connection["provider"], connection["target"])
        if command == "oauth-login":
            return oauth.oauth_login(connection, args.port, args.approved_reddit_app), False
        if command == "observe":
            sample = providers.observe(connection, args.post_id)
            return {**sample, "profile_id": profile["id"], "experiment_id": args.experiment_id,
                    "variant": args.variant, "observed_at": campaign.now()}, False
        return providers.verify_identity(connection), False
    preview = campaign.verify_plan(read_json(args.plan), connection, profile)
    if command == "preview":
        return preview, False
    return campaign.dispatch(args.state, preview, connection, args.approve), False


def main():
    try:
        result, failed = execute(parser().parse_args())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError, sqlite3.Error) as error:
        print(f"community-market: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
