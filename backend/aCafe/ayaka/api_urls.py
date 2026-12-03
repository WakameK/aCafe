from django.urls import path

from . import api_views

# mysite/urls.py で "api/atelier/" の下に include している
urlpatterns = [
    path("gallery/", api_views.gallery, name="atelier-gallery"),
    path("storage/", api_views.storage, name="atelier-storage"),
    path("tank/", api_views.tank, name="atelier-tank"),
    path("listen/", api_views.listen, name="atelier-listen"),
    path("sculptures/<int:sculpture_id>/", api_views.sculpture_detail, name="atelier-sculpture"),
    path("sculptures/<int:sculpture_id>/break/", api_views.break_sculpture, name="atelier-break"),
]
