import logging
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import Settings

log = logging.getLogger(__name__)


class FetchError(RuntimeError):
    pass


class RobotsDenied(FetchError):
    pass


class Fetcher:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self.client = client or httpx.Client(timeout=settings.timeout, follow_redirects=False)
        self.owned_client = client is None
        self.next_request: dict[str, float] = {}
        self.robots: dict[str, tuple[float, RobotFileParser]] = {}
        self.random = random.Random(settings.seed)

    def close(self) -> None:
        if self.owned_client:
            self.client.close()

    def _wait(self, url: str, delay: float = 0) -> None:
        domain = urlsplit(url).netloc
        now = time.monotonic()
        time.sleep(max(0, self.next_request.get(domain, now) - now, delay))
        self.next_request[domain] = time.monotonic() + self.settings.domain_interval

    def _request(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username:
            raise FetchError("Only public HTTP(S) URLs without credentials are supported")
        delay = 0.0
        for attempt in range(self.settings.attempts):
            self._wait(url, delay)
            try:
                with self.client.stream(
                    "GET", url, headers={"User-Agent": self.settings.user_agent, **(headers or {})}
                ) as response:
                    content = bytearray()
                    for block in response.iter_bytes():
                        content.extend(block)
                        if len(content) > self.settings.max_bytes:
                            raise FetchError("Response exceeds max_bytes")
                    result = httpx.Response(
                        response.status_code,
                        headers={
                            key: value
                            for key, value in response.headers.items()
                            if key.lower() not in ("content-encoding", "content-length")
                        },
                        content=bytes(content),
                        request=response.request,
                    )
            except (httpx.TransportError, httpx.DecodingError) as exc:
                if attempt + 1 == self.settings.attempts:
                    raise FetchError(type(exc).__name__) from exc
                result = None
            if result is not None and result.status_code not in (429, 500, 502, 503, 504):
                return result
            delay = self.settings.backoff * (2**attempt) + self.random.uniform(0, 0.2)
            if result is not None and result.headers.get("Retry-After"):
                value = result.headers["Retry-After"]
                try:
                    delay = max(delay, float(value))
                except ValueError:
                    try:
                        delay = max(
                            delay,
                            (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds(),
                        )
                    except (ValueError, TypeError):
                        pass
            if delay > 300:
                raise FetchError("Server requested a retry later than this job's retry budget")
            log.warning("http_retry", extra={"attempt": attempt + 1})
        raise FetchError("Retry budget exhausted")

    def _allowed(self, url: str) -> None:
        parsed = urlsplit(url)
        origin = parsed.scheme + "://" + parsed.netloc
        entry = self.robots.get(origin)
        if entry is None or time.monotonic() - entry[0] > self.settings.robots_ttl:
            response = self._request(origin + "/robots.txt")
            parser = RobotFileParser()
            if response.status_code in (404, 410):
                parser.parse(["User-agent: *", "Disallow:"])
            elif response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                raise RobotsDenied("Cannot establish robots policy")
            entry = (time.monotonic(), parser)
            self.robots[origin] = entry
        policy = entry[1]
        if not policy.can_fetch(self.settings.user_agent, url):
            raise RobotsDenied("robots.txt disallows this URL")
        delay = policy.crawl_delay(self.settings.user_agent)
        if delay:
            domain = parsed.netloc
            self.next_request[domain] = max(
                self.next_request.get(domain, 0), time.monotonic() + float(delay)
            )

    def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        for _ in range(6):
            self._allowed(url)
            response = self._request(url, headers=headers)
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise FetchError("Redirect has no Location")
                destination = urljoin(url, location)
                if urlsplit(destination).netloc != urlsplit(url).netloc:
                    headers = None
                url = destination
                continue
            if response.status_code >= 400:
                raise FetchError("HTTP " + str(response.status_code))
            return response
        raise FetchError("Too many redirects")
