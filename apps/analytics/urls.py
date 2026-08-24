"""
URL configuration for the analytics app.
"""
from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("dashboard/", views.StoreAnalyticsView.as_view(), name="store-dashboard"),
    path("sales-report/", views.SalesReportView.as_view(), name="sales-report"),
    path("products/", views.ProductAnalyticsView.as_view(), name="product-analytics"),
]
