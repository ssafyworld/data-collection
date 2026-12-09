from django.urls import path

from apps.board.views import ContestListView

urlpatterns = [
    path("contests/", ContestListView.as_view(), name="contest-list"),
]
