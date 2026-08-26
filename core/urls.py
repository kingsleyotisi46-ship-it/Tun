from django.urls import path
from . import views

urlpatterns = [
    path("robots.txt", views.robots_view, name="robots"),
    path("sitemap.xml", views.sitemap_view, name="sitemap"),
    path("health/", views.health_view, name="health"),
    path("", views.home_view, name="home"),
    path("about/", views.about_view, name="about"),
    path("personal/", views.personal_view, name="personal"),
    path("business/", views.business_view, name="business"),
    path("credit-cards/", views.credit_cards_view, name="credit_cards"),
    path("loans/", views.loans_view, name="public_loans"),
    path("rates/", views.rates_view, name="rates"),
    path("contact/", views.contact_view, name="contact"),
    path("privacy/", views.privacy_view, name="privacy"),
    path("terms/", views.terms_view, name="terms"),
]
