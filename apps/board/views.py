from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.pagination import PageNumberPagination

from apps.board.models import ContestPost

# 마감일이 없는 글은 최근 수집에서도 보였을 때만 보여준다.
UNDATED_VISIBLE_DAYS = 7


class ContestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContestPost
        fields = ["id", "title", "url", "organizer", "deadline", "source"]


class ContestPagination(PageNumberPagination):
    # 게임 게시판은 스크롤 대신 페이지를 넘긴다.
    page_size = 8


class ContestListView(generics.ListAPIView):
    serializer_class = ContestSerializer
    pagination_class = ContestPagination

    def get_queryset(self):
        recent = timezone.now() - timedelta(days=UNDATED_VISIBLE_DAYS)
        return (
            ContestPost.objects.filter(is_hidden=False)
            .filter(Q(deadline__gte=timezone.localdate()) | Q(deadline=None, last_collected_at__gte=recent))
            .order_by(F("deadline").asc(nulls_last=True), "id")
        )
