"""
URL configuration for the orders app.
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "orders"

router = DefaultRouter()
router.register(r"", views.OrderViewSet, basename="order")
router.register(r"coupons", views.CouponViewSet, basename="coupon")

urlpatterns = [
    path("webhook/", views.StripeWebhookView.as_view(), name="stripe-webhook"),
    path("dashboard/", views.OrderDashboardView.as_view(), name="order-dashboard"),
    path("", include(router.urls)),
]
