from django.urls import path

from . import views

urlpatterns = [
    path("chat/", views.chat, name="sosuke-chat"),
    path("users/<int:user_id>/information-sheet/", views.generate_information_sheet, name="sosuke-info-sheet"),
    path("drinks/", views.drink_menu, name="sosuke-drinks"),
    path("drinks/order/", views.drink_order, name="sosuke-drink-order"),
    path("drinks/wait/", views.drink_wait, name="sosuke-drink-wait"),
    path("drinks/current/", views.drink_current, name="sosuke-drink-current"),
]
