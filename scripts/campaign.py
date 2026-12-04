"""Campaign artifacts, equal-age analysis and duplicate-safe dispatch."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median
from urllib.parse import urlsplit

from catalog import https_url, metric_value, nonempty, published_date, require, text_fields
import providers


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_new(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def init_campaign(folder, brief):
    text_fields(brief, "product audience problem goal")
    require(isinstance(brief.get("verified_claims"), list) and all(map(nonempty, brief["verified_claims"])),
            "verified_claims must be a text array")
    require(isinstance(brief.get("terms", {}), dict), "terms must be an object keyed by region")
    folder.mkdir(parents=True, exist_ok=False)
    write_new(folder / "brief.json", brief)
    for name in ("research", "drafts", "experiments", "measurements", "receipts"):
        (folder / name).mkdir()
    return {"campaign": str(folder)}


def aware(value):
    if not isinstance(value, str):
        raise ValueError("expected a timezone-aware ISO timestamp")
    parsed = published_date(value)
    require(parsed.utcoffset() is not None, "timestamp requires a UTC offset")
    return parsed


def verify_plan(plan, connection, profile):
    draft = plan["draft"]
    text_fields(draft, "title body disclosure")
    authorship = draft.get("authorship", "agent_assisted")
    require(authorship in ("human", "agent_assisted"), "invalid draft authorship")
    catalog_rules = profile["rules"]
    require(catalog_rules.get("agent_draft") != "prohibited" or authorship == "human",
            "this community's published rules prohibit agent-authored or agent-edited content")
    require(draft["disclosure"].strip() in draft["body"], "affiliate disclosure must be in the final body")
    assets = draft.get("assets", [])
    require(isinstance(assets, list) and all(map(nonempty, assets)), "assets must be an array of paths or HTTPS URLs")
    asset_checks = []
    for asset in assets:
        if https_url(asset):
            asset_checks.append({"url": asset})
        else:
            path = Path(asset).expanduser().resolve()
            require(path.is_file(), "attachment must be a local file or HTTPS URL")
            checksum = sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            asset_checks.append({"path": str(path), "sha256": checksum.hexdigest()})
    text_fields(connection, "provider profile_id account")
    require(profile["id"] == plan.get("profile_id") == connection["profile_id"], "profile and connection differ")
    require(plan.get("variant") in ("A", "B"), "variant must be A or B")
    require(nonempty(plan.get("experiment_id")), "experiment_id is required")
    require(isinstance(connection.get("target"), dict), "target must be an object")
    providers.validate_destination(profile, connection["provider"], connection["target"])
    review = plan["rule_review"]
    text_fields(review, "decision checked_at url notes automation")
    require(review["decision"] in ("permitted", "prohibited", "unclear"), "invalid rule decision")
    require(review["automation"] in ("permitted", "prohibited", "unclear"), "invalid automation decision")
    require(https_url(review["url"]), "rule source must use HTTPS")
    require(aware(review["checked_at"]) <= datetime.now(timezone.utc), "rule review is in the future")
    if plan.get("scheduled_at_utc") is not None:
        aware(plan["scheduled_at_utc"])
    base = {
        "profile_id": profile["id"], "community": profile["url"],
        "connection": {key: connection[key] for key in ("provider", "account", "target")},
        "draft": draft, "assets_review": asset_checks, "rule_review": review,
        "variant": plan["variant"], "experiment_id": plan["experiment_id"],
        "scheduled_at_utc": plan.get("scheduled_at_utc"),
        "catalog_rule_status": catalog_rules["promotion"],
        "catalog_automation": catalog_rules.get("automation", "unclear"),
    }
    digest = sha256(json.dumps(base, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return {**base, "digest": digest}


def open_state(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS dispatch (
                    digest TEXT PRIMARY KEY, status TEXT NOT NULL, community TEXT NOT NULL,
                    account TEXT NOT NULL, experiment TEXT NOT NULL, variant TEXT NOT NULL,
                    updated_at TEXT NOT NULL, receipt TEXT,
                    UNIQUE (community, account, experiment, variant)
                )
            """)
    except BaseException:
        connection.close()
        raise
    return connection


def status_row(row):
    return {"state": row[0], "updated_at": row[1], "receipt": json.loads(row[2]) if row[2] else None}


def dispatch_status(path, digest):
    if path.is_file():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as state:
            row = state.execute(
                "SELECT status, updated_at, receipt, community, account, experiment, variant FROM dispatch WHERE digest = ?",
                (digest,),
            ).fetchone()
        if row:
            return {**status_row(row), "digest": digest, "community": row[3], "account": row[4],
                    "experiment_id": row[5], "variant": row[6]}
    return {"digest": digest, "state": "not_dispatched"}


def dispatch(state_path, preview, connection, approval, *, identity=providers.verify_identity, send=providers.publish):
    digest = preview["digest"]
    require(approval == digest, "approval must match the preview digest")
    require(preview["catalog_rule_status"] != "prohibited", "catalog rules prohibit promotion at this destination")
    require(preview["rule_review"]["decision"] == "permitted", "the reviewed community rule must permit this message")
    if preview["scheduled_at_utc"] is not None:
        require(aware(preview["scheduled_at_utc"]) <= datetime.now(timezone.utc), "scheduled time has not arrived")
    manual = connection["provider"] == "manual"
    handoff = {"state": "manual_handoff", "url": preview["community"], "account": connection["account"],
               "digest": digest, "draft": preview["draft"], "assets_review": preview["assets_review"]}
    if not manual:
        require(preview["catalog_automation"] != "prohibited", "the catalog records an explicit automation prohibition")
        require(preview["rule_review"]["automation"] == "permitted", "API posting requires an affirmative automation review")
        require(not preview["draft"].get("assets"), "this API operation supports text; use manual handoff for uploads")
    with closing(open_state(state_path)) as state:
        existing = state.execute("SELECT status, updated_at, receipt FROM dispatch WHERE digest = ?", (digest,)).fetchone()
        if existing:
            return status_row(existing)
        if not manual:
            identity(connection)
        try:
            with state:
                state.execute("INSERT INTO dispatch VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", (
                    digest, "manual_handoff" if manual else "sending", preview["community"], connection["account"],
                    preview["experiment_id"], preview["variant"], now(),
                ))
        except sqlite3.IntegrityError:
            existing = state.execute("SELECT status, updated_at, receipt FROM dispatch WHERE digest = ?", (digest,)).fetchone()
            if existing:
                return status_row(existing)
            raise ValueError("the same community/account/experiment arm has an existing dispatch") from None
        if manual:
            return handoff
        try:
            receipt = send(connection, preview["draft"])
        except Exception:
            with state:
                state.execute("UPDATE dispatch SET status = 'needs_reconciliation', updated_at = ? "
                              "WHERE digest = ? AND status = 'sending'", (now(), digest))
            raise
        with state:
            changed = state.execute("UPDATE dispatch SET status = 'published', updated_at = ?, receipt = ? "
                                    "WHERE digest = ? AND status = 'sending'", (now(), json.dumps(receipt), digest)).rowcount
            if not changed:
                existing = state.execute("SELECT status, updated_at, receipt FROM dispatch WHERE digest = ?", (digest,)).fetchone()
                return status_row(existing)
        return {"state": "published", "digest": digest, "receipt": receipt}


def reconcile(path, digest, receipt):
    text_fields(receipt, "url post_id confirmed_by")
    require(https_url(receipt["url"]), "receipt URL must use HTTPS")
    require(path.is_file(), "no dispatch state exists at this path")
    with closing(open_state(path)) as state, state:
        state.execute("BEGIN IMMEDIATE")
        row = state.execute("SELECT status, receipt, community, account FROM dispatch WHERE digest = ?", (digest,)).fetchone()
        require(row is not None, "no dispatch exists for this digest")
        status, previous, community, account = row
        if status == "published":
            require(json.loads(previous) == receipt, "a different receipt already exists for this dispatch")
        else:
            require(status in ("sending", "needs_reconciliation", "manual_handoff"),
                    "only unresolved dispatch records can be reconciled")
            if status == "manual_handoff":
                validate_manual_receipt(receipt, community, account)
            state.execute("UPDATE dispatch SET status = 'published', updated_at = ?, receipt = ? WHERE digest = ?",
                          (now(), json.dumps(receipt), digest))
    return {"state": "published", "digest": digest, "receipt": receipt}


def validate_manual_receipt(receipt, community, account):
    text_fields(receipt, "account posted_at")
    require(aware(receipt["posted_at"]) <= datetime.now(timezone.utc), "publication time is in the future")
    board = urlsplit(community)
    post = urlsplit(receipt["url"])
    reddit_hosts = {"reddit.com", "www.reddit.com", "old.reddit.com"}
    if board.hostname in reddit_hosts:
        require(receipt["account"].removeprefix("u/").casefold() == account.removeprefix("u/").casefold(),
                "receipt author differs from the approved account")
        group = board.path.strip("/").split("/")
        permalink = post.path.strip("/").split("/")
        comment = len(permalink) == 6
        require(post.hostname in reddit_hosts and len(group) >= 2 and len(permalink) >= 4 and
                [part.casefold() for part in permalink[:3]] == ["r", group[1].casefold(), "comments"] and
                permalink[5 if comment else 3].casefold() ==
                receipt["post_id"].casefold().removeprefix("t1_" if comment else "t3_"),
                "Reddit post ID or community does not match the approved destination")
        if len(group) >= 4 and group[2].casefold() == "comments":
            require(permalink[3].casefold() == group[3].casefold(), "Reddit permalink is for a different thread")
    else:
        require(receipt["account"] == account, "receipt author differs from the approved account")


def evaluate(observations, metric, observation_hours, tolerance):
    require(observation_hours > 0 and 0 <= tolerance < observation_hours, "invalid observation window")
    groups, seen = {}, set()
    for row in observations:
        text_fields(row, "profile_id experiment_id variant url posted_at observed_at")
        require(https_url(row["url"]), "observation requires a real post URL")
        require(row["variant"] in ("A", "B"), "variant must be A or B")
        age = (aware(row["observed_at"]) - aware(row["posted_at"])).total_seconds() / 3600
        require(age >= 0, "observation is earlier than publication")
        if abs(age - observation_hours) > tolerance:
            continue
        value = row["metrics"].get(metric)
        if value is None:
            continue
        require(metric_value(metric, value), "observations use integer counts or signed vote scores")
        key = (row["profile_id"], row["experiment_id"])
        unique = (*key, row["url"])
        require(unique not in seen, "only one observation per URL in this window")
        seen.add(unique)
        groups.setdefault(key, {"A": [], "B": []})[row["variant"]].append(value)
    return [
        {"profile_id": profile, "experiment_id": experiment, "metric": metric, "hours": observation_hours,
         "n": {arm: len(values) for arm, values in arms.items()},
         "medians": {arm: median(values) if values else None for arm, values in arms.items()},
         "difference_b_minus_a": median(arms["B"]) - median(arms["A"]) if all(arms.values()) else None}
        for (profile, experiment), arms in sorted(groups.items())
    ]
