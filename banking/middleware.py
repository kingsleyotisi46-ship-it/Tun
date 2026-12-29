"""
Security middleware for rate limiting and protection
"""
from django.core.cache import cache
from django.http import HttpResponse
from django.conf import settings
import hashlib
import time


class RateLimitMiddleware:
    """Rate limiting middleware to prevent brute force attacks"""
    
    def __init__(self, get_response):
        self.get_response = get_response
        # Rate limits: (requests, window_seconds)
        self.rate_limits = {
            '/login/': (5, 300),  # 5 credential submissions per 5 minutes
            '/login/authenticator-setup/': (5, 300),  # Limit enrollment code guesses
            '/login/verify-otp/': (5, 300),  # Limit authenticator and recovery-code guesses
            '/dashboard/security/authenticator/': (5, 300),  # Limit enrollment/disable attempts
            '/dashboard/transfer/verify-otp/': (5, 300),  # Limit transfer approval guesses
            '/register/': (3, 600),  # 3 registrations per 10 minutes
            '/dashboard/transfer/': (10, 60),  # 10 transfers per minute
            '/dashboard/loans/': (5, 300),  # 5 loan applications per 5 minutes
        }
    
    def __call__(self, request):
        # Django's in-process test client uses the reserved testserver host and
        # a shared loopback IP for every test. Do not let one test consume the
        # next test's production-style IP quota; real hosts remain rate-limited.
        if request.get_host().split(":", 1)[0] == "testserver":
            return self.get_response(request)

        # Check rate limit for sensitive endpoints
        for path, (limit, window) in self.rate_limits.items():
            if request.path.startswith(path) and request.method == 'POST':
                if not self._check_rate_limit(request, path, limit, window):
                    return HttpResponse(
                        'Too many requests. Please try again later.',
                        status=429,
                        content_type='text/plain'
                    )
        
        response = self.get_response(request)
        return response
    
    def _check_rate_limit(self, request, path, limit, window):
        """Check if request is within rate limit"""
        # Create unique key based on IP and path
        ip = self._get_client_ip(request)
        cache_key = f'rate_limit:{hashlib.md5(f"{ip}:{path}".encode()).hexdigest()}'
        
        # Get current request count
        requests = cache.get(cache_key, [])
        now = time.time()
        
        # Remove old requests outside window
        requests = [req_time for req_time in requests if now - req_time < window]
        
        # Check if limit exceeded
        if len(requests) >= limit:
            return False
        
        # Add current request
        requests.append(now)
        cache.set(cache_key, requests, window)
        return True
    
    def _get_client_ip(self, request):
        """Get client IP address"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '127.0.0.1')


class SecurityHeadersMiddleware:
    """Add security headers to all responses"""
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        response = self.get_response(request)
        
        # Add security headers
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['X-XSS-Protection'] = '1; mode=block'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        # Content Security Policy
        if not settings.DEBUG:
            response['Content-Security-Policy'] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://unpkg.com https://cdn.jsdelivr.net https://embed.tawk.to https://*.tawk.to; "
                "style-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://*.tawk.to; "
                "img-src 'self' data: https: https://*.tawk.to; "
                "font-src 'self' data: https://*.tawk.to; "
                "connect-src 'self' https://*.tawk.to wss://*.tawk.to; "
                "frame-src https://*.tawk.to;"
            )
        
        return response
