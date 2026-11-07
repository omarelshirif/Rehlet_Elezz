import hashlib

from rest_framework.exceptions import Throttled
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import exception_handler


class LoginUsernameThrottle(SimpleRateThrottle):
    """Limits password guessing against one account, whatever IP it comes from."""

    scope = 'login_username'

    def get_cache_key(self, request, view):
        data = request.data if hasattr(request.data, 'get') else {}
        username = str(data.get('username') or '').strip().lower()
        if not username:
            return None
        ident = hashlib.sha256(username.encode()).hexdigest()
        return self.cache_format % {'scope': self.scope, 'ident': ident}


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if isinstance(exc, Throttled) and response is not None:
        response.data = {'detail': 'عدد المحاولات كبير، يرجى المحاولة مرة أخرى لاحقاً.'}
    return response
