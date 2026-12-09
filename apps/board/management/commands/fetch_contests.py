import time

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.board.services import exclude_reason, is_contest, is_dev_related, save_contests
from apps.board.sources import allcon, thinkgood, thinkyou, wevity
from apps.board.sources.base import body_text

SOURCES = (wevity, allcon, thinkgood, thinkyou)


class Command(BaseCommand):
    help = "공모전 사이트에서 마감 전이고 일반인이 낼 수 있는 개발 관련 공모전을 읽어 저장합니다."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="저장하지 않고 출력만 합니다.")

    def handle(self, *args, **options):
        today = timezone.localdate()
        found = []
        failed = []
        for source in SOURCES:
            # 한 곳이 실패해도 나머지는 계속 읽는다.
            try:
                contests = source.fetch(today)
            except Exception as error:
                failed.append(source.NAME)
                self.stderr.write(f"{source.NAME} 실패: {error}")
                continue
            open_contests = [c for c in contests if c.deadline is None or c.deadline >= today]
            eligible = []
            excluded = []
            for contest in open_contests:
                if not is_contest(contest.title):
                    reason = "교육 모집"
                elif not is_dev_related(contest.title):
                    reason = "개발 무관"
                else:
                    # 제목으로 거르지 못한 글만 본문을 연다.
                    time.sleep(1)
                    reason = exclude_reason(contest, body_text(contest.url, source.BODY_SELECTOR))
                if reason is None:
                    eligible.append(contest)
                else:
                    excluded.append(f"    제외: {contest.title} ({reason})")
            self.stdout.write(
                f"{source.NAME}: 전체 {len(contests)}건 중 마감 전 {len(open_contests)}건, 남김 {len(eligible)}건"
            )
            for line in excluded:
                self.stdout.write(line)
            found += [(source.NAME, contest) for contest in eligible]

        self.stdout.write("")
        found.sort(key=lambda pair: (pair[1].deadline is None, pair[1].deadline))
        for name, contest in found:
            self.stdout.write(f"{contest.deadline or '미정'}  [{name}] {contest.title} / {contest.organizer}")
            self.stdout.write(f"    {contest.url}")
        self.stdout.write(f"합계 {len(found)}건")
        if not options["dry_run"]:
            created, merged = save_contests(found)
            self.stdout.write(f"저장: 새 글 {created}건, 합친 중복 {merged}건")

        if failed:
            raise CommandError(f"읽지 못한 곳: {', '.join(failed)}")
