from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from django.conf import settings
from django.core.mail import EmailMessage
from django.core.validators import EmailValidator
from django.core.exceptions import ValidationError
from django.contrib import messages
import logging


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
    form_data = {}
    if request.method == "POST" and request.POST.get("action") == "contact":
        form_data = {
            "first_name": (request.POST.get("first_name") or "").strip()[:100],
            "last_name": (request.POST.get("last_name") or "").strip()[:100],
            "email": (request.POST.get("email") or "").strip()[:254],
            "subject": (request.POST.get("subject") or "General Inquiry").strip()[:120],
            "message": (request.POST.get("message") or "").strip()[:10000],
        }
        if not all(form_data.values()):
            messages.error(request, "Please complete all fields before sending.")
        else:
            try:
                EmailValidator()(form_data["email"])
            except ValidationError:
                messages.error(request, "Please enter a valid email address.")
            else:
                body = (
                    "Website contact form message\n\n"
                    f"Name: {form_data['first_name']} {form_data['last_name']}\n"
                    f"Reply email: {form_data['email']}\n"
                    f"Topic: {form_data['subject']}\n\n"
                    f"Message:\n{form_data['message']}"
                )
                try:
                    EmailMessage(
                        subject=f"Website contact: {form_data['subject']}",
                        body=body,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        to=["support@offshorebank.us"],
                        reply_to=[form_data["email"]],
                    ).send(fail_silently=False)
                    contact_sent = True
                    form_data = {}
                    messages.success(request, "Your message was sent to support.")
                except Exception:
                    logging.getLogger(__name__).exception("Website contact email failed")
                    messages.error(request, "We couldn't send your message right now. Please email support@offshorebank.us.")
    return render(request, "core/contact.html", {"contact_sent": contact_sent, "form_data": form_data})


def privacy_view(request):
    return render(request, "core/privacy.html")


def terms_view(request):
    return render(request, "core/terms.html")


def error_404(request, exception):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
