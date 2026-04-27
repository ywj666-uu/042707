from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    BookingViewSet, BookingConflictViewSet, BookingHistoryViewSet
)

router = DefaultRouter()
router.register(r'bookings', BookingViewSet, basename='booking')
router.register(r'conflicts', BookingConflictViewSet, basename='bookingconflict')
router.register(r'history', BookingHistoryViewSet, basename='bookinghistory')

urlpatterns = [
    path('', include(router.urls)),
]
