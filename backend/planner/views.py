from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import GeocodeQuerySerializer, PlanRequestSerializer
from .services import geocoding, hotspots
from .services.http import ExternalServiceError
from .services.planner import TripRequest, plan_trip


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    query = GeocodeQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    try:
        return Response({"results": geocoding.search(query.validated_data["q"])})
    except ExternalServiceError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
def plan(request):
    body = PlanRequestSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    data = body.validated_data
    trip = TripRequest(
        origin=(data["origin"]["lat"], data["origin"]["lon"]),
        origin_label=data["origin"]["label"],
        destination=(data["destination"]["lat"], data["destination"]["lon"]),
        destination_label=data["destination"]["label"],
        departure=data["departure"],
        load_lb=data["load_lb"],
        interval_mi=int(data["interval_mi"]),
        hos=data["hos"],
    )
    try:
        return Response(plan_trip(trip))
    except ExternalServiceError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["GET"])
def hotspot(request):
    """A real trip through the worst forecast weather in the next ~36 h (demo preset)."""
    try:
        return Response(hotspots.find_hotspot_trip())
    except ExternalServiceError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    except LookupError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
