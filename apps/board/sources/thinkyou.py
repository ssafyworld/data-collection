"""씽유 IT·SW 분야 목록.

목록에 참가대상이 없어, 사이트 검색 조건(sertarget: 1 직장인/일반인, 4 제한없음)의 결과에
없는 글을 학생·기타 전용으로 표시한다.
"""

import re
import time
from dataclasses import replace

from bs4 import BeautifulSoup

from apps.board.sources.base import Contest, node_text, parse_date, request, require

NAME = "씽유"
BODY_SELECTOR = "div.contest_outline"
LIST_URL = (
    "https://thinkyou.co.kr/contest/?page=1&pagesize=45&serstatus=&serdivision=&serfield=5"
    "&sertarget={}&serprizeMoney=&seritem=0&searchstr="
)
VIEW_URL = "https://thinkyou.co.kr/contest/"
PUBLIC_TARGETS = "1,4"
STUDENTS_ONLY = "학생·기타 전용"


def parse(html):
    contests = []
    for row in BeautifulSoup(html, "html.parser").select("div.tr:not(.notice):not(.thead)"):
        link = row.select_one("div.title a")
        if link is None:
            continue
        external_id = re.search(r"/contest/(\d+)/", link.get("href", ""))
        title = node_text(link.select_one("h3"))
        if external_id is None or not title:
            continue
        # 진행 기간은 '26-11-23 ~ 26-12-10' 형식이다.
        end = node_text(row.select_one("div.etc")).rpartition("~")[2]
        contests.append(
            Contest(
                external_id=external_id[1],
                title=title,
                url=f"{VIEW_URL}{external_id[1]}/",
                organizer=re.sub(r"^주최\s*:\s*", "", node_text(link.select_one("dd"))),
                deadline=parse_date(end, "%y-%m-%d"),
                status=node_text(row.select_one("div.statNew p")),
            )
        )
    return require(NAME, contests)


def fetch(today):
    contests = parse(request("GET", LIST_URL.format("")).text)
    time.sleep(1)
    public = parse(request("GET", LIST_URL.format(PUBLIC_TARGETS)).text)
    public_ids = {c.external_id for c in public}
    return [c if c.external_id in public_ids else replace(c, targets=STUDENTS_ONLY) for c in contests]
