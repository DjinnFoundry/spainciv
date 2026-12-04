"""Cached downloads with provenance.

Every file a source downloads lands in data/raw/<source_id>/ and is recorded in
that folder's manifest.json (url, sha256, size, retrieval time, and the server's
Last-Modified when it sends one, for a licence that asks for the update date). The manifest
feeds the in-app "Almanac", so every number on screen can be traced back to
an exact file.

Downloads are retried (RETRIES attempts, exponential backoff) on network errors,
timeouts, HTTP 5xx and HTTP 429 (waiting at least the server's Retry-After, up to MAX_WAIT); a failed attempt never leaves a partial file behind.
download_prefix() is the same for big sorted text files of which only one block
of lines is needed; download_many() fetches many files of one server over a single
kept-alive connection (for a server slow to connect to), and get_many() yields many
answers of one server over one connection without caching them (for a source that keeps
only an extract); discard() forgets a cached
file that turned out to be bad; adopt() records a file put there by hand (checked
against a pinned SHA-256), for a publisher whose server only answers a real browser. download(form=…) sends a
multipart/form-data POST instead of a GET, for a search form that answers only that (the IGN's earthquake catalogue).

OFFLINE (set by `python -m pipeline ... --offline`) means "use only what is
cached": download() of a missing file and url_exists() raise OfflineError.
Sources should consult it to skip discovery requests when cached data exists.
"""

from __future__ import annotations

import hashlib
import http.client
import itertools
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable

from .paths import RAW
from .store import atomic_write_text

USER_AGENT = "civ-usa-visualizer/0.1 (open data pipeline)"
OFFLINE = False  # set by the CLI's --offline flag
RETRIES = 3  # total attempts per download
BACKOFF = 2.0  # seconds before the 2nd attempt; doubles each time
MAX_WAIT = 300.0  # seconds: the longest Retry-After a 429 is waited for


class OfflineError(RuntimeError):
    """A network request was needed while running with --offline."""


class UnexpectedContentError(RuntimeError):
    """The server answered 200 but with an HTML page instead of the expected file."""


def _request(url: str, method: str = "GET", headers: dict | None = None, data: bytes | None = None) -> urllib.request.Request:
    return urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})


BOUNDARY = "----civpipelineformboundary"


def multipart(form: dict[str, str]) -> tuple[bytes, str]:
    """A multipart/form-data body of the text fields in `form`, and its Content-Type (a form that ignores urlencoded
    posts: the IGN's earthquake catalogue)."""
    parts = [f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in form.items()]
    return ("".join(parts) + f"--{BOUNDARY}--\r\n").encode(), f"multipart/form-data; boundary={BOUNDARY}"


def _retryable(exc: BaseException) -> bool:
    """True for transient failures: HTTP 5xx and 429 (too many requests), connection problems and timeouts (not other
    4xx)."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code == 429
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def retry_after(exc: urllib.error.HTTPError) -> float:
    """The seconds a 429 asks to wait (Retry-After in seconds), capped at MAX_WAIT; 0 when it doesn't say."""
    value = exc.headers.get("Retry-After", "") if exc.code == 429 and exc.headers else ""
    return min(float(value), MAX_WAIT) if value.strip().isdigit() else 0.0


def url_exists(url: str, timeout: int = 30) -> bool:
    """True if the server has `url`. Tries HEAD, then a 1-byte ranged GET (some servers, e.g. EIA, 503 on HEAD)."""
    if OFFLINE:
        raise OfflineError(f"--offline: cannot check {url}")
    for method, headers in (("HEAD", None), ("GET", {"Range": "bytes=0-0"})):
        try:
            with urllib.request.urlopen(_request(url, method, headers), timeout=timeout) as r:
                if r.status in (200, 206):
                    return True
        except urllib.error.HTTPError as exc:
            exc.close()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
    return False


def http_date(last_modified: str) -> str:
    """A manifest's Last-Modified as a date: 'Fri, 09 Oct 2026 13:33:43 GMT' → '2026-10-09'."""
    return parsedate_to_datetime(last_modified).date().isoformat()


def manifest_path(source_id: str) -> Path:
    return RAW / source_id / "manifest.json"


def read_manifest(source_id: str) -> dict:
    p = manifest_path(source_id)
    return json.loads(p.read_text()) if p.exists() else {}


def last_modified_day(entry: dict) -> str | None:
    """A manifest entry's Last-Modified as an ISO date ("2026-11-16"), or None when the server sent none. Ministries
    that license reuse under Ley 37/2007 ask for the date of the last update next to the source."""
    try:
        return parsedate_to_datetime(entry["last_modified"]).date().isoformat()
    except (KeyError, TypeError, ValueError):
        return None


def _context(cafile: Path | None) -> ssl.SSLContext | None:
    """The default TLS context, also trusting `cafile` (a root a publisher's chain needs that the system bundle lacks)."""
    if cafile is None:
        return None
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(cafile))
    return ctx


def _fetch_to(url: str, tmp: Path, timeout: int, headers: dict | None, expect_binary: bool, cafile: Path | None = None,
              meta: dict | None = None, form: dict[str, str] | None = None) -> tuple[str, int]:
    """One download attempt into `tmp`. Returns (sha256 hex, size). `meta` gets the response's Last-Modified
    (`last_modified`, as the server writes it) when the server sends one, and the URL a redirect ended at
    (`final_url`) when it is not `url`.

    A body shorter than the declared Content-Length (connection cut mid-transfer)
    raises ConnectionError, so the attempt is retried instead of cached.
    """
    digest = hashlib.sha256()
    size = 0
    if form is None:
        req = _request(url, headers=headers)
    else:
        body, ctype = multipart(form)
        req = _request(url, "POST", {"Content-Type": ctype, **(headers or {})}, body)
    with urllib.request.urlopen(req, timeout=timeout, context=_context(cafile)) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        length = resp.headers.get("Content-Length")
        identity = not resp.headers.get("Content-Encoding")
        if meta is not None:
            meta.pop("last_modified", None)
            meta.pop("final_url", None)
            if modified := resp.headers.get("Last-Modified"):
                meta["last_modified"] = modified
            if resp.geturl() != url:
                meta["final_url"] = resp.geturl()
        if expect_binary and ctype.startswith("text/html"):
            raise UnexpectedContentError(f"{url} returned an HTML page (Content-Type {ctype!r}), not a data file")
        with open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if length and identity and length.strip().isdigit() and size != int(length):
        raise ConnectionError(f"short read: got {size} of {length} bytes from {url}")
    return digest.hexdigest(), size


def _download_with(
    source_id: str, url: str, rel_path: str, attempt: Callable[[Path], tuple[str, int]], *,
    force: bool, note: str = "", extra: dict | None = None,
) -> Path:
    """Shared body of download() and download_prefix(): cache check, --offline, retries, atomic
    replace and the manifest entry. `attempt(tmp)` writes one try into `tmp` and returns
    (sha256 hex, size); `extra` (a dict, may be filled in by `attempt`) is merged into the entry."""
    dest = RAW / source_id / rel_path
    if dest.exists() and not force:
        return dest
    if OFFLINE:
        raise OfflineError(f"--offline: {source_id}/{rel_path} is not cached ({url})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    print(f"    ↓ {url}{note}")
    for n in range(1, RETRIES + 1):
        try:
            sha, size = attempt(tmp)
            break
        except BaseException as exc:
            tmp.unlink(missing_ok=True)
            if n == RETRIES or not _retryable(exc):
                raise
            wait = BACKOFF * 2 ** (n - 1)
            if isinstance(exc, urllib.error.HTTPError):
                wait = max(wait, retry_after(exc))
                exc.close()
            print(f"      attempt {n} failed ({exc}); retrying in {wait:g}s")
            time.sleep(wait)
    tmp.replace(dest)
    _record(source_id, {rel_path: _entry(url, sha, size, extra)})
    print(f"      {size / 1e6:.1f} MB")
    return dest


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def adopt(source_id: str, url: str, rel_path: str, *, sha256: str, last_modified: str | None = None,
          note: str = "") -> Path:
    """Record a raw file that was put in data/raw/<source_id>/<rel_path> by hand (a publisher whose server only answers
    a real browser): its bytes must hash to the pinned `sha256`, else ValueError and no entry. The manifest entry is
    a download's (url, sha256, bytes; `retrieved` = the file's modification time) plus the publisher's
    `last_modified` and a `note` on how it was fetched. An entry already there for the same hash is left as it is.
    Works under --offline: nothing is downloaded."""
    dest = RAW / source_id / rel_path
    if not dest.exists():
        raise FileNotFoundError(f"{source_id}/{rel_path} is not in {dest.parent}")
    sha = sha256_of(dest)
    if sha != sha256:
        raise ValueError(f"{source_id}/{rel_path}: SHA-256 {sha} is not the pinned {sha256}; the publisher may have "
                         f"revised the file: compare it, then update the pinned hash and Last-Modified")
    if read_manifest(source_id).get(rel_path, {}).get("sha256") == sha:
        return dest
    extra = {k: v for k, v in (("last_modified", last_modified), ("note", note)) if v}
    _record(source_id, {rel_path: _entry(url, sha, dest.stat().st_size, extra,
                                         datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc))})
    return dest


def _entry(url: str, sha: str, size: int, extra: dict | None = None, retrieved: datetime | None = None) -> dict:
    """A manifest entry: where a file came from, its digest and size, when it was retrieved (now unless `retrieved`
    says otherwise) and `extra`."""
    return {"url": url, "sha256": sha, "bytes": size,
            "retrieved": (retrieved or datetime.now(timezone.utc)).isoformat(timespec="seconds"), **(extra or {})}


def _record(source_id: str, entries: dict[str, dict]) -> None:
    """Add manifest entries (by relative path) to data/raw/<source_id>/manifest.json, atomically."""
    if not entries:
        return
    manifest = read_manifest(source_id)
    manifest.update(entries)
    atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))


def download(
    source_id: str,
    url: str,
    rel_path: str,
    *,
    force: bool = False,
    timeout: int = 600,
    headers: dict | None = None,
    expect_binary: bool = False,
    cafile: Path | None = None,
    form: dict[str, str] | None = None,
) -> Path:
    """Download `url` to data/raw/<source_id>/<rel_path> unless already cached.

    `headers` are extra request headers. With `expect_binary=True` a text/html
    response is an error (some publishers answer missing files with a 200 page).
    `cafile` is an extra root certificate to trust for this download.
    `form` sends its fields as a multipart/form-data POST instead of a GET; the manifest entry records them.
    """
    extra: dict = {"form": dict(form)} if form is not None else {}
    return _download_with(
        source_id, url, rel_path, lambda tmp: _fetch_to(url, tmp, timeout, headers, expect_binary, cafile, extra, form),
        force=force, extra=extra,
    )


def _stream_prefix(url: str, tmp: Path, prefix: bytes, header_start: bytes, timeout: int) -> tuple[str, int, int]:
    """One attempt of download_prefix(). Returns (sha256 hex, bytes, matching rows).

    The block is known to be complete only when a non-matching line follows it. If the stream
    ends first, it must be the true end of the body: with a declared Content-Length (identity
    encoding) a shorter read raises ConnectionError so the attempt is retried, not cached.
    (http.client's readline() returns b"" on a dropped connection instead of raising.)
    """
    digest, size, rows, inside, past_block, received = hashlib.sha256(), 0, 0, False, False, 0
    with urllib.request.urlopen(_request(url), timeout=timeout) as resp, open(tmp, "wb") as out:
        length = resp.headers.get("Content-Length")
        identity = not resp.headers.get("Content-Encoding")
        header = resp.readline()
        received += len(header)
        if not header.startswith(header_start):
            raise UnexpectedContentError(f"{url}: unexpected first line {header[:80]!r} (wanted {header_start!r}…)")
        for line in itertools.chain([header], iter(resp.readline, b"")):  # lazily: stop early
            if line is not header:
                received += len(line)
            is_match = line.startswith(prefix)
            if inside and not is_match:
                past_block = True
                break  # past the block: the rest of the file isn't needed
            inside = inside or is_match
            rows += is_match
            out.write(line)
            digest.update(line)
            size += len(line)
    if not past_block:  # reached EOF: make sure it was the real end of the body
        if length and identity and length.strip().isdigit() and received != int(length):
            raise ConnectionError(f"short read: stream ended after {received} of {length} bytes from {url}")
        # (a chunked body cut short raises IncompleteRead inside http.client: retried as well)
    if not rows:
        raise UnexpectedContentError(f"{url}: no rows starting with {prefix!r}")
    return digest.hexdigest(), size, rows


def download_prefix(
    source_id: str,
    url: str,
    rel_path: str,
    prefix: str,
    *,
    header_start: str = "",
    force: bool = False,
    timeout: int = 600,
) -> Path:
    """Like download(), but stop reading the response as soon as the contiguous block of lines
    that start with `prefix` has ended: the file keeps everything up to the end of that block.

    For big line-sorted files where one block is needed (e.g. the county rows of an ACS
    5-year table). The first line must start with `header_start` (publishers sometimes
    answer with an HTML page and a 2xx status). The manifest entry gets a "partial" note,
    and its sha256/bytes describe the saved prefix, not the whole remote file.
    """
    extra: dict = {}

    def attempt(tmp: Path) -> tuple[str, int]:
        sha, size, rows = _stream_prefix(url, tmp, prefix.encode(), header_start.encode(), timeout)
        extra["partial"] = f"header + rows up to the end of the {prefix} block ({rows} rows)"
        return sha, size

    return _download_with(
        source_id, url, rel_path, attempt, force=force, note=f" (rows {prefix}* only)", extra=extra
    )


class _KeptAlive:
    """One HTTP(S) connection to a host, reopened when the server drops it."""

    def __init__(self, scheme: str, host: str, timeout: int, cafile: Path | None = None):
        self.cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        self.host, self.timeout, self.conn = host, timeout, None
        self.extra = {"context": _context(cafile)} if scheme == "https" and cafile else {}

    def get(self, path: str, headers: dict) -> tuple[int, bytes, http.client.HTTPMessage]:
        if self.conn is None:
            self.conn = self.cls(self.host, timeout=self.timeout, **self.extra)
        try:
            self.conn.request("GET", path, headers=headers)
            resp = self.conn.getresponse()
            body = resp.read()  # raises IncompleteRead on a body cut short
        except BaseException:
            self.close()
            raise
        if resp.will_close:
            self.close()
        return resp.status, body, resp.headers

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None


def _one_server(urls) -> tuple[str, str]:
    """The (scheme, host) every URL of a batch shares; ValueError when they are not all on one server."""
    hosts = {(u.scheme, u.netloc) for u in map(urllib.parse.urlsplit, urls)}
    if len(hosts) != 1:
        raise ValueError(f"one server per batch, got {sorted(hosts)}")
    return next(iter(hosts))


def _get_retried(conn: _KeptAlive, url: str, headers: dict, ok: tuple[int, ...],
                 label: str) -> tuple[int, bytes, http.client.HTTPMessage]:
    """GET `url` on `conn` until it answers a status in `ok`. HTTP 5xx, 429 and dropped connections are retried
    (RETRIES attempts, the connection reopened); any other status, or the last failure, raises (urllib.error.HTTPError
    for a status)."""
    u = urllib.parse.urlsplit(url)
    path = u.path + (f"?{u.query}" if u.query else "")
    for n in range(1, RETRIES + 1):
        wait = BACKOFF * 2 ** (n - 1)
        try:
            status, body, resp_headers = conn.get(path, headers)
        except (OSError, http.client.HTTPException) as exc:  # dropped, reset, timed out, TLS
            if n == RETRIES:
                raise
            problem = exc
        else:
            if status in ok:
                return status, body, resp_headers
            error = urllib.error.HTTPError(url, status, f"HTTP {status}", resp_headers, None)
            if not _retryable(error) or n == RETRIES:
                raise error
            problem, wait = f"HTTP {status}", max(wait, retry_after(error))
        print(f"      {label}: attempt {n} failed ({problem}); retrying in {wait:g}s")
        time.sleep(wait)
    raise AssertionError("unreachable")


def get_many(urls, *, ok: tuple[int, ...] = (200, 404), headers: dict | None = None, delay: float = 0.0,
             timeout: int = 120, cafile: Path | None = None):
    """GET many URLs of one server over a single kept-alive connection, yielding (url, status, body) in order, with
    nothing cached: for a source that keeps only an extract of each answer (boe_titulos). A status in `ok` is yielded
    as it came; HTTP 5xx, 429 and dropped connections are retried as in download_many(). A URL that still fails, or
    answers another status, is yielded with that status (0 for a connection that never answered) and an empty body,
    so the caller can record it and go on. Requests are `delay` seconds apart; `cafile` as in download(). Raises
    OfflineError under --offline."""
    urls = list(urls)
    if not urls:
        return
    if OFFLINE:
        raise OfflineError(f"--offline: cannot fetch {len(urls)} URLs (first {urls[0]})")
    scheme, host = _one_server(urls)
    conn = _KeptAlive(scheme, host, timeout, cafile)
    req_headers = {"User-Agent": USER_AGENT, "Connection": "keep-alive", **(headers or {})}
    try:
        for url in urls:
            try:
                status, body, _ = _get_retried(conn, url, req_headers, ok, url)
            except urllib.error.HTTPError as exc:
                status, body = exc.code, b""
                exc.close()
            except (OSError, http.client.HTTPException):
                status, body = 0, b""
            yield url, status, body
            if delay:
                time.sleep(delay)
    finally:
        conn.close()


def download_many(
    source_id: str,
    items: list[tuple[str, str]],
    *,
    force: bool = False,
    timeout: int = 120,
    headers: dict | None = None,
    delay: float = 0.0,
    flush_every: int = 100,
    cafile: Path | None = None,
) -> list[Path]:
    """download() of many (url, rel_path) pairs of one server over a single kept-alive connection.

    For a server where each new connection is slow (the AEAT's sede takes about 20 s to accept one; a request on an
    open connection takes a few hundredths): download() opens a connection per file. Files are fetched in order,
    `delay` seconds apart; cached ones are skipped. Each file gets the same manifest entry as download() (with the
    server's Last-Modified), written every `flush_every` files and when the batch ends or fails, so an interrupted
    batch resumes where it stopped. HTTP 5xx, 429 and dropped connections are retried (RETRIES attempts, the
    connection reopened); any other status raises urllib.error.HTTPError. Returns the paths, in the order of `items`.
    `cafile` is an extra root certificate to trust, as in download().
    """
    if not items:
        return []
    scheme, host = _one_server(url for url, _ in items)
    paths = [RAW / source_id / rel for _, rel in items]
    todo = [(url, rel, dest) for (url, rel), dest in zip(items, paths) if force or not dest.exists()]
    if todo and OFFLINE:
        raise OfflineError(f"--offline: {len(todo)} files of {source_id} are not cached (first {todo[0][0]})")
    if todo:
        print(f"    ↓ {len(todo)} files from {scheme}://{host} over one connection")
    conn = _KeptAlive(scheme, host, timeout, cafile)
    pending: dict[str, dict] = {}
    req_headers = {"User-Agent": USER_AGENT, "Connection": "keep-alive", **(headers or {})}
    try:
        for k, (url, rel, dest) in enumerate(todo):
            _, body, resp_headers = _get_retried(conn, url, req_headers, (200,), rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_bytes(body)
            tmp.replace(dest)
            extra = {"last_modified": resp_headers["Last-Modified"]} if resp_headers.get("Last-Modified") else {}
            pending[rel] = _entry(url, hashlib.sha256(body).hexdigest(), len(body), extra)
            if len(pending) >= flush_every:
                _record(source_id, pending)
                pending.clear()
                print(f"      {k + 1} of {len(todo)}")
            if delay:
                time.sleep(delay)
    finally:
        conn.close()
        _record(source_id, pending)
    return paths


def discard(source_id: str, rel_path: str) -> None:
    """Delete a bad cached download and its manifest entry, so the next fetch retries it."""
    (RAW / source_id / rel_path).unlink(missing_ok=True)
    manifest = read_manifest(source_id)
    if manifest.pop(rel_path, None) is not None:
        atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))
