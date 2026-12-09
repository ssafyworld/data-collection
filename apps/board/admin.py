from django.contrib import admin

from apps.board.models import ContestPost


@admin.register(ContestPost)
class ContestPostAdmin(admin.ModelAdmin):
    list_display = ("title", "organizer", "deadline", "source", "is_hidden")
    list_editable = ("is_hidden",)
    list_filter = ("source", "is_hidden")
    search_fields = ("title", "organizer")
    ordering = ("deadline",)
