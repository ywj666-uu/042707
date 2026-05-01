import os
import json
import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from pathlib import Path
import logging

from .predictive_interfaces import (
    IDynamicPricingEngine, PricingRecommendation
)
from .config import IConfiguration, get_config
from .utilization_predictor import LSTMUtilizationPredictor, utilization_predictor

logger = logging.getLogger(__name__)


class PricingNetwork(nn.Module):
    def __init__(
        self,
        input_size: int,
        hidden_size: int = 128,
        num_layers: int = 3,
        dropout: float = 0.2
    ):
        super(PricingNetwork, self).__init__()
        
        layers = []
        prev_size = input_size
        
        for i in range(num_layers):
            layers.extend([
                nn.Linear(prev_size, hidden_size),
                nn.BatchNorm1d(hidden_size),
                nn.ReLU(),
                nn.Dropout(dropout)
            ])
            prev_size = hidden_size
        
        self.feature_extractor = nn.Sequential(*layers)
        
        self.price_head = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Linear(hidden_size // 2, 1),
            nn.Sigmoid()
        )
        
        self.occupancy_head = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Linear(hidden_size // 2, 1),
            nn.Sigmoid()
        )
        
        self.revenue_head = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Linear(hidden_size // 2, 1)
        )
    
    def forward(self, x):
        features = self.feature_extractor(x)
        
        price_factor = self.price_head(features)
        occupancy_prob = self.occupancy_head(features)
        expected_revenue = self.revenue_head(features)
        
        return {
            'price_factor': price_factor,
            'occupancy_prob': occupancy_prob,
            'expected_revenue': expected_revenue,
            'features': features
        }


class PricingFeatureExtractor:
    FEATURE_NAMES = [
        'utilization_forecast',
        'day_of_week',
        'is_weekend',
        'is_peak_hour',
        'days_in_advance',
        'customer_value_score',
        'customer_loyalty_score',
        'competitor_price_ratio',
        'space_capacity_utilization',
        'historical_discount_success_rate',
        'is_booking_type_hourly',
        'is_booking_type_daily',
        'is_booking_type_monthly',
        'is_month_end',
        'is_holiday',
        'utilization_trend_up',
        'utilization_trend_down',
        'average_utilization_7d',
        'average_utilization_30d',
        'base_price_normalized'
    ]
    
    @classmethod
    def get_feature_count(cls) -> int:
        return len(cls.FEATURE_NAMES)
    
    def extract_features(
        self,
        space_id: int,
        features: Dict[str, Any],
        base_rate: float,
        booking_type: str
    ) -> np.ndarray:
        feature_list = []
        
        feature_list.append(features.get('utilization_forecast', 0.5))
        
        day_of_week = features.get('day_of_week', 0)
        feature_list.append(day_of_week / 6.0)
        
        is_weekend = 1.0 if features.get('is_weekend', False) else 0.0
        feature_list.append(is_weekend)
        
        is_peak_hour = 1.0 if features.get('is_peak_hour', False) else 0.0
        feature_list.append(is_peak_hour)
        
        days_in_advance = features.get('days_in_advance', 7)
        feature_list.append(min(days_in_advance / 30.0, 1.0))
        
        customer_value = features.get('customer_value_score', 0.5)
        feature_list.append(customer_value)
        
        loyalty_score = features.get('loyalty_score', 0.5)
        feature_list.append(loyalty_score)
        
        competitor_ratio = features.get('competitor_price_ratio', 1.0)
        feature_list.append(max(0.0, min(2.0, competitor_ratio)) / 2.0)
        
        capacity_util = features.get('capacity_utilization', 0.5)
        feature_list.append(capacity_util)
        
        discount_success = features.get('discount_success_rate', 0.3)
        feature_list.append(discount_success)
        
        booking_types = {
            'hourly': [1.0, 0.0, 0.0],
            'daily': [0.0, 1.0, 0.0],
            'monthly': [0.0, 0.0, 1.0]
        }
        feature_list.extend(booking_types.get(booking_type, [0.0, 0.0, 0.0]))
        
        is_month_end = 1.0 if features.get('is_month_end', False) else 0.0
        feature_list.append(is_month_end)
        
        is_holiday = 1.0 if features.get('is_holiday', False) else 0.0
        feature_list.append(is_holiday)
        
        trend = features.get('utilization_trend', 'stable')
        trend_up = 1.0 if trend == 'increasing' else 0.0
        trend_down = 1.0 if trend == 'decreasing' else 0.0
        feature_list.append(trend_up)
        feature_list.append(trend_down)
        
        avg_7d = features.get('avg_utilization_7d', 0.5)
        avg_30d = features.get('avg_utilization_30d', 0.5)
        feature_list.append(avg_7d)
        feature_list.append(avg_30d)
        
        max_price = features.get('max_price', base_rate * 2.0)
        base_price_normalized = base_rate / max_price if max_price > 0 else 0.5
        feature_list.append(base_price_normalized)
        
        return np.array(feature_list, dtype=np.float32)


class NeuralPricingEngine(IDynamicPricingEngine):
    PRICING_STRATEGIES = {
        'dynamic': '基于供需动态定价',
        'surge': '高峰溢价',
        'loyalty': '忠诚客户优惠',
        'volume': '批量折扣',
        'premium': '高端定价'
    }
    
    def __init__(
        self,
        config: IConfiguration = None,
        utilization_predictor: LSTMUtilizationPredictor = None,
        input_size: int = None,
        hidden_size: int = 128,
        num_layers: int = 3,
        dropout: float = 0.2
    ):
        self._config = config or get_config()
        self._utilization_predictor = utilization_predictor or globals()['utilization_predictor']
        self._input_size = input_size or PricingFeatureExtractor.get_feature_count()
        self._hidden_size = hidden_size
        self._num_layers = num_layers
        self._dropout = dropout
        
        self._model = PricingNetwork(
            input_size=self._input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout
        )
        
        self._feature_extractor = PricingFeatureExtractor()
        self._training_history = []
        self._is_trained = False
        self._device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self._model.to(self._device)
        
        self._default_rules = self._load_default_rules()
        
        logger.info(f"Initialized Neural Pricing Engine on {self._device}")
    
    def _load_default_rules(self) -> Dict[str, Any]:
        default_rules = {
            'surge_multipliers': {
                'high_utilization': 1.3,
                'peak_hour': 1.2,
                'weekend': 1.1,
                'last_minute': 0.85,
                'low_utilization': 0.8
            },
            'loyalty_discounts': {
                'bronze': 0.0,
                'silver': 0.05,
                'gold': 0.10,
                'platinum': 0.15
            },
            'volume_discounts': {
                1: 0.0,
                4: 0.05,
                8: 0.10,
                12: 0.15
            },
            'utilization_thresholds': {
                'very_high': 0.9,
                'high': 0.75,
                'medium': 0.5,
                'low': 0.25
            }
        }
        
        config_rules = self._config.get('dynamic_pricing', {})
        default_rules.update(config_rules)
        
        return default_rules
    
    def _get_default_rules(self) -> Dict[str, Any]:
        return self._default_rules
    
    def recommend_price(
        self,
        space_id: int,
        features: Dict[str, Any],
        base_rate: float,
        booking_type: str = 'hourly'
    ) -> PricingRecommendation:
        self._model.eval()
        
        feature_array = self._feature_extractor.extract_features(
            space_id, features, base_rate, booking_type
        )
        
        with torch.no_grad():
            feature_tensor = torch.tensor(feature_array, dtype=torch.float32).unsqueeze(0).to(self._device)
            outputs = self._model(feature_tensor)
            
            price_factor = float(outputs['price_factor'][0, 0].cpu().numpy())
            occupancy_prob = float(outputs['occupancy_prob'][0, 0].cpu().numpy())
        
        price_factor = max(0.5, min(1.5, price_factor))
        
        rule_based_adjustment = self._calculate_rule_based_adjustment(
            features, base_rate, booking_type
        )
        
        final_factor = price_factor * 0.6 + rule_based_adjustment * 0.4
        final_factor = max(0.5, min(1.5, final_factor))
        
        recommended_rate = base_rate * final_factor
        discount_percentage = max(0.0, (1 - final_factor) * 100) if final_factor < 1.0 else 0.0
        
        expected_occupancy = occupancy_prob * (1.0 + (1.0 - final_factor) * 0.5)
        expected_occupancy = max(0.0, min(1.0, expected_occupancy))
        
        expected_revenue = recommended_rate * expected_occupancy
        
        strategy, reasoning = self._determine_strategy(
            features, final_factor, expected_occupancy
        )
        
        confidence = self._calculate_confidence(features, final_factor)
        
        return PricingRecommendation(
            space_id=space_id,
            base_rate=float(base_rate),
            recommended_rate=round(recommended_rate, 2),
            discount_percentage=round(discount_percentage, 2),
            expected_occupancy=round(expected_occupancy * 100, 2),
            expected_revenue=round(expected_revenue, 2),
            confidence=round(confidence, 4),
            strategy=strategy,
            reasoning=reasoning
        )
    
    def _calculate_rule_based_adjustment(
        self,
        features: Dict[str, Any],
        base_rate: float,
        booking_type: str
    ) -> float:
        adjustment = 1.0
        
        utilization = features.get('utilization_forecast', 0.5)
        thresholds = self._default_rules['utilization_thresholds']
        
        if utilization >= thresholds['very_high']:
            adjustment *= self._default_rules['surge_multipliers']['high_utilization']
        elif utilization <= thresholds['low']:
            adjustment *= self._default_rules['surge_multipliers']['low_utilization']
        
        if features.get('is_peak_hour', False):
            adjustment *= self._default_rules['surge_multipliers']['peak_hour']
        
        if features.get('is_weekend', False):
            adjustment *= self._default_rules['surge_multipliers']['weekend']
        
        days_in_advance = features.get('days_in_advance', 7)
        if days_in_advance <= 1:
            adjustment *= self._default_rules['surge_multipliers']['last_minute']
        
        loyalty_tier = features.get('loyalty_tier', 'bronze')
        loyalty_discount = self._default_rules['loyalty_discounts'].get(loyalty_tier, 0.0)
        adjustment *= (1.0 - loyalty_discount)
        
        booking_count = features.get('booking_count', 1)
        volume_discount = 0.0
        for threshold, discount in sorted(self._default_rules['volume_discounts'].items(), reverse=True):
            if booking_count >= threshold:
                volume_discount = discount
                break
        adjustment *= (1.0 - volume_discount)
        
        return adjustment
    
    def _determine_strategy(
        self,
        features: Dict[str, Any],
        price_factor: float,
        expected_occupancy: float
    ) -> Tuple[str, str]:
        utilization = features.get('utilization_forecast', 0.5)
        
        if price_factor > 1.1 and utilization > 0.8:
            strategy = 'surge'
            reasoning = f"供需紧张（{int(utilization * 100)}%），采用高峰溢价策略"
        elif price_factor < 0.9 and utilization < 0.4:
            strategy = 'volume'
            reasoning = f"利用率较低（{int(utilization * 100)}%），采用促销策略"
        elif features.get('loyalty_tier') in ['gold', 'platinum']:
            strategy = 'loyalty'
            reasoning = f"{features['loyalty_tier'].title()}会员，应用忠诚折扣"
        elif features.get('booking_count', 1) >= 4:
            strategy = 'volume'
            reasoning = f"预订{features['booking_count']}个时段，应用批量折扣"
        else:
            strategy = 'dynamic'
            reasoning = f"基于动态供需模型的智能定价"
        
        return strategy, reasoning
    
    def _calculate_confidence(
        self,
        features: Dict[str, Any],
        price_factor: float
    ) -> float:
        confidence = 0.6
        
        if self._is_trained:
            confidence += 0.15
        
        historical_data = features.get('historical_data', {})
        if historical_data.get('avg_utilization_7d'):
            confidence += 0.05
        
        if features.get('competitor_price_ratio'):
            confidence += 0.05
        
        if 0.8 <= price_factor <= 1.2:
            confidence += 0.05
        else:
            confidence -= 0.05
        
        return max(0.5, min(0.95, confidence))
    
    def optimize(
        self,
        space_id: int,
        features: Dict[str, Any],
        constraints: Dict[str, Any]
    ) -> List[PricingRecommendation]:
        recommendations = []
        
        min_discount = constraints.get('min_discount', 0.0)
        max_discount = constraints.get('max_discount', 0.5)
        base_rate = constraints.get('base_rate', 100.0)
        
        discount_steps = constraints.get('discount_steps', 5)
        
        for i in range(discount_steps):
            discount = min_discount + (max_discount - min_discount) * i / (discount_steps - 1)
            
            test_features = features.copy()
            test_features['forced_discount'] = discount
            
            recommendation = self.recommend_price(
                space_id=space_id,
                features=test_features,
                base_rate=base_rate,
                booking_type=constraints.get('booking_type', 'hourly')
            )
            
            adjusted_discount = max(discount * 0.3 + recommendation.discount_percentage * 0.7, 0.0)
            recommendation.discount_percentage = round(adjusted_discount, 2)
            recommendation.recommended_rate = round(base_rate * (1 - adjusted_discount / 100), 2)
            
            recommendations.append(recommendation)
        
        recommendations.sort(key=lambda x: x.expected_revenue, reverse=True)
        
        return recommendations
    
    def train(
        self,
        training_data: List[Dict[str, Any]],
        epochs: int = 100,
        batch_size: int = 32,
        learning_rate: float = 0.001,
        **kwargs
    ) -> Dict[str, Any]:
        if not training_data:
            raise ValueError("Training data cannot be empty")
        
        logger.info(f"Starting pricing model training with {len(training_data)} samples")
        
        X, y_price, y_occupancy, y_revenue = self._prepare_training_data(training_data)
        
        X_tensor = torch.tensor(X, dtype=torch.float32).to(self._device)
        y_price_tensor = torch.tensor(y_price, dtype=torch.float32).to(self._device)
        y_occupancy_tensor = torch.tensor(y_occupancy, dtype=torch.float32).to(self._device)
        y_revenue_tensor = torch.tensor(y_revenue, dtype=torch.float32).to(self._device)
        
        dataset = torch.utils.data.TensorDataset(
            X_tensor, y_price_tensor, y_occupancy_tensor, y_revenue_tensor
        )
        dataloader = torch.utils.data.DataLoader(dataset, batch_size=batch_size, shuffle=True)
        
        optimizer = optim.Adam(self._model.parameters(), lr=learning_rate)
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', patience=10)
        
        price_criterion = nn.MSELoss()
        occupancy_criterion = nn.BCELoss()
        revenue_criterion = nn.MSELoss()
        
        history = {'train_loss': []}
        
        for epoch in range(epochs):
            self._model.train()
            total_loss = 0.0
            
            for batch_X, batch_y_price, batch_y_occupancy, batch_y_revenue in dataloader:
                optimizer.zero_grad()
                
                outputs = self._model(batch_X)
                
                loss_price = price_criterion(outputs['price_factor'].squeeze(-1), batch_y_price)
                loss_occupancy = occupancy_criterion(outputs['occupancy_prob'].squeeze(-1), batch_y_occupancy)
                loss_revenue = revenue_criterion(outputs['expected_revenue'].squeeze(-1), batch_y_revenue)
                
                total_batch_loss = loss_price + loss_occupancy * 0.5 + loss_revenue * 0.3
                
                total_batch_loss.backward()
                torch.nn.utils.clip_grad_norm_(self._model.parameters(), max_norm=1.0)
                optimizer.step()
                
                total_loss += total_batch_loss.item()
            
            avg_loss = total_loss / len(dataloader)
            history['train_loss'].append(avg_loss)
            
            scheduler.step(avg_loss)
            
            if (epoch + 1) % 10 == 0:
                logger.info(f"Epoch {epoch+1}/{epochs} - Loss: {avg_loss:.4f}")
        
        self._is_trained = True
        self._training_history = history
        
        return {
            'status': 'success',
            'epochs_completed': epochs,
            'final_loss': history['train_loss'][-1],
            'training_samples': len(training_data),
            'device': str(self._device)
        }
    
    def _prepare_training_data(
        self,
        training_data: List[Dict[str, Any]]
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        X_list = []
        y_price_list = []
        y_occupancy_list = []
        y_revenue_list = []
        
        for sample in training_data:
            features = self._feature_extractor.extract_features(
                space_id=sample.get('space_id', 0),
                features=sample.get('features', {}),
                base_rate=sample.get('base_rate', 100.0),
                booking_type=sample.get('booking_type', 'hourly')
            )
            
            X_list.append(features)
            
            actual_price = sample.get('actual_price', sample.get('base_rate', 100.0))
            base_rate = sample.get('base_rate', 100.0)
            price_factor = actual_price / base_rate if base_rate > 0 else 1.0
            y_price_list.append(price_factor)
            
            was_booked = sample.get('was_booked', 1.0)
            y_occupancy_list.append(was_booked)
            
            revenue = sample.get('revenue', 0.0)
            y_revenue_list.append(revenue)
        
        return (
            np.array(X_list, dtype=np.float32),
            np.array(y_price_list, dtype=np.float32),
            np.array(y_occupancy_list, dtype=np.float32),
            np.array(y_revenue_list, dtype=np.float32)
        )
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        model_data = {
            'model_state_dict': self._model.state_dict(),
            'config': {
                'input_size': self._input_size,
                'hidden_size': self._hidden_size,
                'num_layers': self._num_layers,
                'dropout': self._dropout
            },
            'training_history': self._training_history,
            'is_trained': self._is_trained,
            'rules': self._default_rules,
            'saved_at': datetime.now().isoformat()
        }
        
        torch.save(model_data, path)
        logger.info(f"Pricing model saved to {path}")
    
    def load(self, path: str) -> None:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Model file not found: {path}")
        
        model_data = torch.load(path, map_location=self._device)
        
        config = model_data['config']
        self._input_size = config['input_size']
        self._hidden_size = config['hidden_size']
        self._num_layers = config['num_layers']
        self._dropout = config['dropout']
        
        self._model = PricingNetwork(
            input_size=self._input_size,
            hidden_size=self._hidden_size,
            num_layers=self._num_layers,
            dropout=self._dropout
        )
        self._model.load_state_dict(model_data['model_state_dict'])
        self._model.to(self._device)
        
        self._training_history = model_data.get('training_history', [])
        self._is_trained = model_data.get('is_trained', False)
        self._default_rules = model_data.get('rules', self._default_rules)
        
        logger.info(f"Pricing model loaded from {path}, trained: {self._is_trained}")


neural_pricing_engine = NeuralPricingEngine()
