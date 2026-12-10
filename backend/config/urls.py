from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path, re_path


def spa(request):
    """Serve the built React app for any non-API path (client-side routing)."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponse("Frontend not built. Run `npm run build` in /frontend.", status=503)
    return HttpResponse(index.read_bytes(), content_type="text/html")


urlpatterns = [
    path("api/", include("planner.urls")),
    re_path(r"^(?!api/).*$", spa),
]
