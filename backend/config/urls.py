from django.urls import include, path

# Importa la registrazione dei modelli sul custom AdminSite.
import apps.accounts.admin  # noqa: F401
import apps.catalog.admin  # noqa: F401
import apps.ops.admin  # noqa: F401
import apps.ratings.admin  # noqa: F401
import apps.social.admin  # noqa: F401  # Invite admin; privacy/amici/blocchi esclusi
from api.v1 import api
from apps.accounts.admin_site import admin_site

urlpatterns = [
    path("admin/", admin_site.urls),
    path("api/v1/", api.urls),
    # Endpoint JSON di django-allauth (client browser): /api/v1/auth/browser/v1/...
    path("api/v1/auth/", include("allauth.headless.urls")),
]
