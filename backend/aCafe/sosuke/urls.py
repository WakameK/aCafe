from django.urls import path

from . import sheet_views, views

urlpatterns = [
    path("chat/", views.chat, name="sosuke-chat"),
    path("chat/reset/", views.chat_reset, name="sosuke-chat-reset"),
    path("users/<int:user_id>/information-sheet/", views.generate_information_sheet, name="sosuke-info-sheet"),
    path("drinks/", views.drink_menu, name="sosuke-drinks"),
    path("drinks/order/", views.drink_order, name="sosuke-drink-order"),
    path("drinks/wait/", views.drink_wait, name="sosuke-drink-wait"),
    path("drinks/current/", views.drink_current, name="sosuke-drink-current"),
    path("turns/<int:turn_id>/feedback/", views.turn_feedback, name="sosuke-turn-feedback"),
    path("turns/export/", views.turns_export, name="sosuke-turns-export"),
    path("turns/stats/", views.turns_stats, name="sosuke-turns-stats"),
    path("turns/choices/", views.scoring_choices, name="sosuke-scoring-choices"),
]

# くまの情報提供書(会話から下書き → 本人が確認 → 手形 → PDF)
urlpatterns += [
    path("sheets/", sheet_views.sheets, name="sosuke-sheets"),
    path("sheets/<int:sheet_id>/", sheet_views.sheet_detail, name="sosuke-sheet"),
    path("sheets/<int:sheet_id>/stamp/", sheet_views.sheet_stamp, name="sosuke-sheet-stamp"),
    path("sheets/<int:sheet_id>/pdf/", sheet_views.sheet_pdf_download, name="sosuke-sheet-pdf"),
]
