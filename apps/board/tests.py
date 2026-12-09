from datetime import date
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase

from apps.board.sources import allcon, thinkgood, thinkyou, wevity
from apps.board.management.commands import fetch_contests
from apps.board.models import ContestPost
from apps.board.services import exclude_reason, is_contest, is_dev_related, save_contests
from apps.board.sources.base import Contest, mentions_kdt, open_to_public

TODAY = date(2026, 12, 8)


def row(ix, title, day="D-5", status="접수중"):
    return f"""
    <li>
      <div class="tit">
        <a href="?c=find&s=1&gbn=view&gp=1&ix={ix}">{title}</a>
        <div class="sub-tit">분야 : 웹/모바일/IT</div>
      </div>
      <div class="organ">주최 기관</div>
      <div class="day">{day} <span class="dday">{status}</span></div>
    </li>
    """


def page(*rows):
    header = '<li class="top"><div class="tit">공모전명</div></li>'
    return f'<div class="ms-list"><ul class="list">{header}{"".join(rows)}</ul></div>'


def contest(title, deadline):
    return Contest("1", title, "https://example.com/1", "주최 기관", deadline, "")


class WevityTests(SimpleTestCase):
    def test_reads_fields_and_drops_badge(self):
        [result] = wevity.parse(page(row(111, 'AI 경진대회 <span class="stat">SPECIAL</span>')), TODAY)

        self.assertEqual(
            result,
            Contest(
                external_id="111",
                title="AI 경진대회",
                url="https://www.wevity.com/?c=find&s=1&gbn=view&ix=111",
                organizer="주최 기관",
                deadline=date(2026, 12, 13),
                status="접수중",
            ),
        )

    def test_computes_deadline_from_remaining_days(self):
        cases = {"D-30": date(2027, 1, 7), "D+2": date(2026, 12, 6), "D-Day": TODAY, "": None}

        for day, expected in cases.items():
            with self.subTest(day=day):
                [result] = wevity.parse(page(row(1, "대회", day=day)), TODAY)
                self.assertEqual(result.deadline, expected)

    def test_fails_when_list_is_missing(self):
        with self.assertRaises(ValueError):
            wevity.parse("<html></html>", TODAY)

    @mock.patch.object(wevity.time, "sleep")
    @mock.patch.object(wevity, "request")
    def test_reads_two_pages_and_details_of_open_contests(self, request, sleep):
        detail = (
            '<ul><li><span class="tit">응모대상</span> 일반인, 대학생</li>'
            '<li><span class="tit">접수기간</span> 2026-11-23 ~ 2026-12-12 D-5</li></ul>'
        )
        request.side_effect = [
            mock.Mock(text=page(row(1, "첫 대회"))),
            mock.Mock(text=page(row(1, "첫 대회"), row(2, "끝난 대회", day="D+1"))),
            mock.Mock(text=detail),
        ]

        results = wevity.fetch(TODAY)

        self.assertEqual([c.external_id for c in results], ["1", "2"])
        self.assertEqual([c.targets for c in results], ["일반인, 대학생", ""])
        # 상세 페이지의 날짜가 목록의 D-day 계산보다 우선한다.
        self.assertEqual([c.deadline for c in results], [date(2026, 12, 12), date(2026, 12, 7)])
        self.assertEqual(request.call_count, 3)
        self.assertEqual(sleep.call_count, 2)


class EligibilityTests(SimpleTestCase):
    def test_excludes_contests_only_for_students(self):
        cases = {
            "대학생": False,
            "대학생, 대학원생": False,
            "중학생, 고등학생": False,
            "일반인, 대학생, 기타": True,
            "제한 없음": True,
            "": True,
            "기타": True,
            "청소년, 기타": False,
        }

        for targets, expected in cases.items():
            with self.subTest(targets=targets):
                self.assertIs(open_to_public(targets), expected)


class AllconTests(SimpleTestCase):
    def test_reads_fields_from_html_fragments(self):
        data = {
            "rows": [
                {
                    "cl_srl": "545786",
                    "cl_title": "<a href='/view/contest/545786'><span class='badge'>NEW</span>해커톤</a>",
                    "cl_status": "<span class='badge cl_status2'>접수중</span><br>D-27",
                    "cl_date": "26.12.02~27.01.04",
                    "cl_host": "데이콘",
                    "cl_cate": "<span class='badge'>과학·공학·학술</span><span class='badge'>대학생</span>",
                }
            ]
        }

        [result] = allcon.parse(data)

        self.assertEqual(
            result,
            Contest(
                "545786",
                "해커톤",
                "https://www.all-con.co.kr/view/contest/545786",
                "데이콘",
                date(2027, 1, 4),
                "접수중",
                "대학생",
            ),
        )


class ThinkgoodTests(SimpleTestCase):
    def test_keeps_only_listing_fields(self):
        data = {
            "listJsonData": [
                {
                    "contest_pk": 113462,
                    "program_nm": "에이전트 해커톤",
                    "host_company": "주최 기관",
                    "finish_dt": "2026-12-21 20:00:00.0",
                    "email": "person@example.com",
                }
            ]
        }

        [result] = thinkgood.parse(data)

        self.assertEqual(result.deadline, date(2026, 12, 21))
        self.assertNotIn("person@example.com", repr(result))


class ThinkyouTests(SimpleTestCase):
    def test_skips_header_and_notice_rows(self):
        html = """
        <div class="thead tr"><div class="th">공모명</div></div>
        <div class="tr notice"><div class="title"><a href="/contest/1/"><h3>공지</h3></a></div></div>
        <div class="tr">
          <div class="title">
            <a href="/contest/68504/?page=1"><dl><dt><h3>SW 공모전</h3></dt><dd>주최 : 주최 기관</dd></dl></a>
          </div>
          <div class="etc">26-11-23 ~ 26-12-10</div>
          <div class="statNew"><p>마감임박</p>D-2</div>
          <div class="etc">6</div>
        </div>
        """

        [result] = thinkyou.parse(html)

        self.assertEqual(
            result,
            Contest(
                "68504",
                "SW 공모전",
                "https://thinkyou.co.kr/contest/68504/",
                "주최 기관",
                date(2026, 12, 10),
                "마감임박",
            ),
        )


class KdtEligibilityTests(SimpleTestCase):
    def test_finds_kdt_related_words(self):
        cases = {
            "대한상공회의소 주최 KDT 참여자": True,
            "K-디지털 트레이닝 수료생": True,
            "SSAFY 교육생": True,
            "SKDTEAM 소속": False,
            "전국 대학생": False,
        }

        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertIs(mentions_kdt(text), expected)

    def test_keeps_student_contest_when_body_allows_kdt(self):
        student_only = Contest("1", "AI 챌린지", "https://example.com/1", "주최", TODAY, "", "대학생")

        self.assertIsNone(exclude_reason(student_only, "대학생 또는 KDT 참여·수료자"))
        self.assertEqual(exclude_reason(student_only, "전국 대학생"), "대학생")


class BodyFilterTests(SimpleTestCase):
    def reason(self, title, body, targets="제한없음"):
        return exclude_reason(Contest("1", title, "https://example.com/1", "주최", TODAY, "", targets), body)

    def test_excludes_restricted_eligibility(self):
        body = "■ 공모대상: 교육청 및 각급 학교 소속 교직원 ■ 참가방법: 개인"

        self.assertEqual(self.reason("AI 활용 공모전", body, targets="기타"), "본문의 참가대상 제한")
        self.assertIsNone(self.reason("AI 공모전", "■ 지원자격 - 재직자 및 일반인 ■ 일정"))
        self.assertIsNone(self.reason("AI 공모전", "■ 지원자격 - 누구나 ■ 심사 - 공무원 심사위원"))

    def test_excludes_creative_works(self):
        body = "AI 창작 자유 주제로 만든 음악, 영상, 웹툰을 제출"

        self.assertEqual(self.reason("전국민 AI 공모전", body), "창작 공모")
        self.assertIsNone(self.reason("AI 해커톤", body))

    def test_idea_contest_needs_a_deliverable(self):
        reason = "산출물 없는 아이디어 공모"

        self.assertEqual(self.reason("AI 아이디어 공모전", "제출서류 참가 신청서 1부"), reason)
        self.assertEqual(self.reason("AI 경진대회", "AI 활용 아이디어를 공모합니다"), reason)
        self.assertIsNone(self.reason("AI 아이디어 공모전", "기획서와 프로토타입 제출"))
        self.assertIsNone(self.reason("AI 경진대회", "심사기준 아이디어 독창성"))
        self.assertIsNone(self.reason("AI 아이디어 공모전", ""))
        self.assertIsNone(self.reason("공공데이터 아이디어 공모전", "제출서류는 접수 페이지 참고"))


@mock.patch("django.utils.timezone.localdate", return_value=TODAY)
class FetchContestsCommandTests(SimpleTestCase):
    def test_prints_only_open_contests_and_reports_failed_source(self, localdate):
        out, err = StringIO(), StringIO()
        results = [contest("열린 해커톤", TODAY), contest("끝난 해커톤", date(2026, 12, 7))]

        with (
            mock.patch.object(wevity, "fetch", side_effect=ValueError("개편")),
            mock.patch.object(allcon, "fetch", return_value=results),
            mock.patch.object(thinkgood, "fetch", return_value=[]),
            mock.patch.object(thinkyou, "fetch", return_value=[]),
            mock.patch.object(fetch_contests, "body_text", return_value=""),
            mock.patch.object(fetch_contests.time, "sleep"),
            self.assertRaisesMessage(CommandError, "위비티"),
        ):
            call_command("fetch_contests", "--dry-run", stdout=out, stderr=err)

        self.assertIn("열린 해커톤", out.getvalue())
        self.assertNotIn("끝난 해커톤", out.getvalue())
        self.assertIn("위비티 실패: 개편", err.getvalue())


class TrainingFilterTests(SimpleTestCase):
    def test_drops_training_recruitment_only(self):
        cases = {
            "클라우드 시스템 운영 전문가 양성 과정(kdt)": False,
            "[부산국비지원] 보안 엔지니어 교육생 모집": False,
            "SK쉴더스 Rookies 37기 - 스마트융합보안과정 모집": False,
            "카티아(CATIA) 첨단 모빌리티 스쿨 6기 모집": False,
            "부트캠프 교육생 해커톤": True,
            "내가 만난 경주, 나만의 이야기": True,
            "2027 BATCH 공개 오디션 예비 창업자 모집": True,
        }

        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertIs(is_contest(title), expected)


class DevFilterTests(SimpleTestCase):
    def test_keeps_only_development_related_titles(self):
        cases = {
            "2026 LangChain Personal Agent Hackathon": True,
            "AI 게임 해커톤 2026": True,
            "AI로 만든 웹게임 공모": True,
            "AI·공공데이터 대국민 혁신 아이디어 공모전": True,
            "대구광역시 남구 AI 행정혁신 경진대회": True,
            "지역 관광 앱 개발 공모전": True,
            "AI뮤직비디오(영상) 공모전": False,
            "AI 플레이 콘텐츠 제작 공모전": False,
            "크리스마스 AI 음악 챌린지": False,
            "SBS문화재단 극본공모": False,
            "레드버튼 보드게임 공모전": False,
            "주거복지활동 우수사례 공모": False,
            "SAIL 단편영화 공모전": False,
        }

        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertIs(is_dev_related(title), expected)


class SaveContestsTests(TestCase):
    def item(self, source, ix, title, deadline=TODAY, organizer="주최 기관"):
        return source, Contest(ix, title, f"https://example.com/{ix}", organizer, deadline, "")

    def test_merges_same_contest_from_other_sites(self):
        found = [
            self.item("올콘", "1", "매일경제 매경 AladdinX AI 창업경진대회", organizer="매일경…"),
            self.item("씽유", "2", "매경 AladdinX AI 창업경진대회", organizer="매일경제"),
            self.item("올콘", "3", "비 마이 에이전트 Be My Agent 공모전"),
            self.item("씽유", "4", "비 마이 에이전트(Be My Agent) 공모전"),
        ]

        self.assertEqual(save_contests(found), (2, 2))
        self.assertEqual(save_contests(found), (0, 2))
        self.assertEqual(ContestPost.objects.count(), 2)
        self.assertEqual(ContestPost.objects.get(external_id="1").organizer, "매일경제")

    def test_keeps_different_contests_apart(self):
        found = [
            self.item("올콘", "1", "제1회 서울 AI 아이디어 공모전"),
            self.item("씽유", "2", "제2회 서울 AI 아이디어 공모전"),
            self.item("씽유", "3", "부산 데이터 해커톤 경진대회"),
            self.item("씽유", "4", "부산 데이터 해커톤 경진대회 청소년 부문"),
            self.item("올콘", "5", "제1회 서울 AI 아이디어 공모전", deadline=date(2027, 12, 8)),
        ]

        self.assertEqual(save_contests(found)[1], 0)

    def test_update_keeps_hidden_flag(self):
        save_contests([self.item("올콘", "1", "처음 제목")])
        ContestPost.objects.update(is_hidden=True)

        save_contests([self.item("올콘", "1", "바뀐 제목", deadline=date(2026, 12, 20))])

        post = ContestPost.objects.get()
        self.assertEqual((post.title, post.deadline, post.is_hidden), ("바뀐 제목", date(2026, 12, 20), True))
