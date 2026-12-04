"""Trace a product-specific post plan to reviewed reference elements."""

from catalog import POST_ELEMENTS, array_fields, find_pairs, https_url, require, text_fields, timeline


def review(profile, plan):
    text_fields(plan, "product post_format audience")
    require(plan.get("profile_id") == profile["id"], "strategy belongs to another community")
    references = plan["references"]
    require(isinstance(references, dict), "references must name a high and ordinary post")
    pair = (references.get("high"), references.get("ordinary"))
    require(any(pair == (item["high"], item["ordinary"]) for item in find_pairs(profile)),
            "strategy needs a comparable high and ordinary pair from this community")
    samples = {item["url"]: item for item in profile["samples"] if "breakdown" in item}
    require(all(url in samples for url in pair), "analyze both reference posts before reviewing a strategy")
    choices = plan["choices"]
    require(isinstance(choices, dict), "choices must be an object keyed by post element")
    evidence = {}
    cited = set()
    for element in POST_ELEMENTS:
        choice = choices.get(element)
        require(isinstance(choice, dict), f"strategy is missing {element}")
        text_fields(choice, "decision rationale")
        array_fields(choice, "reference_urls")
        urls = choice["reference_urls"]
        require(bool(urls) and len(set(urls)) == len(urls) and all(url in samples for url in urls),
                f"{element} must cite distinct reviewed sample URLs from this community")
        evidence[element] = [{"reference": url, **samples[url]["breakdown"][element]} for url in urls]
        cited.update(urls)
    require(cited.issuperset(pair), "the strategy must use both posts in the comparison")

    test = plan["experiment"]
    text_fields(test, "variable primary_metric observation_window method")
    require(test["variable"] in POST_ELEMENTS, "experiment variable must be a post element")
    require(test["method"] in ("panel", "public_approved"), "experiment needs a panel or approved public method")
    variants = test["variants"]
    require(isinstance(variants, dict) and set(variants) == {"A", "B"}, "experiment needs variants A and B")
    text_fields(variants, "A B")
    require(variants["A"].strip() != variants["B"].strip(), "experiment variants must differ")
    array_fields(test, "controls")
    require(bool(test["controls"]), "experiment controls must be explicit")
    rule = plan["community_rule"]
    text_fields(rule, "decision source_url")
    require(rule["decision"] in ("permitted", "conditional", "prohibited", "unclear"), "invalid community decision")
    require(https_url(rule["source_url"]), "community decision needs an HTTPS source")
    if test["method"] == "public_approved":
        require(rule["decision"] == "permitted" and profile["rules"]["promotion"] != "prohibited",
                "a public test requires verified promotion permission")

    period = timeline(profile, cited)
    if "period_decision" in plan:
        text_fields(plan["period_decision"], "shared_context differences effect_on_plan remaining_unknowns")
        require(all(samples[url].get("period_context") is not None for url in pair),
                "period decision requires timeline research for both comparison posts")

    return {"profile_id": profile["id"], "product": plan["product"], "post_format": plan["post_format"],
            "evidence": evidence, "timeline": period, "plan": plan}
