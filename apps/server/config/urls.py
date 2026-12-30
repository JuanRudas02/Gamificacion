from django.urls import path

from config.api import internal_api, public_api

urlpatterns = [
    path("api/v1/", public_api.urls),
    path("api/", internal_api.urls),
]
