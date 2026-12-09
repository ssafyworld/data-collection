from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.board.models import ContestPost


def make_post(external_id, deadline_in=None, seen_days_ago=0, **fields):
    return ContestPost.objects.create(
        source="위비티",
        external_id=external_id,
        title=f"대회 {external_id}",
        url=f"https://example.com/{external_id}",
        deadline=None if deadline_in is None else timezone.localdate() + timedelta(days=deadline_in),
        last_collected_at=timezone.now() - timedelta(days=seen_days_ago),
        **fields,
    )


class ContestListTests(APITestCase):
    def titles(self, **params):
        response = self.client.get(reverse("contest-list"), params)
        self.assertEqual(response.status_code, 200)
        return [item["title"] for item in response.json()["results"]]

    def test_lists_open_visible_contests_by_deadline_without_login(self):
        make_post("late", deadline_in=10)
        make_post("today", deadline_in=0)
        make_post("closed", deadline_in=-1)
        make_post("hidden", deadline_in=3, is_hidden=True)
        make_post("undated")
        make_post("stale", seen_days_ago=8)

        self.assertEqual(self.titles(), ["대회 today", "대회 late", "대회 undated"])

    def test_paginates_by_eight(self):
        for number in range(9):
            make_post(str(number), deadline_in=number)

        self.assertEqual(len(self.titles()), 8)
        self.assertEqual(self.titles(page=2), ["대회 8"])

    def test_is_read_only(self):
        response = self.client.post(reverse("contest-list"), {"title": "x"})

        self.assertEqual(response.status_code, 405)
