"""Community profiles, evidence checks and matched-reference summaries."""

from collections import Counter
from datetime import date, datetime
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CATALOG = Path(__file__).resolve().parents[1] / "references" / "catalog"
REGIONS = ("kr", "tw", "jp", "en")
PROMOTION = ("allowed", "conditional", "prohibited", "unknown")
POST_ELEMENTS = ("title_hook", "opening", "body_structure", "media", "cta", "tone",
                 "author_presentation", "timing", "comments", "product_application")
EVIDENCE_STATES = ("observed", "not_visible", "not_present", "inferred")


def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def https_url(value):
    if not isinstance(value, str) or any(char.isspace() or ord(char) < 32 for char in value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and bool(url.hostname) and url.username is None and url.password is None
    except ValueError:
        return False


def require(test, message):
    if not test:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def text_fields(data, keys):
    for key in keys.split():
        require(nonempty(data.get(key)), f"{key} must be nonempty text")


def array_fields(data, keys):
    for key in keys.split():
        values = data.get(key)
        require(isinstance(values, list) and all(map(nonempty, values)), f"{key} must be a text array")


def observed_date(value):
    return date.fromisoformat(value)


def published_date(value):
    normalized = re.sub(r"\.(\d+)", lambda match: "." + match[1][:6].ljust(6, "0"), value, count=1)
    return datetime.fromisoformat(normalized.replace("Z", "+00:00"))


def verify_breakdown(breakdown):
    require(isinstance(breakdown, dict), "breakdown must be an object")
    for element in POST_ELEMENTS:
        item = breakdown.get(element)
        require(isinstance(item, dict), f"breakdown is missing {element}")
        require(item.get("status") in EVIDENCE_STATES, f"invalid {element} evidence status")
        text_fields(item, "note")
        urls = item.get("urls")
        require(isinstance(urls, list) and bool(urls) and all(map(https_url, urls)),
                f"{element} needs source URLs")
    require(breakdown["product_application"]["status"] == "inferred", "product application is a hypothesis")


def verify_profile(profile, path):
    text_fields(profile, "id region name platform locale observed_on")
    require(profile["region"] in REGIONS, "unknown region")
    require(profile["region"] == path.parent.name, "region differs from directory")
    require(profile["id"].startswith(profile["region"] + "-") and
            path.stem in (profile["id"], profile["id"].split("-", 1)[1]),
            "filename must equal the prefixed profile id")
    require(https_url(profile.get("url")), "board URL must use HTTPS")
    observed_date(profile["observed_on"])
    if profile["timezone"] is not None:
        ZoneInfo(profile["timezone"])
    audience = profile["audience"]
    text_fields(audience, "description")
    array_fields(audience, "topics")
    require(audience["history"] is None or nonempty(audience["history"]), "invalid history")
    culture = profile["culture"]
    text_fields(culture, "voice")
    array_fields(culture, "native_terms formats assets")
    rules = profile["rules"]
    text_fields(rules, "detail")
    require(rules.get("promotion") in PROMOTION, "invalid promotion status")
    require(rules["url"] is None or https_url(rules["url"]), "invalid rule URL")
    require(rules["promotion"] == "unknown" or https_url(rules["url"]), "promotion decision needs a source")
    for field in ("agent_draft", "automation"):
        require(rules.get(field, "unclear") in ("permitted", "prohibited", "unclear"), f"invalid {field} rule")
    text_fields(profile["analysis"], "performance timing test limitations")
    require(isinstance(profile["sources"], list) and profile["sources"], "sources are required")
    for source in profile["sources"]:
        require(https_url(source.get("url")), "source URL must use HTTPS")
        require(source.get("kind") in ("board", "rules", "about", "post", "other"), "invalid source kind")
        text_fields(source, "note")
    require(isinstance(profile["samples"], list), "samples must be a list")
    urls = set()
    for sample in profile["samples"]:
        require(https_url(sample.get("url")), "sample URL must use HTTPS")
        require(sample["url"] not in urls, "duplicate sample URL")
        urls.add(sample["url"])
        text_fields(sample, "title format observed_on notes")
        observation = observed_date(sample["observed_on"])
        if sample["published_at"] is not None:
            require(published_date(sample["published_at"]).date() <= observation, "post is after observation")
        require(sample["group"] in ("high", "ordinary", "unclassified"), "invalid sample group")
        require(isinstance(sample["metrics"], dict), "metrics must be an object")
        require(all(nonempty(key) and metric_value(key, value) for key, value in sample["metrics"].items()),
                "metrics must be integer counts or signed vote scores")
        if "breakdown" in sample:
            try:
                verify_breakdown(sample["breakdown"])
            except ValueError as error:
                raise ValueError(f"{sample['url']}: {error}") from error


def load_catalog(root=CATALOG):
    profiles, issues = {}, []
    locations = {}
    for region in REGIONS:
        for path in sorted((root / region).glob("*.json")):
            try:
                profile = read_json(path)
                verify_profile(profile, path)
                url = profile["url"].rstrip("/")
                require(url not in locations, f"duplicate board URL also used by {locations.get(url)}")
                require(profile["id"] not in profiles, f"duplicate profile id {profile['id']}")
                locations[url] = profile["id"]
                profiles[profile["id"]] = profile
            except (ValueError, KeyError, TypeError, AttributeError, ZoneInfoNotFoundError) as error:
                issues.append(f"{path}: {error}")
    return profiles, issues


def metric_is_rank(name):
    return "rank" in name.casefold() or "順位" in name or "순위" in name or "名次" in name


def metric_value(name, value):
    signed_scores = {"score", "displayed_score", "reddit_score", "net_votes"}
    return type(value) is int and (value >= 0 or name.casefold() in signed_scores)


def find_pairs(profile, maximum_days=30):
    """Identify comparable candidates, leaving placement and causality to the reviewer."""
    samples = profile["samples"]
    ordinary = [sample for sample in samples if sample["group"] == "ordinary"]
    pairs = []
    for high in (sample for sample in samples if sample["group"] == "high" and sample["published_at"]):
        for baseline in ordinary:
            if high["format"] != baseline["format"] or not baseline["published_at"]:
                continue
            dates = [published_date(sample["published_at"]).date() for sample in (high, baseline)]
            if high["observed_on"] != baseline["observed_on"] or abs((dates[0] - dates[1]).days) > maximum_days:
                continue
            counts = []
            for metric in sorted(high["metrics"].keys() & baseline["metrics"].keys()):
                counts.append({"metric": metric, "high": high["metrics"][metric],
                               "ordinary": baseline["metrics"][metric], "rank": metric_is_rank(metric)})
            if any((item["high"] < item["ordinary"] if item["rank"] else item["high"] > item["ordinary"])
                   for item in counts):
                pairs.append({
                    "high": high["url"], "ordinary": baseline["url"], "format": high["format"],
                    "published_days_apart": abs((dates[0] - dates[1]).days),
                    "observed_on": high["observed_on"], "counts": counts,
                })
    return pairs


def coverage(profiles):
    result = {}
    for region in REGIONS:
        current = [profile for profile in profiles.values() if profile["region"] == region]
        evidence = [sample["breakdown"] for profile in current for sample in profile["samples"] if "breakdown" in sample]
        profiles_with_breakdown_pair = 0
        for profile in current:
            annotated = {sample["url"] for sample in profile["samples"] if "breakdown" in sample}
            profiles_with_breakdown_pair += any({pair["high"], pair["ordinary"]} <= annotated for pair in find_pairs(profile))
        result[region] = {
            "profiles": len(current),
            "platforms": dict(Counter(profile["platform"] for profile in current)),
            "rule_decisions": dict(Counter(profile["rules"]["promotion"] for profile in current)),
            "profiles_with_samples": sum(bool(profile["samples"]) for profile in current),
            "profiles_with_matched_pair": sum(bool(find_pairs(profile)) for profile in current),
            "samples": sum(len(profile["samples"]) for profile in current),
            "samples_with_breakdown": len(evidence),
            "profiles_with_breakdown_pair": profiles_with_breakdown_pair,
            "breakdown_status_by_element": {
                key: dict(Counter(record[key]["status"] for record in evidence)) for key in POST_ELEMENTS
            },
        }
    return result


def shortlist(profiles, regions, terms, limit):
    terms = [term.strip().casefold() for term in terms if term.strip()]
    rows = []
    for profile in profiles.values():
        if profile["region"] not in regions:
            continue
        topical = " ".join([profile["name"], *profile["audience"]["topics"], *profile["culture"]["native_terms"]]).casefold()
        context = profile["audience"]["description"].casefold()
        matched = [term for term in terms if term in topical or term in context]
        if terms and not matched:
            continue
        rows.append({
            "id": profile["id"], "region": profile["region"], "name": profile["name"],
            "url": profile["url"], "matched": matched, "promotion": profile["rules"]["promotion"],
            "sample_count": len(profile["samples"]), "has_matched_pair": bool(find_pairs(profile)),
            "score": sum(2 if term in topical else 1 for term in matched),
        })
    rows.sort(key=lambda row: (-row["score"], not row["has_matched_pair"], row["id"]))
    return rows[:limit] if limit else rows
