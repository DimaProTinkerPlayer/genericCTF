from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from config.views import LoggedAPIView
from events.models import Event

from .selectors import scoreboard
from .serializers import ScoreboardQuerySerializer, ScoreboardRowSerializer


class ScoreboardPagination(PageNumberPagination):
    page_size = 50


class Scoreboard(LoggedAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        query = ScoreboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        event = None
        if event_id := query.validated_data.get("event"):
            try:
                event = Event.objects.get(pk=event_id)
            except Event.DoesNotExist:
                raise NotFound("Змагання не знайдено.") from None

        paginator = ScoreboardPagination()
        rows = paginator.paginate_queryset(scoreboard(event), request, view=self)
        first_place = (paginator.page.number - 1) * paginator.page_size + 1
        for place, row in enumerate(rows, start=first_place):
            row["place"] = place
        return paginator.get_paginated_response(ScoreboardRowSerializer(rows, many=True).data)
