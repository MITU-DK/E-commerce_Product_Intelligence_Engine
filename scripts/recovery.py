"""Run a crash drill only in a new, disposable Compose project."""

from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor

ROOT = Path(__file__).resolve().parents[1]


def drill():
    project = "facet-drill-" + secrets.token_hex(5)
    env = dict(
        os.environ,
        FACET_PORT="0",
        SEARCH_EXPERIMENT="true",
        COOKIE_SECURE="false",
        GROQ_API_KEY="",
        RANK_MODEL="",
        SEARCH_RERANK="auto",
    )

    def compose(*args):
        return subprocess.check_output(
            ["docker", "compose", "-p", project, "-f", "docker-compose.yml", *args],
            cwd=ROOT,
            env=env,
            text=True,
        ).strip()

    def poll(check, timeout=120):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = check()
            if value:
                return value
            time.sleep(0.15)
        raise TimeoutError("Job did not reach expected state")

    try:
        compose("up", "--build", "-d", "--wait")
        base = "http://" + compose("port", "web", "80") + "/api/"
        client = build_opener(HTTPCookieProcessor(CookieJar()))

        def api(path, body=None, upload=False, opener=client):
            content = "application/json"
            if upload:
                content = "multipart/form-data; boundary=facet_boundary"
                raw = (
                    b'--facet_boundary\r\nContent-Disposition: form-data; name="file"; filename="demo.csv"\r\n'
                    b"Content-Type: text/csv\r\n\r\n" + body + b"\r\n--facet_boundary--\r\n"
                )
            else:
                raw = json.dumps(body).encode() if body is not None else None
            request = Request(base + path, raw, {"Content-Type": content, "X-Facet": "1"})
            with opener.open(request, timeout=60) as response:
                return json.load(response)

        creds = dict(username="drill", password=secrets.token_urlsafe(24))
        api("account/register", creds)
        try:
            api("jobs")
            raise AssertionError("Shopper could access admin area")
        except HTTPError as exc:
            assert exc.code == 403
        compose("exec", "-T", "gateway", "node", "promote.js", "drill")
        original = api("jobs")["jobs"][0]["revision"]
        query = dict(query="laptops under 50000")
        result = api("search", query)
        item = result["results"][0]["product_id"]
        for _ in range(2):
            api("account/open", dict(impression=result["impression"], product=item))
        assert api("account/experiment")["rows"][0]["clicks"] == 1
        api("account/save", dict(product=item, save=True))
        api("account/logout", {})
        assert api("account")["user"] is None
        api("account/login", creds)
        assert api("account/list")["results"][0]["product_id"] == item

        uploaded = (ROOT / "ai-service/demo.csv").read_bytes().replace(b"57990", b"57490")
        rev = api("upload-catalog", uploaded, upload=True)["revision"]
        assert rev != original
        job = api("jobs", dict(revision=rev))["id"]

        def state():
            return api("jobs?job_id=" + str(job))["jobs"][0]

        poll(lambda: state()["attempts"] > 0)
        compose("kill", "-s", "SIGKILL", "worker")
        assert state()["state"] == "pending"
        assert api("catalog/overview")["preview"][0]["price"] == 57990
        compose("start", "worker")
        poll(lambda: state()["state"] == "done")
        done = state()
        assert (
            done["attempts"] >= 2 and done["report"]["embedded"] == 0 and done["report"]["written"] == 1
        )
        assert api("catalog/overview")["preview"][0]["price"] == 57490
        job = api("jobs", dict(revision=original, rollback=True))["id"]
        poll(lambda: state()["state"] == "done")
        assert api("catalog/overview")["preview"][0]["price"] == 57990

        def read(i):
            data = api("search", dict(query=f"laptops under {50000 + i}"), opener=build_opener())
            assert len(data["results"]) == 4 and all(p["price"] < 50000 + i for p in data["results"])
            return data["version"]

        start = time.monotonic()
        with ThreadPoolExecutor(8) as pool:
            versions = list(pool.map(read, range(40)))
        assert len(set(versions)) == 1
        print(
            json.dumps(
                dict(
                    requests=len(versions),
                    clients=8,
                    seconds=round(time.monotonic() - start, 3),
                    worker_attempts=done["attempts"],
                    rollback_verified=True,
                    accounts_verified=True,
                    duplicate_clicks_counted_once=True,
                )
            )
        )
    finally:
        compose("down", "-v", "--rmi", "local")


if __name__ == "__main__":
    drill()
