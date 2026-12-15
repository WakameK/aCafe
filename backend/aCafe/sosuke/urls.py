from django.urls import path

from . import views

urlpatterns = [
    path("chat/", views.counter_chat, name="sosuke-counter-chat"),
    path("turns/<int:turn_id>/feedback/", views.turn_feedback, name="sosuke-turn-feedback"),
    path("turns/export/", views.turns_export, name="sosuke-turns-export"),
    path("turns/stats/", views.turns_stats, name="sosuke-turns-stats"),
    path("users/<int:user_id>/information-sheet/", views.generate_information_sheet, name="sosuke-info-sheet"),
]
