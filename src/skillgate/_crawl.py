"""Reads pages with crawl4ai, in a process of its own. Used by github_skills.py; not meant to be imported.

In: {"urls": [...], "seconds": n} on stdin. Out: {url: {"status": n, "text": "..."}} in the file named by argv[1].
A separate process, because crawl4ai prints to stdout, needs about 100 MB, and keeps files in the home folder unless told not to.
It uses crawl4ai's plain HTTP mode: no browser, and nothing on a page is run.
"""

import asyncio
import json
import os
import sys

if not hasattr(os, "O_NOFOLLOW"):
    # crawl4ai 0.9.7 needs this flag to save a text page, and Windows has no such flag. The folder is our own and new.
    os.O_NOFOLLOW = 0


async def main() -> None:
    from crawl4ai import CrawlerRunConfig, HTTPCrawlerConfig
    from crawl4ai.async_crawler_strategy import AsyncHTTPCrawlerStrategy

    job = json.load(sys.stdin)
    web = HTTPCrawlerConfig(headers={"User-Agent": "skillgate", "Accept": "*/*"}, follow_redirects=False, downloads_path=sys.argv[2])
    run = CrawlerRunConfig(page_timeout=job["seconds"] * 1000)
    got, few = {}, asyncio.Semaphore(6)

    async with AsyncHTTPCrawlerStrategy(web) as crawler:
        async def read(url: str) -> None:
            async with few:
                try:
                    page = await crawler.crawl(url, config=run)
                    got[url] = {"status": page.status_code, "text": page.html}
                except Exception as error:  # noqa: BLE001 - one bad page must not lose the others
                    got[url] = {"status": getattr(error, "status_code", None) or getattr(error, "status", None) or 0, "text": ""}

        await asyncio.gather(*(read(url) for url in job["urls"]))
    with open(sys.argv[1], "w", encoding="utf-8") as out:
        json.dump(got, out)


if __name__ == "__main__":
    asyncio.run(main())
