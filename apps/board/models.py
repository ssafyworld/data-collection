from django.db import models


class ContestPost(models.Model):
    """게시판에 띄우는 공모전. 여러 사이트에 올라온 같은 대회는 한 행이다."""

    source = models.CharField("출처", max_length=20)
    external_id = models.CharField("원본 ID", max_length=40)
    title = models.CharField("제목", max_length=300)
    url = models.URLField("링크", max_length=500)
    organizer = models.CharField("주최", max_length=200, blank=True)
    deadline = models.DateField("마감일", null=True, blank=True)
    is_hidden = models.BooleanField("숨김", default=False)
    first_seen_at = models.DateTimeField("처음 수집", auto_now_add=True)
    last_seen_at = models.DateTimeField("마지막 수집")

    class Meta:
        verbose_name = "공모전"
        verbose_name_plural = "공모전"
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="unique_contest_source_id"),
        ]

    def __str__(self):
        return self.title
