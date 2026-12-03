from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/desk/", include("desk.urls")),
    path("api/sosuke/", include("sosuke.urls")),
    path("api/space/", include("space.urls")),
    path("api/atelier/", include("ayaka.api_urls")),
]
