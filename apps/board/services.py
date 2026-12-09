"""수집한 공모전을 거르고 합쳐 저장한다."""

import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.board.models import ContestPost
from apps.board.sources.base import mentions_kdt, open_to_public

# 씽유에 섞여 오는 교육생 모집 글. 대회를 뜻하는 말이 있으면 남긴다.
TRAINING_PATTERN = re.compile(
    r"교육생|수강생|양성\s*과정|국비|기초\s*교육|부트\s*캠프|과정\s*(\(KDT\)\s*)?모집|스쿨\s*\d+기|양성\s*교육",
    re.IGNORECASE,
)
CONTEST_PATTERN = re.compile(
    r"공모|대회|해커톤|챌린지|콘테스트|경진|올림피아드|어워드|contest|hackathon|challenge|competition|award",
    re.IGNORECASE,
)
# 개발 관련 여부는 제목으로 판단한다. 순서대로 본다.
# 1) 개발이 분명한 말이 있으면 남긴다.
DEV_PATTERN = re.compile(
    r"해커톤|hackathon|해킹|개발자|(앱|웹|서비스|게임|프로그램|플랫폼|SW|소프트웨어)\s*개발|코딩|coding|"
    r"프로그래밍|알고리즘|소프트웨어|(?<![A-Z])(SW|CTF|LLM|API|APP)(?![A-Z])|웹\s*게임|어플|앱|"
    r"데이터|(?<![A-Z])data|에이전트|(?<![A-Z])agent|오픈\s*소스|정보보호|사이버\s*보안",
    re.IGNORECASE,
)
# 2) 창작물 공모는 AI를 쓰더라도 뺀다.
CREATIVE_PATTERN = re.compile(
    r"영상|영화|film|video|UCC|숏폼|음악|뮤직|music|사진|디자인|아트|웹툰|만화|웹소설|극본|시나리오|문학|"
    r"글짓기|수기|이야기|포스터|네이밍|슬로건|캐릭터|콘텐츠|보드\s*게임",
    re.IGNORECASE,
)
# 3) 남은 글 중 기술 분야를 말하는 것만 남긴다.
TECH_PATTERN = re.compile(
    r"(?<![A-Z])(AI|ICT|IT|IoT)(?![A-Z])|인공지능|디지털|클라우드|블록체인|로봇|메타버스",
    re.IGNORECASE,
)
# 아래 규칙은 공고 본문을 본다.
# 참가대상 항목. 다음 항목 기호(■●○▶) 전까지만 읽는다.
ELIGIBILITY_PATTERN = re.compile(r"(?:공모|참가|참여|지원|응모|신청)\s*(?:대상|자격)\s*[:：]?([^■●○▶]{0,150})")
RESTRICTED_PATTERN = re.compile(r"교직원|교원|교사|임직원|재직자|공무원|재학생|재학\s*중")
OPEN_PATTERN = re.compile(r"일반인|국민\s*누구나|제한\s*없|무관|청년|취업\s*준비|취준생|미취업")
# 작품을 만들어 내는 창작 공모. 'AI 창작'이나 '음악, 영상, 웹툰'처럼 나열한다.
MEDIA = r"(?:음악|노래|영상|웹툰|이미지|그림|사진)"
CREATIVE_BODY_PATTERN = re.compile(rf"AI\s*창작|{MEDIA}\s*[,·/]\s*{MEDIA}", re.IGNORECASE)
IDEA_PATTERN = re.compile(r"아이디어(?:를|을)?\s*(?:공모|모집|제안)|활용\s*아이디어")
# 아이디어 공모는 직접 만든 것을 내야 할 때만 남긴다.
DELIVERABLE_PATTERN = re.compile(
    r"목업|mock-?up|프로토\s*타입|prototype|시제품|(?<![A-Z])MVP(?![A-Z])|산출물|결과물|소스\s*코드|GitHub|"
    r"구동|시연|(?:앱|웹|서비스)\s*(?:개발|출시|구현)",
    re.IGNORECASE,
)
# 제목이 포함 관계일 때 같은 대회로 보는 최소 글자 수.
MIN_CONTAINED_LENGTH = 10


def is_contest(title):
    return bool(CONTEST_PATTERN.search(title)) or not TRAINING_PATTERN.search(title)


def is_dev_related(title):
    if DEV_PATTERN.search(title):
        return True
    return not CREATIVE_PATTERN.search(title) and bool(TECH_PATTERN.search(title))


def is_restricted(body):
    """참가대상 항목이 특정 직업이나 재학생으로 한정하는지 본다."""
    return any(
        RESTRICTED_PATTERN.search(section) and not OPEN_PATTERN.search(section)
        for section in ELIGIBILITY_PATTERN.findall(body)
    )


def exclude_reason(contest, body):
    """빼야 하는 이유를 돌려주고, 남길 글이면 None. 본문을 못 읽었으면 목록 정보만 본다."""
    if not mentions_kdt(contest.title, contest.organizer, body):
        if not open_to_public(contest.targets):
            return contest.targets
        if is_restricted(body):
            return "본문의 참가대상 제한"
    if not body:
        return None
    if not DEV_PATTERN.search(contest.title) and CREATIVE_BODY_PATTERN.search(body):
        return "창작 공모"
    is_idea = "아이디어" in contest.title or IDEA_PATTERN.search(body)
    # 공공데이터 활용 공모는 산출물 언급이 없어도 남긴다.
    if is_idea and "공공데이터" not in contest.title and not DELIVERABLE_PATTERN.search(body):
        return "산출물 없는 아이디어 공모"
    return None


def title_key(title):
    """띄어쓰기와 기호만 다른 제목을 같게 만든다."""
    return re.sub(r"[^0-9a-z가-힣]", "", title.lower())


def _close(first, second, days):
    return first is None or second is None or abs(first - second) <= timedelta(days=days)


def _is_same(post, source, contest):
    old, new = title_key(post.title), title_key(contest.title)
    if old == new:
        return _close(post.deadline, contest.deadline, days=7)
    # 한쪽에만 주최사 이름 등이 덧붙은 경우. 같은 사이트의 다른 글은 합치지 않는다.
    shorter, longer = sorted((old, new), key=len)
    return (
        post.source != source
        and len(shorter) >= MIN_CONTAINED_LENGTH
        and shorter in longer
        and _close(post.deadline, contest.deadline, days=1)
    )


@transaction.atomic
def save_contests(found):
    """(출처 이름, Contest) 목록을 저장하고 (새로 만든 수, 합친 중복 수)를 돌려준다."""
    now = timezone.now()
    posts = list(ContestPost.objects.all())
    by_id = {(post.source, post.external_id): post for post in posts}
    created = merged = 0
    seen = set()

    for source, contest in found:
        title = contest.title[:300]
        organizer = contest.organizer[:200]
        post = by_id.get((source, contest.external_id))
        if post is not None:
            post.title = title
            post.url = contest.url
            post.organizer = organizer or post.organizer
            post.deadline = contest.deadline or post.deadline
        else:
            post = next((p for p in posts if _is_same(p, source, contest)), None)
            if post is None:
                post = ContestPost(
                    source=source,
                    external_id=contest.external_id,
                    title=title,
                    url=contest.url,
                    organizer=organizer,
                    deadline=contest.deadline,
                )
                posts.append(post)
                by_id[(source, contest.external_id)] = post
                created += 1
            else:
                # 먼저 저장한 글을 대표로 두고 빈 칸이나 잘린 주최사만 채운다.
                if organizer and (not post.organizer or post.organizer.endswith("…")):
                    post.organizer = organizer
                post.deadline = post.deadline or contest.deadline
        if post.pk in seen:
            merged += 1
        post.last_collected_at = now
        post.save()
        seen.add(post.pk)

    return created, merged
