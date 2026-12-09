"""올콘 개발 분류. 목록 화면이 부르는 내부 API라 예고 없이 바뀔 수 있다."""

from bs4 import BeautifulSoup

from apps.board.sources.base import Contest, node_text, parse_date, request, require

NAME = "올콘"
BODY_SELECTOR = "#contest_body"
LIST_URL = "https://www.all-con.co.kr/page/ajax.contest_list.php"
LIST_BODY = "sortorder=asc&page=1&sortname=cl_order&ct[]=5&sc[]=31&stx=&sfl=&rows=15&t=1"
VIEW_URL = "https://www.all-con.co.kr/view/contest/"
# 분류 배지에는 분야와 참가대상이 섞여 있다.
TARGET_WORDS = {
    "제한없음", "일반인", "대학생", "대학원생", "어린이", "초등학생", "중학생", "고등학생",
    "청소년", "주부 및 영유아", "기업", "기타",
}


def parse(data):
    contests = []
    for row in data.get("rows") or []:
        external_id = str(row.get("cl_srl") or "")
        title_html = BeautifulSoup(row.get("cl_title") or "", "html.parser")
        for badge in title_html.select(".badge"):
            badge.decompose()
        # 새 글 표시는 배지 클래스가 아니라 글자로 붙어 온다.
        title = node_text(title_html).removesuffix("N 새글").strip()
        if not external_id or not title:
            continue
        status = BeautifulSoup(row.get("cl_status") or "", "html.parser").select_one("span")
        badges = BeautifulSoup(row.get("cl_cate") or "", "html.parser").select("span")
        targets = [node_text(badge) for badge in badges if node_text(badge) in TARGET_WORDS]
        # 접수 기간은 '26.12.02~27.01.04' 형식이다.
        end = (row.get("cl_date") or "").rpartition("~")[2]
        contests.append(
            Contest(
                external_id=external_id,
                title=title,
                url=VIEW_URL + external_id,
                organizer=row.get("cl_host") or "",
                deadline=parse_date(end, "%y.%m.%d"),
                status=node_text(status),
                targets=", ".join(targets),
            )
        )
    return require(NAME, contests)


def fetch(today):
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    return parse(request("POST", LIST_URL, data=LIST_BODY, headers=headers).json())
