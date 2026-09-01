from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from django.conf import settings


def health_view(request):
    return JsonResponse({"status": "ok"})


def robots_view(request):
    sitemap_url = f"{settings.SITE_URL}/sitemap.xml"
    return HttpResponse(
        f"User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /admin-login/\n"
        f"Disallow: /dashboard/\nDisallow: /login/\nDisallow: /register/\n"
        f"Sitemap: {sitemap_url}\n",
        content_type="text/plain; charset=utf-8",
    )


def sitemap_view(request):
    public_paths = (
        "/",
        "/about/",
        "/personal/",
        "/business/",
        "/credit-cards/",
        "/loans/",
        "/rates/",
        "/contact/",
        "/privacy/",
        "/terms/",
    )
    urls = "\n".join(
        f"  <url><loc>{settings.SITE_URL}{path}</loc></url>" for path in public_paths
    )
    return HttpResponse(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n",
        content_type="application/xml; charset=utf-8",
    )


def home_view(request):
    quick_services = [
        {"icon": "💸", "label": "Transfer Money", "href": "/login/"},
        {"icon": "💳", "label": "Pay Bills", "href": "/login/"},
        {"icon": "📊", "label": "View Statement", "href": "/login/"},
        {"icon": "🔒", "label": "Secure Login", "href": "/login/"},
        {"icon": "📱", "label": "Mobile Banking", "href": "/login/"},
        {"icon": "🏧", "label": "ATM Locator", "href": "/contact/"},
    ]
    announcements = [
        {"date": "Mar 7", "title": "New Mobile App Update Available", "category": "Technology"},
        {"date": "Mar 5", "title": "Extended Banking Hours This Weekend", "category": "Service"},
        {"date": "Mar 3", "title": "Zero Fee International Transfers", "category": "Promotion"},
        {"date": "Mar 1", "title": "Q1 Interest Rate Announcement", "category": "Rates"},
    ]
    return render(
        request,
        "core/home.html",
        {
            "quick_services": quick_services,
            "announcements": announcements,
        },
    )


def about_view(request):
    return render(request, "core/about.html")


def personal_view(request):
    return render(request, "core/personal.html")


def business_view(request):
    return render(request, "core/business.html")


def credit_cards_view(request):
    return render(request, "core/credit_cards.html")


def loans_view(request):
    return render(request, "core/loans.html")


def rates_view(request):
    return render(request, "core/rates.html")


def contact_view(request):
    contact_sent = False
    if request.method == "POST" and request.POST.get("action") == "contact":
        contact_sent = True
    return render(request, "core/contact.html", {"contact_sent": contact_sent})


def privacy_view(request):
    return render(request, "core/privacy.html")


def terms_view(request):
    return render(request, "core/terms.html")


def error_404(request, exception):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
