import logging
from datetime import date, datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from decimal import Decimal

from django.db import models
from django.db.models import F, Sum, Count, Avg, Max, Min, Value, Q, ExpressionWrapper
from django.db.models.fields import FloatField, IntegerField, DecimalField
from django.db.models.functions import Cast, Coalesce, Extract, ExtractDay
from django.utils import timezone

logger = logging.getLogger(__name__)


class ReportService:
    def __init__(self):
        self._cache = {}
    
    @classmethod
    def _get_duration_expression(cls) -> ExpressionWrapper:
        return ExpressionWrapper(
            (Extract('end_time', 'epoch') - Extract('start_time', 'epoch')) / 3600.0,
            output_field=FloatField()
        )
    
    @classmethod
    def get_utilization_report(
        cls,
        target_date: date,
        space_ids: List[int] = None
    ) -> Dict[str, Any]:
        from apps.spaces.models import Space
        from apps.bookings.models import Booking
        
        logger.info(f"Generating optimized utilization report for date: {target_date}")
        
        active_spaces_qs = Space.objects.filter(is_active=True)
        if space_ids:
            active_spaces_qs = active_spaces_qs.filter(id__in=space_ids)
        
        total_spaces = active_spaces_qs.count()
        
        status_filter = Q(
            status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        
        date_filter = Q(start_time__date=target_date)
        
        duration_expr = cls._get_duration_expression()
        
        base_bookings_qs = Booking.objects.filter(status_filter & date_filter)
        
        total_bookings = base_bookings_qs.count()
        
        total_duration_agg = base_bookings_qs.aggregate(
            total_hours=Sum(duration_expr)
        )
        total_hours = total_duration_agg['total_hours'] or 0.0
        
        space_stats = base_bookings_qs.values(
            'space_id'
        ).annotate(
            bookings_count=Count('id'),
            total_hours=Sum(duration_expr)
        )
        
        space_stats_by_id = {
            stat['space_id']: {
                'bookings_count': stat['bookings_count'],
                'total_hours': stat['total_hours'] or 0.0
            }
            for stat in space_stats
        }
        
        active_spaces = list(
            active_spaces_qs.values(
                'id', 'name', 'space_type'
            )
        )
        
        space_details = []
        total_utilization = 0.0
        
        for space in active_spaces:
            space_id = space['id']
            stats = space_stats_by_id.get(space_id, {'bookings_count': 0, 'total_hours': 0.0})
            
            hours_booked = stats['total_hours']
            utilization_rate = min(100.0, hours_booked / 24.0 * 100) if hours_booked > 0 else 0.0
            total_utilization += utilization_rate
            
            space_details.append({
                'space_name': space['name'],
                'space_type': space['space_type'],
                'bookings': stats['bookings_count'],
                'hours_booked': round(hours_booked, 2),
                'utilization_rate': round(utilization_rate, 2)
            })
        
        avg_utilization = total_utilization / len(active_spaces) if active_spaces else 0.0
        
        return {
            'date': target_date.isoformat(),
            'total_spaces': total_spaces,
            'total_bookings': total_bookings,
            'total_hours_booked': round(total_hours, 2),
            'average_utilization_rate': round(avg_utilization, 2),
            'space_details': space_details
        }
    
    @classmethod
    def get_revenue_report(
        cls,
        target_date: date
    ) -> Dict[str, Any]:
        from apps.billing.models import Invoice, Payment
        
        logger.info(f"Generating optimized revenue report for date: {target_date}")
        
        invoices_qs = Invoice.objects.filter(created_at__date=target_date)
        payments_qs = Payment.objects.filter(payment_date__date=target_date)
        
        invoice_stats = invoices_qs.aggregate(
            total_invoiced=Coalesce(
                Sum('total_amount'),
                Value(Decimal('0.00'))
            ),
            invoices_count=Count('id')
        )
        
        payment_stats = payments_qs.aggregate(
            total_paid=Coalesce(
                Sum('amount'),
                Value(Decimal('0.00'))
            ),
            payments_count=Count('id')
        )
        
        overdue_invoices = Invoice.objects.filter(
            status=Invoice.STATUS_OVERDUE
        ).count()
        
        return {
            'date': target_date.isoformat(),
            'total_invoiced': round(float(invoice_stats['total_invoiced']), 2),
            'total_paid': round(float(payment_stats['total_paid']), 2),
            'invoices_count': invoice_stats['invoices_count'],
            'payments_count': payment_stats['payments_count'],
            'overdue_invoices': overdue_invoices
        }
    
    @classmethod
    def get_customer_report(
        cls,
        target_date: date
    ) -> Dict[str, Any]:
        from apps.customers.models import Customer, CustomerProfile
        from apps.bookings.models import Booking
        
        logger.info(f"Generating optimized customer report for date: {target_date}")
        
        new_customers = Customer.objects.filter(
            created_at__date=target_date
        ).count()
        
        status_filter = Q(
            bookings__status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        date_filter = Q(bookings__start_time__date=target_date)
        
        active_customers = Customer.objects.filter(
            status_filter & date_filter
        ).distinct().count()
        
        churn_at_risk = 0
        if CustomerProfile._meta.db_table:
            churn_at_risk = CustomerProfile.objects.filter(
                cancellation_rate__gt=Decimal('0.3')
            ).count()
        
        return {
            'date': target_date.isoformat(),
            'new_customers': new_customers,
            'active_customers': active_customers,
            'churn_at_risk': churn_at_risk
        }
    
    @classmethod
    def calculate_historical_utilization(
        cls,
        space_id: int,
        target_date: date,
        days_back: int
    ) -> float:
        from apps.bookings.models import Booking
        
        end_date = target_date
        start_date = end_date - timedelta(days=days_back)
        
        status_filter = Q(
            status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        date_filter = Q(
            start_time__date__gte=start_date,
            start_time__date__lt=end_date
        )
        space_filter = Q(space_id=space_id)
        
        bookings_qs = Booking.objects.filter(
            space_filter & status_filter & date_filter
        )
        
        if not bookings_qs.exists():
            return 0.5
        
        duration_expr = cls._get_duration_expression()
        
        total_hours_agg = bookings_qs.aggregate(
            total_hours=Sum(duration_expr)
        )
        total_hours = total_hours_agg['total_hours'] or 0.0
        
        max_hours = days_back * 24.0
        return min(1.0, total_hours / max_hours)
    
    @classmethod
    def get_batch_utilization_stats(
        cls,
        space_ids: List[int],
        start_date: date,
        end_date: date
    ) -> Dict[int, Dict[str, Any]]:
        from apps.bookings.models import Booking
        
        if not space_ids:
            return {}
        
        logger.info(f"Getting batch utilization stats for {len(space_ids)} spaces")
        
        status_filter = Q(
            status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        date_filter = Q(
            start_time__date__gte=start_date,
            start_time__date__lte=end_date
        )
        space_filter = Q(space_id__in=space_ids)
        
        duration_expr = cls._get_duration_expression()
        
        bookings_qs = Booking.objects.filter(
            space_filter & status_filter & date_filter
        )
        
        space_stats = bookings_qs.values(
            'space_id'
        ).annotate(
            total_bookings=Count('id'),
            total_hours=Sum(duration_expr),
            avg_utilization=Sum(duration_expr) / (24.0 * (end_date - start_date).days),
            checkins_count=Count(
                'id',
                filter=Q(status=Booking.STATUS_CHECKED_IN)
            ),
            cancellations_count=Count(
                'id',
                filter=Q(status=Booking.STATUS_CANCELLED)
            )
        )
        
        result = {}
        for stat in space_stats:
            space_id = stat['space_id']
            result[space_id] = {
                'total_bookings': stat['total_bookings'],
                'total_hours': stat['total_hours'] or 0.0,
                'avg_utilization': stat['avg_utilization'] or 0.0,
                'checkins_count': stat['checkins_count'],
                'cancellations_count': stat['cancellations_count']
            }
        
        for space_id in space_ids:
            if space_id not in result:
                result[space_id] = {
                    'total_bookings': 0,
                    'total_hours': 0.0,
                    'avg_utilization': 0.0,
                    'checkins_count': 0,
                    'cancellations_count': 0
                }
        
        return result
    
    @classmethod
    def get_training_data_for_utilization(
        cls,
        space_ids: List[int],
        days_back: int = 30
    ) -> Tuple[List[Dict[str, Any]], Dict[int, Dict[str, Any]]]:
        from apps.spaces.models import Space
        from apps.bookings.models import Booking
        
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=days_back)
        
        logger.info(f"Getting training data from {start_date} to {end_date}")
        
        spaces_qs = Space.objects.filter(is_active=True)
        if space_ids:
            spaces_qs = spaces_qs.filter(id__in=space_ids)
        
        spaces = list(spaces_qs.values('id', 'name', 'space_type'))
        
        status_filter = Q(
            status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        date_filter = Q(
            start_time__date__gte=start_date,
            start_time__date__lte=end_date
        )
        space_filter = Q(space__id__in=[s['id'] for s in spaces])
        
        duration_expr = cls._get_duration_expression()
        
        daily_stats = Booking.objects.filter(
            space_filter & status_filter & date_filter
        ).annotate(
            booking_date=Cast('start_time', models.DateField())
        ).values(
            'space_id',
            'booking_date'
        ).annotate(
            bookings_count=Count('id'),
            total_hours=Sum(duration_expr),
            checkins_count=Count(
                'id',
                filter=Q(status=Booking.STATUS_CHECKED_IN)
            ),
            cancellations_count=Count(
                'id',
                filter=Q(status=Booking.STATUS_CANCELLED)
            )
        ).order_by('space_id', 'booking_date')
        
        daily_data_by_space = {}
        for stat in daily_stats:
            space_id = stat['space_id']
            if space_id not in daily_data_by_space:
                daily_data_by_space[space_id] = []
            daily_data_by_space[space_id].append(stat)
        
        training_data = []
        space_summaries = {}
        
        for space in spaces:
            space_id = space['id']
            space_daily = daily_data_by_space.get(space_id, [])
            
            total_bookings = sum(d['bookings_count'] for d in space_daily)
            total_hours = sum(d['total_hours'] or 0.0 for d in space_daily)
            
            space_summaries[space_id] = {
                'space_name': space['name'],
                'space_type': space['space_type'],
                'total_bookings': total_bookings,
                'total_hours': round(total_hours, 2),
                'days_with_data': len(space_daily)
            }
            
            for daily_stat in space_daily:
                booking_date = daily_stat['booking_date']
                date_obj = booking_date if isinstance(booking_date, date) else date.fromisoformat(str(booking_date))
                
                day_of_week = date_obj.weekday()
                is_weekend = day_of_week >= 5
                is_month_end = date_obj.day >= 25
                is_month_start = date_obj.day <= 5
                
                avg_7d = cls.calculate_historical_utilization(
                    space_id, date_obj, 7
                )
                avg_30d = cls.calculate_historical_utilization(
                    space_id, date_obj, min(30, days_back)
                )
                
                capacity_utilization = min(1.0, (daily_stat['total_hours'] or 0.0) / 24.0)
                utilization_rate = min(1.0, daily_stat['bookings_count'] / max(1.0, capacity_utilization * 10))
                
                training_sample = {
                    'space_id': space_id,
                    'date': date_obj.isoformat(),
                    'utilization_rate': utilization_rate,
                    'features': {
                        'day_of_week': day_of_week,
                        'is_weekend': is_weekend,
                        'is_month_end': is_month_end,
                        'is_month_start': is_month_start,
                        'avg_utilization_7d': avg_7d,
                        'avg_utilization_30d': avg_30d,
                        'capacity_utilization': capacity_utilization
                    },
                    'was_booked': 1.0 if daily_stat['bookings_count'] > 0 else 0.0,
                    'revenue': 0.0
                }
                
                training_data.append(training_sample)
        
        return training_data, space_summaries
    
    @classmethod
    def get_training_data_for_pricing(
        cls,
        space_ids: List[int],
        days_back: int = 90
    ) -> Tuple[List[Dict[str, Any]], List[int]]:
        from apps.spaces.models import Space
        from apps.bookings.models import Booking
        
        end_date = timezone.now()
        start_date = end_date - timedelta(days=days_back)
        
        logger.info(f"Getting pricing training data from {start_date} to {end_date}")
        
        spaces_qs = Space.objects.filter(is_active=True)
        if space_ids:
            spaces_qs = spaces_qs.filter(id__in=space_ids)
        
        spaces = list(spaces_qs)
        processed_space_ids = [s.id for s in spaces]
        
        if not spaces:
            return [], []
        
        status_filter = Q(
            status__in=[
                Booking.STATUS_CONFIRMED,
                Booking.STATUS_CHECKED_IN,
                Booking.STATUS_COMPLETED
            ]
        )
        date_filter = Q(
            start_time__gte=start_date,
            end_time__lte=end_date
        )
        space_filter = Q(space_id__in=processed_space_ids)
        
        bookings_qs = Booking.objects.filter(
            space_filter & status_filter & date_filter
        ).select_related(
            'space', 'customer'
        ).order_by('start_time')
        
        training_data = []
        
        for booking in bookings_qs:
            booking_date = booking.start_time.date()
            day_of_week = booking_date.weekday()
            is_weekend = day_of_week >= 5
            is_peak_hour = 9 <= booking.start_time.hour < 18
            
            actual_price = float(booking.total_amount) if booking.total_amount else 0.0
            
            base_rate = float(booking.hourly_rate) if booking.hourly_rate else (
                float(booking.space.hourly_rate) if booking.space.hourly_rate else 100.0
            )
            
            duration_hours = (booking.end_time - booking.start_time).total_seconds() / 3600
            
            training_sample = {
                'space_id': booking.space_id,
                'base_rate': base_rate,
                'actual_price': actual_price,
                'booking_type': booking.booking_type,
                'features': {
                    'day_of_week': day_of_week,
                    'is_weekend': is_weekend,
                    'is_peak_hour': is_peak_hour,
                    'customer_value_score': 0.5,
                    'loyalty_score': 0.5,
                    'capacity_utilization': 0.5,
                    'discount_success_rate': 0.3
                },
                'was_booked': 1.0,
                'revenue': actual_price
            }
            
            training_data.append(training_sample)
        
        return training_data, processed_space_ids
    
    @classmethod
    def generate_full_report(
        cls,
        target_date: date = None,
        report_type: str = 'all'
    ) -> Dict[str, Any]:
        if target_date is None:
            target_date = timezone.now().date() - timedelta(days=1)
        
        reports = {}
        
        if report_type in ['all', 'utilization']:
            reports['utilization'] = cls.get_utilization_report(target_date)
        
        if report_type in ['all', 'revenue']:
            reports['revenue'] = cls.get_revenue_report(target_date)
        
        if report_type in ['all', 'customer']:
            reports['customer'] = cls.get_customer_report(target_date)
        
        return reports


report_service = ReportService()


def get_report_service() -> ReportService:
    return report_service
