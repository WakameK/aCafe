from django.contrib import admin

from .models import Fragment, ListeningMark, Sculpture

# Register your models here.


@admin.register(Sculpture)
class SculptureAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "source", "status", "fragment_count", "created_at")
    list_filter = ("source", "status")


@admin.register(Fragment)
class FragmentAdmin(admin.ModelAdmin):
    list_display = ("id", "emotion", "color", "created_at")


@admin.register(ListeningMark)
class ListeningMarkAdmin(admin.ModelAdmin):
    list_display = ("user", "source", "last_heard_at")
