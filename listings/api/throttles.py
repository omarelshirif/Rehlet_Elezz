import hashlib

from rest_framework.throttling import SimpleRateThrottle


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
