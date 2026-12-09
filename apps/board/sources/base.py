"""공모전 소스가 함께 쓰는 형식과 요청 도우미."""

import re
from dataclasses import dataclass
from datetime import date, datetime

import requests
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; ssafyworld-board-bot/0.1)"
TIMEOUT_SECONDS = 10
# 대한상의 KDT 참여·수료자를 받는 공모전은 SSAFY 교육생도 낼 수 있다.
KDT_PATTERN = re.compile(
    r"(?<![A-Z])KDT(?![A-Z])|K-?디지털|디지털\s*트레이닝|SSAFY|싸피|삼성\s*청년|대한상공회의소|대한상의",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Contest:
    external_id: str
    title: str
    url: str
    organizer: str
    deadline: date | None
    status: str
    targets: str = ""


def open_to_public(targets):
    """재학생이 아니어도 낼 수 있는지 본다. 대상이 비었거나 '기타'뿐이면 알 수 없으므로 남긴다."""
    compact = targets.replace(" ", "")
    if compact == "기타":
        return True
    return not compact or "일반인" in compact or "제한없음" in compact


def mentions_kdt(*texts):
    return any(KDT_PATTERN.search(text) for text in texts)


def request(method, url, **kwargs):
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    response = requests.request(method, url, headers=headers, timeout=TIMEOUT_SECONDS, **kwargs)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response


def clean(text):
    return " ".join((text or "").split())


def node_text(node):
    return clean(node.get_text(" ")) if node else ""


def parse_date(text, pattern):
    try:
        return datetime.strptime(text.strip(), pattern).date()
    except ValueError:
        return None


def body_text(url, selector):
    """상세 페이지의 공고 본문만 읽는다. 메뉴나 광고의 글자는 보지 않는다."""
    try:
        html = request("GET", url).text
    except requests.RequestException:
        return ""
    return node_text(BeautifulSoup(html, "html.parser").select_one(selector))


def require(name, contests):
    # 0건은 사이트 개편일 가능성이 높아 빈 결과로 넘기지 않는다.
    if not contests:
        raise ValueError(f"{name} 목록에서 항목을 찾지 못했습니다")
    return contests
