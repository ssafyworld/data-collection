"""위비티 웹·모바일·IT 공모전 목록. 참가대상과 마감 날짜는 상세 페이지에서 읽는다.

목록의 D-day는 날짜가 바뀐 직후에 갱신되지 않을 때가 있어, 상세 페이지를 못 읽었을 때만 쓴다.
"""

import re
import time
from dataclasses import replace
from datetime import timedelta

import requests
from bs4 import BeautifulSoup

from apps.board.sources.base import Contest, node_text, parse_date, request, require

NAME = "위비티"
BODY_SELECTOR = "#viewContents"
LIST_URL = "https://www.wevity.com/?c=find&s=1&gub=1&cidx=20"
VIEW_URL = "https://www.wevity.com/?c=find&s=1&gbn=view&ix="
PAGES = (1, 2)
PAGE_INTERVAL_SECONDS = 1


def _deadline(day_text, today):
    """'D-5'는 5일 뒤, 'D+2'는 2일 전이 마감일이다."""
    if re.search(r"D-?Day", day_text, re.IGNORECASE):
        return today
    match = re.search(r"D([+-])(\d+)", day_text)
    if match is None:
        return None
    days = int(match[2])
    return today + timedelta(days=days if match[1] == "-" else -days)


def parse(html, today):
    contests = []
    for row in BeautifulSoup(html, "html.parser").select("div.ms-list > ul.list > li:not(.top)"):
        link = row.select_one("div.tit > a")
        if link is None:
            continue
        external_id = re.search(r"[?&]ix=(\d+)", link.get("href", ""))
        for badge in link.select("span"):
            badge.decompose()
        title = node_text(link)
        if external_id is None or not title:
            continue
        contests.append(
            Contest(
                external_id=external_id[1],
                title=title,
                url=VIEW_URL + external_id[1],
                organizer=node_text(row.select_one("div.organ")),
                deadline=_deadline(node_text(row.select_one("div.day")), today),
                status=node_text(row.select_one("div.day span.dday")),
            )
        )
    return require(NAME, contests)


def parse_targets(html):
    for label in BeautifulSoup(html, "html.parser").select("li > span.tit"):
        if node_text(label) == "응모대상":
            return node_text(label.parent).removeprefix("응모대상").strip()
    return ""


def parse_end_date(html):
    text = node_text(BeautifulSoup(html, "html.parser"))
    match = re.search(r"접수기간\s*\d{4}-\d{2}-\d{2}\s*~\s*(\d{4}-\d{2}-\d{2})", text)
    return parse_date(match[1], "%Y-%m-%d") if match else None


def _with_detail(contest):
    time.sleep(PAGE_INTERVAL_SECONDS)
    try:
        html = request("GET", contest.url).text
    except requests.RequestException:
        return contest
    return replace(contest, targets=parse_targets(html), deadline=parse_end_date(html) or contest.deadline)


def fetch(today):
    contests = {}
    for index, page in enumerate(PAGES):
        if index:
            time.sleep(PAGE_INTERVAL_SECONDS)
        for contest in parse(request("GET", f"{LIST_URL}&gp={page}").text, today):
            contests.setdefault(contest.external_id, contest)
    # 마감된 글은 상세 페이지를 열지 않는다.
    return [
        _with_detail(c) if c.deadline is None or c.deadline >= today else c
        for c in contests.values()
    ]
