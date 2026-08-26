from django.shortcuts import render
from django.http import JsonResponse


def health_view(request):
    return JsonResponse({"status": "ok"})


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
