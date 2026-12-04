"""Build an equal-age historical reference cohort from authorized source observations."""

from collections import Counter, defaultdict
from statistics import median
from zoneinfo import ZoneInfo

from campaign import aware
from catalog import https_url, metric_is_rank, metric_value, nonempty, require, text_fields


def compare(rows, metric, hours, tolerance, timezone, minimum):
    require(hours > 0 and 0 <= tolerance < hours and minimum >= 5, "invalid observation window or cohort minimum")
    require(not metric_is_rank(metric), "cohort requires an engagement count or signed vote score, not a rank")
    local_zone = ZoneInfo(timezone) if timezone else None
    grouped = defaultdict(list)
    ids = set()
    for row in rows:
        text_fields(row, "profile_id url format published_at observed_at")
        require(https_url(row["url"]), "cohort post needs an HTTPS URL")
        require(type(row.get("excluded", False)) is bool, "excluded must be a boolean")
        if row.get("excluded"):
            require(nonempty(row.get("exclusion_reason")), "excluded posts need a reason")
            continue
        published = aware(row["published_at"])
        age = (aware(row["observed_at"]) - published).total_seconds() / 3600
        require(age >= 0, "publication precedes measurement")
        if abs(age - hours) > tolerance:
            continue
        value = row["metrics"].get(metric)
        if value is None:
            continue
        require(metric_value(metric, value), "metrics must be integer counts or signed vote scores")
        key = (row["profile_id"], row["format"])
        unique = (row["profile_id"], row["url"])
        require(unique not in ids, "a post can enter an observation window only once")
        ids.add(unique)
        features = row.get("features", {})
        require(isinstance(features, dict) and all(nonempty(k) and nonempty(v) for k, v in features.items()),
                "features must map field names to observed labels")
        grouped[key].append({
            "score": value, "url": row["url"], "age_hours": round(age, 2),
            "features": features, "local_datetime": published.astimezone(local_zone).isoformat() if local_zone else None,
        })
    result = []
    for (profile, format_name), records in sorted(grouped.items()):
        ranked = sorted(records, key=lambda row: (row["score"], row["url"]))
        mid = median(row["score"] for row in ranked)
        upper = ranked[min(len(ranked) - 1, len(ranked) * 3 // 4)]["score"]
        summary = {
            "profile_id": profile, "format": format_name, "n": len(ranked), "metric": metric,
            "hours": hours, "tolerance": tolerance, "median": mid, "upper_quartile_threshold": upper,
            "high": [], "ordinary": [], "feature_counts": {},
        }
        if len(ranked) >= minimum and upper > mid:
            summary["high"] = [row for row in ranked if row["score"] >= upper]
            candidates = [row for row in ranked if row["score"] < upper]
            bounds = sorted({abs(row["score"] - mid) for row in candidates})
            threshold = bounds[0]
            summary["ordinary"] = [row for row in candidates if abs(row["score"] - mid) <= threshold]
            for band in ("high", "ordinary"):
                features = defaultdict(Counter)
                for row in summary[band]:
                    for name, label in row["features"].items():
                        features[name][label] += 1
                summary["feature_counts"][band] = dict(features)
        result.append(summary)
    return result
