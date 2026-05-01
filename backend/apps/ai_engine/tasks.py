import os
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from decimal import Decimal

from celery import shared_task
from celery.utils.log import get_task_logger
from django.db.models import Avg, Count, Sum, Q, F
from django.utils import timezone

logger = get_task_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def update_utilization_models(self, space_ids: List[int] = None, days_back: int = 30):
    """更新利用率预测模型"""
    from apps.bookings.models import Booking
    from apps.spaces.models import Space
    from .services.utilization_predictor import LSTMUtilizationPredictor, utilization_predictor
    from .services.model_repository import model_repository, ModelType
    
    try:
        logger.info(f"Starting utilization model update for spaces: {space_ids}")
        
        end_date = timezone.now()
        start_date = end_date - timedelta(days=days_back)
        
        if space_ids:
            spaces = Space.objects.filter(id__in=space_ids, is_active=True)
        else:
            spaces = Space.objects.filter(is_active=True)
        
        training_data = []
        
        for space in spaces:
            bookings = Booking.objects.filter(
                space=space,
                status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED],
                start_time__gte=start_date,
                end_time__lte=end_date
            ).order_by('start_time')
            
            daily_utilization = {}
            for booking in bookings:
                date_key = booking.start_time.date().isoformat()
                if date_key not in daily_utilization:
                    daily_utilization[date_key] = {
                        'date': date_key,
                        'bookings': 0,
                        'total_hours': 0.0,
                        'actual_checkins': 0,
                        'cancellations': 0
                    }
                
                daily_utilization[date_key]['bookings'] += 1
                duration = (booking.end_time - booking.start_time).total_seconds() / 3600
                daily_utilization[date_key]['total_hours'] += duration
                
                if booking.status == Booking.STATUS_CHECKED_IN:
                    daily_utilization[date_key]['actual_checkins'] += 1
                if booking.status == Booking.STATUS_CANCELLED:
                    daily_utilization[date_key]['cancellations'] += 1
            
            for date_key, day_data in daily_utilization.items():
                try:
                    date_obj = datetime.fromisoformat(date_key).date()
                except:
                    continue
                
                avg_7d_utilization = _calculate_historical_utilization(
                    space, date_obj, 7, Booking
                )
                avg_30d_utilization = _calculate_historical_utilization(
                    space, date_obj, 30, Booking
                )
                
                capacity_utilization = min(1.0, day_data['total_hours'] / 24.0)
                utilization_rate = day_data['bookings'] / max(1.0, capacity_utilization * 10)
                
                training_sample = {
                    'space_id': space.id,
                    'date': date_key,
                    'utilization_rate': min(1.0, utilization_rate),
                    'features': {
                        'day_of_week': date_obj.weekday(),
                        'is_weekend': date_obj.weekday() >= 5,
                        'is_month_end': date_obj.day >= 25,
                        'is_month_start': date_obj.day <= 5,
                        'avg_utilization_7d': avg_7d_utilization,
                        'avg_utilization_30d': avg_30d_utilization,
                        'capacity_utilization': capacity_utilization
                    },
                    'was_booked': 1.0 if day_data['bookings'] > 0 else 0.0,
                    'revenue': float(day_data.get('total_revenue', 0))
                }
                
                training_data.append(training_sample)
        
        if len(training_data) < 10:
            logger.warning(f"Insufficient training data: {len(training_data)} samples")
            return {
                'status': 'insufficient_data',
                'samples': len(training_data),
                'message': 'Need at least 10 samples for training'
            }
        
        logger.info(f"Training model with {len(training_data)} samples")
        
        training_result = utilization_predictor.train(
            training_data=training_data,
            epochs=100,
            batch_size=32,
            learning_rate=0.001
        )
        
        try:
            model_id, metadata = model_repository.save_model(
                model=utilization_predictor._model,
                model_name=f'utilization_predictor_{timezone.now().strftime("%Y%m%d")}',
                model_type=ModelType.UTILIZATION_PREDICTOR,
                description=f'Utilization prediction model trained on {timezone.now().strftime("%Y-%m-%d")}',
                metrics=training_result,
                hyperparameters={
                    'hidden_size': 64,
                    'num_layers': 2,
                    'dropout': 0.2,
                    'sequence_length': 14
                },
                training_samples=len(training_data),
                tags=['utilization', 'prediction', 'lstm']
            )
            
            logger.info(f"Model saved with ID: {model_id}")
            
        except Exception as e:
            logger.error(f"Failed to save model: {e}")
        
        return {
            'status': 'success',
            'task_id': update_utilization_models.request.id,
            'training_result': training_result,
            'spaces_processed': spaces.count(),
            'training_samples': len(training_data)
        }
        
    except Exception as exc:
        logger.error(f"Error updating utilization models: {exc}")
        raise self.retry(exc=exc)


def _calculate_historical_utilization(space, target_date, days_back, Booking):
    from django.db.models import Count, Sum
    from datetime import timedelta
    
    end_date = target_date
    start_date = end_date - timedelta(days=days_back)
    
    bookings = Booking.objects.filter(
        space=space,
        status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED],
        start_time__date__gte=start_date,
        start_time__date__lt=end_date
    )
    
    if not bookings.exists():
        return 0.5
    
    total_hours = sum(
        (b.end_time - b.start_time).total_seconds() / 3600 
        for b in bookings
    )
    
    max_hours = days_back * 24.0
    return min(1.0, total_hours / max_hours)


@shared_task(bind=True, max_retries=3)
def generate_daily_reports(self, report_type: str = 'all'):
    """生成每日报表分析"""
    from apps.bookings.models import Booking
    from apps.spaces.models import Space
    from apps.customers.models import Customer
    from apps.billing.models import Invoice, Payment
    
    logger.info(f"Generating daily reports: {report_type}")
    
    today = timezone.now().date()
    yesterday = today - timedelta(days=1)
    
    reports = {}
    
    if report_type in ['all', 'utilization']:
        reports['utilization'] = _generate_utilization_report(Space, Booking, yesterday)
    
    if report_type in ['all', 'revenue']:
        reports['revenue'] = _generate_revenue_report(Invoice, Payment, yesterday)
    
    if report_type in ['all', 'customer']:
        reports['customer'] = _generate_customer_report(Customer, Booking, yesterday)
    
    if report_type in ['all', 'prediction']:
        reports['prediction'] = _generate_prediction_report(yesterday)
    
    logger.info(f"Reports generated: {list(reports.keys())}")
    
    return {
        'status': 'success',
        'report_date': yesterday.isoformat(),
        'reports': reports
    }


def _generate_utilization_report(Space, Booking, date):
    total_spaces = Space.objects.filter(is_active=True).count()
    
    bookings = Booking.objects.filter(
        start_time__date=date,
        status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED]
    )
    
    total_bookings = bookings.count()
    total_hours = sum(
        (b.end_time - b.start_time).total_seconds() / 3600 
        for b in bookings
    )
    
    space_utilization = {}
    for space in Space.objects.filter(is_active=True):
        space_bookings = bookings.filter(space=space)
        space_hours = sum(
            (b.end_time - b.start_time).total_seconds() / 3600 
            for b in space_bookings
        )
        space_utilization[space.id] = {
            'space_name': space.name,
            'space_type': space.space_type,
            'bookings': space_bookings.count(),
            'hours_booked': round(space_hours, 2),
            'utilization_rate': round(min(100.0, space_hours / 24.0 * 100), 2)
        }
    
    avg_utilization = sum(
        s['utilization_rate'] for s in space_utilization.values()
    ) / len(space_utilization) if space_utilization else 0
    
    return {
        'date': date.isoformat(),
        'total_spaces': total_spaces,
        'total_bookings': total_bookings,
        'total_hours_booked': round(total_hours, 2),
        'average_utilization_rate': round(avg_utilization, 2),
        'space_details': list(space_utilization.values())
    }


def _generate_revenue_report(Invoice, Payment, date):
    invoices = Invoice.objects.filter(created_at__date=date)
    payments = Payment.objects.filter(payment_date__date=date)
    
    total_invoiced = sum(float(i.total_amount) for i in invoices)
    total_paid = sum(float(p.amount) for p in payments)
    overdue_invoices = Invoice.objects.filter(
        status='overdue'
    ).count()
    
    return {
        'date': date.isoformat(),
        'total_invoiced': round(total_invoiced, 2),
        'total_paid': round(total_paid, 2),
        'invoices_count': invoices.count(),
        'payments_count': payments.count(),
        'overdue_invoices': overdue_invoices
    }


def _generate_customer_report(Customer, Booking, date):
    new_customers = Customer.objects.filter(created_at__date=date).count()
    active_customers = Customer.objects.filter(
        bookings__start_time__date=date,
        bookings__status__in=[
            Booking.STATUS_CONFIRMED, 
            Booking.STATUS_CHECKED_IN, 
            Booking.STATUS_COMPLETED
        ]
    ).distinct().count()
    
    churn_at_risk = Customer.objects.filter(
        profile__cancellation_rate__gt=0.3
    ).count() if hasattr(Customer, 'profile') else 0
    
    return {
        'date': date.isoformat(),
        'new_customers': new_customers,
        'active_customers': active_customers,
        'churn_at_risk': churn_at_risk
    }


def _generate_prediction_report(date):
    from .services.utilization_predictor import utilization_predictor
    from .services.dynamic_pricing import neural_pricing_engine
    
    return {
        'date': date.isoformat(),
        'utilization_model_trained': utilization_predictor._is_trained,
        'pricing_model_trained': neural_pricing_engine._is_trained,
        'device': str(utilization_predictor._device)
    }


@shared_task(bind=True, max_retries=3)
def retrain_pricing_models(self, space_ids: List[int] = None, days_back: int = 90):
    """重新训练定价模型"""
    from apps.bookings.models import Booking
    from apps.spaces.models import Space
    from .services.dynamic_pricing import neural_pricing_engine
    from .services.model_repository import model_repository, ModelType
    
    try:
        logger.info(f"Starting pricing model retraining for spaces: {space_ids}")
        
        end_date = timezone.now()
        start_date = end_date - timedelta(days=days_back)
        
        if space_ids:
            spaces = Space.objects.filter(id__in=space_ids, is_active=True)
        else:
            spaces = Space.objects.filter(is_active=True)
        
        training_data = []
        
        for space in spaces:
            bookings = Booking.objects.filter(
                space=space,
                status__in=[
                    Booking.STATUS_CONFIRMED, 
                    Booking.STATUS_CHECKED_IN, 
                    Booking.STATUS_COMPLETED
                ],
                start_time__gte=start_date,
                end_time__lte=end_date
            ).order_by('start_time')
            
            for booking in bookings:
                booking_date = booking.start_time.date()
                day_of_week = booking_date.weekday()
                is_weekend = day_of_week >= 5
                is_peak_hour = 9 <= booking.start_time.hour < 18
                
                actual_price = float(booking.total_amount)
                base_rate = float(booking.hourly_rate or space.hourly_rate or 100.0)
                
                duration_hours = (booking.end_time - booking.start_time).total_seconds() / 3600
                
                training_sample = {
                    'space_id': space.id,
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
        
        if len(training_data) < 10:
            logger.warning(f"Insufficient training data: {len(training_data)} samples")
            return {
                'status': 'insufficient_data',
                'samples': len(training_data)
            }
        
        logger.info(f"Training pricing model with {len(training_data)} samples")
        
        training_result = neural_pricing_engine.train(
            training_data=training_data,
            epochs=100,
            batch_size=32,
            learning_rate=0.001
        )
        
        try:
            model_id, metadata = model_repository.save_model(
                model=neural_pricing_engine._model,
                model_name=f'pricing_engine_{timezone.now().strftime("%Y%m%d")}',
                model_type=ModelType.PRICING_ENGINE,
                description=f'Pricing engine trained on {timezone.now().strftime("%Y-%m-%d")}',
                metrics=training_result,
                hyperparameters={
                    'hidden_size': 128,
                    'num_layers': 3,
                    'dropout': 0.2
                },
                training_samples=len(training_data),
                tags=['pricing', 'dynamic', 'neural']
            )
            
            logger.info(f"Pricing model saved with ID: {model_id}")
            
        except Exception as e:
            logger.error(f"Failed to save pricing model: {e}")
        
        return {
            'status': 'success',
            'training_result': training_result,
            'spaces_processed': spaces.count(),
            'training_samples': len(training_data)
        }
        
    except Exception as exc:
        logger.error(f"Error retraining pricing models: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True)
def check_model_degradation(self):
    """检查模型退化情况"""
    from .services.utilization_predictor import utilization_predictor
    from .services.dynamic_pricing import neural_pricing_engine
    from .services.model_repository import model_repository
    
    logger.info("Checking model degradation")
    
    stats = model_repository.get_statistics()
    
    degradation_check = {
        'checked_at': timezone.now().isoformat(),
        'total_models': stats['total_models'],
        'models_by_type': stats['by_type'],
        'models_by_status': stats['by_status'],
        'warnings': []
    }
    
    if utilization_predictor._is_trained and len(utilization_predictor._training_history) > 0:
        recent_losses = utilization_predictor._training_history.get('train_loss', [])[-10:]
        if len(recent_losses) > 5:
            avg_loss = sum(recent_losses) / len(recent_losses)
            if avg_loss > 0.3:
                degradation_check['warnings'].append({
                    'model': 'utilization_predictor',
                    'issue': 'high_loss',
                    'avg_loss': avg_loss
                })
    
    if neural_pricing_engine._is_trained and len(neural_pricing_engine._training_history) > 0:
        recent_losses = neural_pricing_engine._training_history.get('train_loss', [])[-10:]
        if len(recent_losses) > 5:
            avg_loss = sum(recent_losses) / len(recent_losses)
            if avg_loss > 0.3:
                degradation_check['warnings'].append({
                    'model': 'pricing_engine',
                    'issue': 'high_loss',
                    'avg_loss': avg_loss
                })
    
    if degradation_check['warnings']:
        logger.warning(f"Model degradation detected: {degradation_check['warnings']}")
        
        retrain_pricing_models.apply_async(countdown=300)
        update_utilization_models.apply_async(countdown=300)
    
    return degradation_check


@shared_task(bind=True)
def predict_space_utilization_batch(self, space_ids: List[int], days_ahead: int = 7):
    """批量预测工位利用率"""
    from apps.spaces.models import Space
    from .services.utilization_predictor import utilization_predictor, ForecastHorizon
    
    predictions = []
    
    for space_id in space_ids:
        try:
            space = Space.objects.get(id=space_id)
            
            forecast = utilization_predictor.predict(
                space_id=space_id,
                features={
                    'start_date': timezone.now(),
                    'historical_data': {
                        'avg_utilization_7d': 0.5,
                        'avg_utilization_30d': 0.5
                    }
                },
                horizon=ForecastHorizon.DAILY,
                days_ahead=days_ahead
            )
            
            predictions.append({
                'space_id': space_id,
                'space_name': space.name,
                'predictions': [
                    {
                        'date': f.forecast_date,
                        'utilization_rate': f.utilization_rate,
                        'confidence': f.confidence,
                        'trend': f.trend
                    }
                    for f in forecast
                ]
            })
            
        except Exception as e:
            logger.error(f"Error predicting space {space_id}: {e}")
            predictions.append({
                'space_id': space_id,
                'error': str(e)
            })
    
    return {
        'status': 'success',
        'predictions': predictions
    }


@shared_task(bind=True)
def optimize_pricing_batch(self, space_ids: List[int], constraints: Dict = None):
    """批量优化定价"""
    from apps.spaces.models import Space
    from .services.dynamic_pricing import neural_pricing_engine
    
    constraints = constraints or {}
    recommendations = []
    
    for space_id in space_ids:
        try:
            space = Space.objects.get(id=space_id)
            
            base_rate = float(space.hourly_rate or 100.0)
            
            recommendation = neural_pricing_engine.recommend_price(
                space_id=space_id,
                features={
                    'utilization_forecast': 0.5,
                    'day_of_week': timezone.now().weekday(),
                    'is_weekend': timezone.now().weekday() >= 5,
                    'is_peak_hour': False,
                    'days_in_advance': 7
                },
                base_rate=base_rate,
                booking_type='hourly'
            )
            
            recommendations.append({
                'space_id': space_id,
                'space_name': space.name,
                'base_rate': base_rate,
                'recommended_rate': recommendation.recommended_rate,
                'discount_percentage': recommendation.discount_percentage,
                'strategy': recommendation.strategy,
                'reasoning': recommendation.reasoning,
                'confidence': recommendation.confidence
            })
            
        except Exception as e:
            logger.error(f"Error optimizing pricing for space {space_id}: {e}")
            recommendations.append({
                'space_id': space_id,
                'error': str(e)
            })
    
    return {
        'status': 'success',
        'recommendations': recommendations
    }


@shared_task(bind=True)
def train_and_evolve_models(self, model_types: List[str] = None):
    """训练并进化模型（自我进化机制）"""
    from .services.model_repository import model_repository, ModelType
    from .services.utilization_predictor import utilization_predictor
    from .services.dynamic_pricing import neural_pricing_engine
    
    logger.info(f"Starting model evolution for types: {model_types}")
    
    results = {}
    
    if model_types is None or 'utilization' in model_types:
        update_result = update_utilization_models.apply()
        results['utilization'] = update_result.result if update_result.successful() else None
    
    if model_types is None or 'pricing' in model_types:
        pricing_result = retrain_pricing_models.apply()
        results['pricing'] = pricing_result.result if pricing_result.successful() else None
    
    latest_utilization = model_repository.get_latest_version('utilization_predictor')
    latest_pricing = model_repository.get_latest_version('pricing_engine')
    
    evolution_report = {
        'timestamp': timezone.now().isoformat(),
        'results': results,
        'latest_models': {
            'utilization': {
                'model_id': latest_utilization.model_id if latest_utilization else None,
                'version': latest_utilization.version if latest_utilization else None,
                'metrics': latest_utilization.metrics if latest_utilization else None
            } if latest_utilization else None,
            'pricing': {
                'model_id': latest_pricing.model_id if latest_pricing else None,
                'version': latest_pricing.version if latest_pricing else None,
                'metrics': latest_pricing.metrics if latest_pricing else None
            } if latest_pricing else None
        }
    }
    
    logger.info(f"Model evolution complete: {evolution_report}")
    
    return evolution_report
