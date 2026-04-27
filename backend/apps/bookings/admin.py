from django.contrib import admin
from .models import Booking, BookingConflict, BookingHistory


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking_number', 'space', 'customer', 'status', 'payment_status', 'start_time', 'end_time', 'total_amount', 'created_at')
    list_filter = ('status', 'payment_status', 'booking_type', 'start_time', 'created_at')
    search_fields = ('booking_number', 'space__name', 'customer__name', 'purpose')
    readonly_fields = ('booking_number', 'created_at', 'updated_at')
    date_hierarchy = 'start_time'
    filter_horizontal = ()


@admin.register(BookingConflict)
class BookingConflictAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'conflicting_booking', 'conflict_type', 'resolved', 'created_at')
    list_filter = ('conflict_type', 'resolved', 'created_at')
    search_fields = ('booking__booking_number', 'description')
    readonly_fields = ('created_at',)


@admin.register(BookingHistory)
class BookingHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'booking', 'action', 'old_status', 'new_status', 'performed_by', 'created_at')
    list_filter = ('action', 'old_status', 'new_status', 'created_at')
    search_fields = ('booking__booking_number', 'description')
    readonly_fields = ('created_at',)
