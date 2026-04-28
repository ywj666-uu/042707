from typing import Dict, List, Any, Optional, Type, Generic, TypeVar
from abc import ABC, abstractmethod
from datetime import date, datetime
from django.db.models import Model, Count, Sum, Avg

from .interfaces import IRepository, ICustomerFeatureExtractor, IConfiguration
from .config import get_config

T = TypeVar('T', bound=Model)


class BaseRepository(Generic[T], IRepository[T]):
    model: Type[T] = None
    
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
    
    def get_by_id(self, identifier: Any) -> Optional[T]:
        try:
            return self.model.objects.get(pk=identifier)
        except self.model.DoesNotExist:
            return None
    
    def get_all(self, filters: Dict[str, Any] = None) -> List[T]:
        queryset = self.model.objects.all()
        if filters:
            queryset = queryset.filter(**filters)
        return list(queryset)
    
    @abstractmethod
    def to_dict(self, entity: T) -> Dict[str, Any]:
        pass


class CustomerData:
    def __init__(self, data: Dict[str, Any]):
        self._data = data
    
    @property
    def id(self) -> int:
        return self._data.get('id', 0)
    
    @property
    def contract_days_remaining(self) -> int:
        return self._data.get('contract_days_remaining', 999)
    
    @property
    def latest_booking_date(self) -> Optional[date]:
        date_str = self._data.get('latest_booking_date')
        if date_str:
            if isinstance(date_str, str):
                return datetime.fromisoformat(date_str).date()
            return date_str
        return None
    
    @property
    def total_bookings(self) -> int:
        return self._data.get('total_bookings', 0)
    
    @property
    def total_spent(self) -> float:
        return self._data.get('total_spent', 0.0)
    
    @property
    def avg_monthly_spent(self) -> float:
        return self._data.get('avg_monthly_spent', 0.0)
    
    @property
    def auto_renewal(self) -> bool:
        return self._data.get('auto_renewal', False)
    
    @property
    def rating(self) -> int:
        return self._data.get('rating', 3)
    
    @property
    def profile(self) -> Dict[str, Any]:
        return self._data.get('profile', {})
    
    @property
    def tenant(self) -> Optional[Dict[str, Any]]:
        return self._data.get('tenant')
    
    def to_dict(self) -> Dict[str, Any]:
        return self._data.copy()


class CustomerFeatureExtractor(ICustomerFeatureExtractor):
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
    
    def extract_from_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        customer_data = CustomerData(data)
        return self.extract_customer_features(customer_data.to_dict())
    
    def extract_customer_features(self, customer_data: Dict[str, Any]) -> Dict[str, Any]:
        today = date.today()
        features = {}
        
        defaults = self._config.get('feature_extraction.default_values', {})
        
        contract_days = customer_data.get('contract_days_remaining')
        if contract_days is None:
            try:
                from apps.customers.models import Customer
                class Dummy:
                    @staticmethod
                    def get_contract_days_remaining():
                        return 999
                contract_days = 999
            except Exception:
                contract_days = 999
        features['contract_days_remaining'] = contract_days if contract_days is not None else 999
        
        latest_booking_date = customer_data.get('latest_booking_date')
        if latest_booking_date:
            if isinstance(latest_booking_date, str):
                latest_booking_date = datetime.fromisoformat(latest_booking_date).date()
            days_since = (today - latest_booking_date).days
        else:
            days_since = 999
        features['days_since_last_booking'] = days_since
        
        features['total_bookings'] = customer_data.get('total_bookings', defaults.get('total_bookings', 0))
        features['total_spent'] = float(customer_data.get('total_spent') or defaults.get('total_spent', 0.0))
        features['avg_monthly_spent'] = float(customer_data.get('avg_monthly_spent') or defaults.get('avg_monthly_spent', 0.0))
        
        lifetime_months = customer_data.get('customer_lifetime_months', 0)
        if lifetime_months == 0 and customer_data.get('created_at'):
            try:
                created = customer_data['created_at']
                if isinstance(created, str):
                    created = datetime.fromisoformat(created)
                delta = today - created.date() if hasattr(created, 'date') else today - created
                lifetime_months = delta.days // 30
            except Exception:
                lifetime_months = 0
        features['customer_lifetime_months'] = lifetime_months
        
        bookings_30d = customer_data.get('bookings_30d', 0)
        bookings_90d = customer_data.get('bookings_90d', 0)
        features['bookings_30d'] = bookings_30d
        features['bookings_90d'] = bookings_90d
        
        if bookings_90d > 0:
            features['booking_trend_30d'] = (bookings_30d * 3) / bookings_90d - 1
        else:
            features['booking_trend_30d'] = 0
        
        profile = customer_data.get('profile', {})
        features['cancellation_rate'] = float(profile.get('cancellation_rate') or defaults.get('cancellation_rate', 0.0))
        features['no_show_rate'] = float(profile.get('no_show_rate') or defaults.get('no_show_rate', 0.0))
        features['booking_frequency'] = float(profile.get('booking_frequency_per_month') or defaults.get('booking_frequency', 0.0))
        features['rfm_score'] = profile.get('rfm_score') or defaults.get('rfm_score', 50)
        features['loyalty_score'] = float(profile.get('loyalty_score') or defaults.get('loyalty_score', 0.5))
        
        total_bookings = customer_data.get('total_bookings', 0)
        cancelled_count = customer_data.get('cancelled_bookings_count', 0)
        if total_bookings > 0:
            features['historical_cancellation_rate'] = cancelled_count / total_bookings * 100
        else:
            features['historical_cancellation_rate'] = defaults.get('historical_cancellation_rate', 0.0)
        
        features['auto_renewal'] = 1 if customer_data.get('auto_renewal', False) else 0
        features['customer_rating'] = customer_data.get('rating') or defaults.get('customer_rating', 3)
        
        return self.normalize_features(features)
    
    def normalize_features(self, features: Dict[str, Any]) -> Dict[str, Any]:
        norm_config = self._config.get('feature_extraction.normalization', {})
        weights = self._config.get('feature_extraction.customer_value_weights', {})
        
        avg_monthly_spent_max = norm_config.get('avg_monthly_spend_max', 10000)
        if features.get('avg_monthly_spent', 0) > 0:
            features['avg_monthly_spend_normalized'] = min(1.0, features['avg_monthly_spent'] / avg_monthly_spent_max)
        else:
            features['avg_monthly_spend_normalized'] = 0.5
        
        booking_freq_max = norm_config.get('booking_frequency_max', 4)
        features['interaction_frequency_score'] = min(1.0, features.get('booking_frequency', 0) / booking_freq_max)
        
        rfm_score_max = norm_config.get('rfm_score_max', 100)
        rfm_component = (features.get('rfm_score', 50) or 50) / rfm_score_max * weights.get('rfm_score', 0.4)
        loyalty_component = features.get('loyalty_score', 0.5) * weights.get('loyalty_score', 0.3)
        spend_component = features.get('avg_monthly_spend_normalized', 0.5) * weights.get('spend_score', 0.3)
        
        features['customer_value_score'] = rfm_component + loyalty_component + spend_component
        
        features['historical_discount_rate'] = self._calculate_historical_discount(features)
        
        return features
    
    def _calculate_historical_discount(self, features: Dict[str, Any]) -> float:
        total_spent = features.get('total_spent', 0)
        if total_spent > 10000:
            return 0.10
        elif total_spent > 5000:
            return 0.08
        elif total_spent > 1000:
            return 0.05
        return 0.03


class BookingHistoryExtractor:
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
    
    def extract_booking_stats(self, customer_data: Dict[str, Any], today: date = None) -> Dict[str, Any]:
        today = today or date.today()
        
        bookings = customer_data.get('bookings', [])
        stats = {
            'total_bookings': len(bookings),
            'confirmed_bookings': 0,
            'cancelled_bookings': 0,
            'completed_bookings': 0,
        }
        
        total_amount = 0
        latest_date = None
        
        for booking in bookings:
            status = booking.get('status', '')
            if status in ['confirmed', 'checked_in', 'completed']:
                stats['confirmed_bookings'] += 1
                total_amount += booking.get('total_amount', 0)
                
                booking_date = booking.get('start_time')
                if booking_date:
                    if isinstance(booking_date, str):
                        try:
                            booking_date = datetime.fromisoformat(booking_date).date()
                        except Exception:
                            continue
                    if latest_date is None or booking_date > latest_date:
                        latest_date = booking_date
            
            if status == 'cancelled':
                stats['cancelled_bookings'] += 1
            if status == 'completed':
                stats['completed_bookings'] += 1
        
        stats['total_spent'] = total_amount
        stats['latest_booking_date'] = latest_date
        
        if stats['total_bookings'] > 0:
            stats['cancellation_rate'] = stats['cancelled_bookings'] / stats['total_bookings'] * 100
        else:
            stats['cancellation_rate'] = 0
        
        return stats


global_feature_extractor = CustomerFeatureExtractor()


def get_feature_extractor() -> ICustomerFeatureExtractor:
    return global_feature_extractor
