"""씽굿 게임·소프트웨어 분야. 목록 화면이 부르는 내부 API라 예고 없이 바뀔 수 있다.

응답에 담당자 이름·연락처·이메일이 들어 있어 필요한 항목만 꺼낸다.
"""

from apps.board.sources.base import Contest, clean, parse_date, request, require

NAME = "씽굿"
BODY_SELECTOR = "#tab01"
LIST_URL = "https://www.thinkcontest.com/thinkgood/user/contest/subList.do"
VIEW_URL = "https://www.thinkcontest.com/thinkgood/user/contest/view.do?contest_pk="
LIST_BODY = {
    "recordsPerPage": 20,
    "currentPageNo": 1,
    "contest_field": "CCFD002",
    "host_organ": "",
    "enter_qualified": "",
    "award_size": "",
    "searchStatus": "Y",
    "sidx": "putup_sdt",
    "sord": "DESC",
}


def parse(data):
    contests = []
    for row in data.get("listJsonData") or []:
        external_id = str(row.get("contest_pk") or "")
        title = clean(row.get("program_nm"))
        if not external_id or not title:
            continue
        # 마감 시각은 '2026-12-21 20:00:00.0' 형식이다.
        finish = (row.get("finish_dt") or "")[:10]
        contests.append(
            Contest(
                external_id=external_id,
                title=title,
                url=VIEW_URL + external_id,
                organizer=clean(row.get("host_company")),
                deadline=parse_date(finish, "%Y-%m-%d"),
                status="",
                targets=clean(row.get("enter_qualified_nm")),
            )
        )
    return require(NAME, contests)


def fetch(today):
    return parse(request("POST", LIST_URL, json=LIST_BODY).json())
