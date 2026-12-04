"""Small adapters for official publishing APIs. Credentials come from the operator."""

from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import stat
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from catalog import https_url, require


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, url):
        return None


def request_json(method, url, headers, data=None, *, form=False):
    request_headers = {"Accept": "application/json", "User-Agent": "community-market-skill/0.1", **headers}
    payload = None
    if data is not None:
        request_headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        payload = (urlencode(data) if form else json.dumps(data, ensure_ascii=False)).encode()
    request = Request(url, headers=request_headers, data=payload, method=method)
    try:
        with build_opener(RejectRedirect()).open(request, timeout=30) as response:
            result = json.loads(response.read(2_000_000))
    except HTTPError as error:
        raise RuntimeError(f"provider returned HTTP {error.code}") from None
    except (URLError, TimeoutError, HTTPException, ValueError):
        raise RuntimeError("provider connection or response could not be verified") from None
    if not isinstance(result, dict):
        raise RuntimeError("provider response was not an object")
    return result


def token_path(provider, account):
    identity = sha256(f"{provider}:{account}".encode()).hexdigest()
    return Path.home() / ".config" / "community-market-skill" / "credentials" / (identity + ".json")


def write_token(provider, account, token):
    path = token_path(provider, account)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        raise ValueError("credential directory must be private (0700)")
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, mode="w", delete=False, encoding="utf-8") as stream:
            temporary = Path(stream.name)
            json.dump({"token": token}, stream)
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def token_from(connection):
    env = connection.get("token_env")
    if env is not None:
        require(isinstance(env, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", env) is not None,
                "token_env must be an environment variable name")
        token = os.environ.get(env)
        message = f"set {env} in the operator environment"
    else:
        path = token_path(connection["provider"], connection["account"])
        require(path.is_file() and not path.is_symlink() and not stat.S_IMODE(path.stat().st_mode) & 0o077,
                "connect the account with oauth-login or provide token_env")
        token = json.loads(path.read_text(encoding="utf-8")).get("token")
        message = "stored login does not contain a valid token"
    require(isinstance(token, str) and token and not any(char.isspace() for char in token), message)
    return token


def slug(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value) is not None


def positive_id(value):
    return re.fullmatch(r"[1-9][0-9]*", str(value)) is not None


def origin(value):
    require(https_url(value), "invalid HTTPS origin")
    parts = urlsplit(value)
    require(parts.path in ("", "/") and not parts.query and not parts.fragment, "expected a bare HTTPS origin")
    return f"https://{parts.netloc}"


def validate_destination(profile, provider, target):
    url = urlsplit(profile["url"])
    if provider == "manual":
        require(not target, "manual destinations use the catalog board URL")
    elif provider == "naver-cafe":
        require(url.hostname in ("cafe.naver.com", "m.cafe.naver.com"), "target profile is not a Naver Cafe board")
        require(set(target) == {"club_id", "menu_id"} and all(map(positive_id, target.values())),
                "Naver Cafe needs positive club_id and menu_id")
        path_ids = re.search(r"/cafes/(\d+)/menus/(\d+)(?:/|$)", url.path)
        require(path_ids is not None and tuple(path_ids.groups()) == (str(target["club_id"]), str(target["menu_id"])),
                "use the official cafe board URL containing /cafes/<club_id>/menus/<menu_id>")
    elif provider == "qiita":
        require(url.hostname == "qiita.com" and set(target) == {"tags"} and isinstance(target["tags"], list),
                "Qiita target requires a tags array and a qiita.com board")
        require(0 < len(target["tags"]) <= 5 and all(isinstance(x, str) and x.strip() for x in target["tags"]),
                "Qiita needs one to five tags")
        board_tag = re.match(r"^/tags/([^/]+)", url.path)
        if board_tag:
            require(unquote(board_tag[1]).casefold() in {tag.casefold() for tag in target["tags"]},
                    "Qiita tags must include the catalog board tag")
    elif provider == "discourse":
        require(set(target) == {"origin", "category_id"} and positive_id(target["category_id"]),
                "Discourse needs an origin and positive category_id")
        require(url.netloc == urlsplit(origin(target["origin"])).netloc, "Discourse origin differs from board")
        require(bool(re.fullmatch(r"/c/(?:[^/]+/)+%s/?" % target["category_id"], url.path)),
                "use a Discourse category URL ending with the configured category ID")
    elif provider == "reddit":
        require(url.hostname in ("www.reddit.com", "reddit.com", "old.reddit.com"), "target profile is not a Reddit community")
        require(set(target) in ({"subreddit"}, {"subreddit", "flair_id"}) and slug(target["subreddit"]),
                "Reddit requires a subreddit and optional flair_id")
        require(url.path.strip("/").lower() == f"r/{target['subreddit'].lower()}", "subreddit differs from profile")
        if "flair_id" in target:
            require(slug(target["flair_id"]), "invalid Reddit flair ID")
    else:
        raise ValueError("unknown provider")


def account_identity(connection, token, request=request_json):
    provider, target = connection["provider"], connection["target"]
    auth = {"Authorization": f"Bearer {token}"}
    if provider == "naver-cafe":
        result = request("GET", "https://openapi.naver.com/v1/nid/me", auth)
        identity = result.get("response", {}).get("id")
    elif provider == "qiita":
        result = request("GET", "https://qiita.com/api/v2/authenticated_user", auth)
        identity = result.get("id")
    elif provider == "discourse":
        result = request("GET", origin(target["origin"]) + "/session/current.json", {"User-Api-Key": token})
        identity = (result.get("current_user") or {}).get("username")
    elif provider == "reddit":
        auth["User-Agent"] = f"community-market-skill/0.1 (by /u/{connection.get('account') or 'community-market-operator'})"
        result = request("GET", "https://oauth.reddit.com/api/v1/me", auth)
        identity = result.get("name")
    else:
        raise ValueError("unknown provider")
    require(isinstance(identity, str) and bool(identity), "provider did not confirm the account identity")
    return identity


def verify_identity(connection, request=request_json):
    if connection["provider"] == "manual":
        return {"mode": "manual", "status": "requires_browser_verification", "reported_account": connection["account"]}
    identity = account_identity(connection, token_from(connection), request)
    require(identity == connection["account"], "provider identity did not match the configured account")
    return {"mode": "api", "account": identity}


def publish(connection, draft, request=request_json):
    provider, target = connection["provider"], connection["target"]
    title, body = draft["title"], draft["body"]
    token = token_from(connection)
    auth = {"Authorization": f"Bearer {token}"}
    if provider == "naver-cafe":
        base = f"https://openapi.naver.com/v1/cafe/{target['club_id']}/menu/{target['menu_id']}/articles"
        # Naver's documented no-attachment request encodes each form value once.
        result = request("POST", base, auth, {"subject": title, "content": body}, form=True)
        item = result.get("message", {}).get("result", {})
        post_id, url = item.get("articleId"), item.get("articleUrl")
    elif provider == "qiita":
        result = request("POST", "https://qiita.com/api/v2/items", auth, {
            "title": title, "body": body, "tags": [{"name": name, "versions": []} for name in target["tags"]],
            "private": False, "tweet": False,
        })
        post_id, url = result.get("id"), result.get("url")
    elif provider == "discourse":
        base = origin(target["origin"])
        result = request("POST", base + "/posts.json", {"User-Api-Key": token}, {
            "title": title, "raw": body, "category": target["category_id"],
        })
        post_id, topic_id = result.get("id"), result.get("topic_id")
        url = f"{base}/t/{topic_id}" if positive_id(topic_id) else None
    elif provider == "reddit":
        auth["User-Agent"] = f"community-market-skill/0.1 (by /u/{connection['account']})"
        fields = {"api_type": "json", "sr": target["subreddit"], "kind": "self", "title": title, "text": body}
        if "flair_id" in target:
            fields["flair_id"] = target["flair_id"]
        result = request("POST", "https://oauth.reddit.com/api/submit", auth, fields, form=True)
        item = result.get("json", {})
        if item.get("errors"):
            raise RuntimeError("Reddit rejected the post")
        post_id, url = item.get("data", {}).get("id"), item.get("data", {}).get("url")
    else:
        raise ValueError("manual publishing has no API call")
    if post_id is None or not https_url(url):
        raise RuntimeError("provider did not return a confirmed post ID and HTTPS URL")
    return {"post_id": str(post_id), "url": url}


def capabilities(profile):
    host = urlsplit(profile["url"]).hostname
    platform = profile["platform"].casefold()
    known = {
        "cafe.naver.com": ("naver-cafe", "https://developers.naver.com/docs/login/cafe-api/cafe-api.md"),
        "m.cafe.naver.com": ("naver-cafe", "https://developers.naver.com/docs/login/cafe-api/cafe-api.md"),
        "qiita.com": ("qiita", "https://qiita.com/api/v2/docs"),
        "www.reddit.com": ("reddit", "https://support.reddithelp.com/hc/en-us/articles/42728983564564"),
        "reddit.com": ("reddit", "https://support.reddithelp.com/hc/en-us/articles/42728983564564"),
        "old.reddit.com": ("reddit", "https://support.reddithelp.com/hc/en-us/articles/42728983564564"),
        "www.producthunt.com": ("product-hunt-mcp", "https://www.producthunt.com/mcp/install"),
        "note.com": ("note-pro-mcp", "https://www.help-note.com/hc/ja/articles/64646461497881"),
        "zenn.dev": ("zenn-github", "https://zenn.dev/zenn/articles/connect-to-github"),
        "tsukutta.app": ("tsukutta-mcp", "https://tsukutta.app/en/guide/mcp"),
        "www.tsukutta.app": ("tsukutta-mcp", "https://tsukutta.app/en/guide/mcp"),
    }
    if platform == "discourse":
        connector, guide = "discourse", "https://meta.discourse.org/t/user-api-keys-specification/48536"
    else:
        connector, guide = known.get(host, (None, None))
    rules = profile["rules"]
    if rules["promotion"] == "prohibited" or rules.get("agent_draft") == "prohibited":
        route = "research"
    elif connector and rules.get("automation") != "prohibited":
        route = "check_official_connector"
    else:
        route = "manual_if_permitted"
    return {"profile_id": profile["id"], "board": profile["url"], "route": route, "connector": connector,
            "official_guide": guide, "promotion": rules["promotion"], "rule_source": rules["url"],
            "agent_draft": rules.get("agent_draft", "unclear"), "automation": rules.get("automation", "unclear")}


def observe(connection, post_id, request=request_json):
    """Read observed metrics only for a post by the configured account and destination."""
    from datetime import datetime, timezone

    provider, target, account = (connection[field] for field in ("provider", "target", "account"))
    require(provider in ("qiita", "discourse", "reddit"), "this connection uses manual or native-connector measurement")
    require(slug(post_id), "invalid provider post ID")
    token = token_from(connection)
    auth = {"Authorization": f"Bearer {token}"}
    if provider == "qiita":
        item = request("GET", f"https://qiita.com/api/v2/items/{post_id}", auth)
        tags = {tag["name"].casefold() for tag in item.get("tags", [])}
        require(item.get("id") == post_id and item.get("user", {}).get("id") == account and
                {tag.casefold() for tag in target["tags"]} <= tags, "Qiita post does not match the account and tags")
        url, posted_at = item.get("url"), item.get("created_at")
        metrics = {name: item.get(field) for name, field in
                   (("likes", "likes_count"), ("comments", "comments_count"),
                    ("stocks", "stocks_count"), ("views", "page_views_count"))}
    elif provider == "discourse":
        base = origin(target["origin"])
        user_auth = {"User-Api-Key": token}
        post = request("GET", base + f"/posts/{post_id}.json", user_auth)
        topic_id = post.get("topic_id")
        require(str(post.get("id")) == post_id and positive_id(topic_id) and post.get("post_number") == 1 and
                post.get("username") == account, "Discourse post is not the account's topic")
        topic = request("GET", base + f"/t/{topic_id}.json", user_auth)
        require(str(topic.get("category_id")) == str(target["category_id"]), "Discourse topic moved to another category")
        url, posted_at = base + f"/t/{topic_id}", post.get("created_at")
        posts_count = topic.get("posts_count")
        metrics = {"views": topic.get("views"),
                   "replies": posts_count - 1 if type(posts_count) is int and posts_count > 0 else None}
    else:
        auth["User-Agent"] = f"community-market-skill/0.1 (by /u/{account})"
        post_id = post_id.removeprefix("t3_")
        result = request("GET", "https://oauth.reddit.com/api/info?" + urlencode({"id": f"t3_{post_id}"}), auth)
        entries = result.get("data", {}).get("children", [])
        require(len(entries) == 1 and entries[0].get("kind") == "t3", "Reddit post could not be found")
        item = entries[0]["data"]
        require(item.get("id") == post_id and item.get("author") == account and
                item.get("subreddit", "").lower() == target["subreddit"].lower(), "Reddit post differs from the configured account or board")
        path = item.get("permalink", "")
        require(path.startswith(f"/r/{item['subreddit']}/comments/{post_id}/"), "unexpected Reddit permalink")
        url = "https://www.reddit.com" + path
        posted_at = datetime.fromtimestamp(item["created_utc"], timezone.utc).isoformat()
        metrics = {"reddit_score": item.get("score"), "comments": item.get("num_comments")}
    require(https_url(url) and isinstance(posted_at, str), "provider did not return post URL and publication time")
    return {"url": url, "posted_at": posted_at, "metrics": {k: v for k, v in metrics.items() if type(v) is int}}
