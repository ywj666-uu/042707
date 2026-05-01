import os
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from decimal import Decimal

from celery import shared_task
from celery.utils.log import get_task_logger
from django.db.models import Avg, Sum, Count, Q, F
from django.utils import timezone

from .services.report_service import ReportService, report_service
from .services.utilization_predictor import utilization_predictor
from .services.dynamic_pricing import neural_pricing_engine
from .services.model_repository import model_repository, ModelType

logger = get_task_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def update_utilization_models(self, space_ids: List[int] = None, days_back: int = 30):
    from apps.spaces.models import Space
    
    try:
        logger.info(f"Starting optimized utilization model update for spaces: {space_ids}")
        
        training_data, space_summaries = ReportService.get_training_data_for_utilization(
            space_ids=space_ids,
            days_back=days_back
        )
        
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
            'spaces_processed': len(space_summaries),
            'space_summaries': space_summaries,
            'training_samples': len(training_data)
        }
        
    except Exception as exc:
        logger.error(f"Error updating utilization models: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3)
def generate_daily_reports(self, report_type: str = 'all'):
    from apps.ai_engine.services.utilization_predictor import utilization_predictor
    from apps.ai_engine.services.dynamic_pricing import neural_pricing_engine
    
    logger.info(f"Generating optimized daily reports: {report_type}")
    
    today = timezone.now().date()
    yesterday = today - timedelta(days=1)
    
    reports = {}
    
    if report_type in ['all', 'utilization']:
        reports['utilization'] = ReportService.get_utilization_report(yesterday)
    
    if report_type in ['all', 'revenue']:
        reports['revenue'] = ReportService.get_revenue_report(yesterday)
    
    if report_type in ['all', 'customer']:
        reports['customer'] = ReportService.get_customer_report(yesterday)
    
    if report_type in ['all', 'prediction']:
        reports['prediction'] = {
            'date': yesterday.isoformat(),
            'utilization_model_trained': utilization_predictor._is_trained,
            'pricing_model_trained': neural_pricing_engine._is_trained,
            'device': str(utilization_predictor._device)
        }
    
    logger.info(f"Reports generated: {list(reports.keys())}")
    
    return {
        'status': 'success',
        'report_date': yesterday.isoformat(),
        'reports': reports
    }


@shared_task(bind=True, max_retries=3)
def retrain_pricing_models(self, space_ids: List[int] = None, days_back: int = 90):
    try:
        logger.info(f"Starting optimized pricing model retraining for spaces: {space_ids}")
        
        training_data, processed_space_ids = ReportService.get_training_data_for_pricing(
            space_ids=space_ids,
            days_back=days_back
        )
        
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
            'spaces_processed': len(processed_space_ids),
            'processed_space_ids': processed_space_ids,
            'training_samples': len(training_data)
        }
        
    except Exception as exc:
        logger.error(f"Error retraining pricing models: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True)
def check_model_degradation(self):
    logger.info("Checking model degradation (optimized)")
    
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
    from apps.spaces.models import Space
    
    logger.info(f"Predicting batch utilization for {len(space_ids)} spaces")
    
    predictions = []
    
    for space_id in space_ids:
        try:
            space = Space.objects.select_related('site').get(id=space_id)
            
            forecast = utilization_predictor.predict(
                space_id=space_id,
                features={
                    'start_date': timezone.now(),
                    'historical_data': {
                        'avg_utilization_7d': 0.5,
                        'avg_utilization_30d': 0.5
                    }
                },
                horizon=days_ahead,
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
    from apps.spaces.models import Space
    
    logger.info(f"Optimizing batch pricing for {len(space_ids)} spaces")
    
    constraints = constraints or {}
    recommendations = []
    
    spaces = Space.objects.filter(id__in=space_ids).select_related('site')
    
    for space in spaces:
        try:
            base_rate = float(space.hourly_rate) if space.hourly_rate else 100.0
            
            recommendation = neural_pricing_engine.recommend_price(
                space_id=space.id,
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
                'space_id': space.id,
                'space_name': space.name,
                'base_rate': base_rate,
                'recommended_rate': recommendation.recommended_rate,
                'discount_percentage': recommendation.discount_percentage,
                'strategy': recommendation.strategy,
                'reasoning': recommendation.reasoning,
                'confidence': recommendation.confidence
            })
            
        except Exception as e:
            logger.error(f"Error optimizing pricing for space {space.id}: {e}")
            recommendations.append({
                'space_id': space.id,
                'error': str(e)
            })
    
    return {
        'status': 'success',
        'recommendations': recommendations
    }


@shared_task(bind=True)
def train_and_evolve_models(self, model_types: List[str] = None):
    logger.info(f"Starting optimized model evolution for types: {model_types}")
    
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
