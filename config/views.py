import logging

from rest_framework.views import APIView

logger = logging.getLogger("api")


class LoggedAPIView(APIView):
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if 400 <= response.status_code < 500:
            logger.warning(
                "%s %s rejected with %s for user %s",
                request.method,
                request.path,
                response.status_code,
                getattr(request.user, "id", None),
            )
        return response
