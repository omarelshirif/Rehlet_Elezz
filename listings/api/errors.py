import logging

from django.db import OperationalError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger(__name__)

BUSY = 'المنصة مشغولة الآن، حاول مرة أخرى بعد لحظات.'
UNEXPECTED = 'حدث خطأ غير متوقع، حاول مرة أخرى.'


class Conflict(APIException):
    """What was asked for is already there; the message says what."""

    status_code = status.HTTP_409_CONFLICT


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        # Django's own words for it are English and name the model ("No Property matches…").
        exc = NotFound()
    response = exception_handler(exc, context)
    if response is None:
        # An error nobody expected used to leave as Django's HTML error page, which the
        # site's forms can't read. The log keeps what happened; the caller gets a sentence.
        logger.error('Unexpected error in %s', type(context.get('view')).__name__, exc_info=exc)
        set_rollback()
        if isinstance(exc, OperationalError):
            # "database is locked": a sync held the only write lock longer than the wait.
            return Response({'detail': BUSY}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'detail': UNEXPECTED}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    if isinstance(exc, Throttled):
        response.data = {'detail': 'عدد المحاولات كبير، يرجى المحاولة مرة أخرى لاحقاً.'}
    return response
