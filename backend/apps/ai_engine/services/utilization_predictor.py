import os
import json
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path
import logging

from .predictive_interfaces import (
    IUtilizationPredictor, UtilizationForecast, ForecastHorizon
)
from .config import IConfiguration, get_config

logger = logging.getLogger(__name__)


class UtilizationLSTM(nn.Module):
    def __init__(
        self,
        input_size: int,
        hidden_size: int = 64,
        num_layers: int = 2,
        dropout: float = 0.2,
        output_size: int = 1
    ):
        super(UtilizationLSTM, self).__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0
        )
        
        self.attention = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.Tanh(),
            nn.Linear(hidden_size // 2, 1),
            nn.Softmax(dim=1)
        )
        
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_size // 2, output_size),
            nn.Sigmoid()
        )
    
    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        
        attention_weights = self.attention(lstm_out)
        context = torch.sum(attention_weights * lstm_out, dim=1)
        
        out = self.fc(context)
        return out, attention_weights


class TemporalFeaturesExtractor:
    FEATURE_NAMES = [
        'day_of_week_0', 'day_of_week_1', 'day_of_week_2', 
        'day_of_week_3', 'day_of_week_4', 'day_of_week_5', 'day_of_week_6',
        'month_1', 'month_2', 'month_3', 'month_4', 'month_5', 'month_6',
        'month_7', 'month_8', 'month_9', 'month_10', 'month_11', 'month_12',
        'is_weekend', 'is_holiday', 'is_peak_hour',
        'days_since_last_booking', 'avg_utilization_7d', 'avg_utilization_30d',
        'utilization_trend', 'is_month_end', 'is_month_start'
    ]
    
    def __init__(self, holidays: List[str] = None):
        self.holidays = set(holidays or [])
    
    @classmethod
    def get_feature_count(cls) -> int:
        return len(cls.FEATURE_NAMES)
    
    def extract_features(self, date: datetime, historical_data: Dict[str, Any] = None) -> np.ndarray:
        features = []
        
        day_of_week = date.weekday()
        for i in range(7):
            features.append(1.0 if i == day_of_week else 0.0)
        
        month = date.month
        for i in range(1, 13):
            features.append(1.0 if i == month else 0.0)
        
        features.append(1.0 if day_of_week >= 5 else 0.0)
        features.append(1.0 if date.strftime('%Y-%m-%d') in self.holidays else 0.0)
        
        hour = date.hour
        is_peak = 1.0 if (9 <= hour < 12) or (14 <= hour < 18) else 0.0
        features.append(is_peak)
        
        historical = historical_data or {}
        features.append(historical.get('days_since_last_booking', 0) / 30.0)
        features.append(historical.get('avg_utilization_7d', 0.5))
        features.append(historical.get('avg_utilization_30d', 0.5))
        features.append(historical.get('utilization_trend', 0.0) / 2.0 + 0.5)
        
        is_month_end = 1.0 if date.day >= 25 else 0.0
        is_month_start = 1.0 if date.day <= 5 else 0.0
        features.append(is_month_end)
        features.append(is_month_start)
        
        return np.array(features, dtype=np.float32)
    
    def create_sequence(
        self,
        start_date: datetime,
        sequence_length: int,
        historical_data: Dict[str, Any] = None
    ) -> np.ndarray:
        sequence = []
        for i in range(sequence_length):
            date = start_date + timedelta(days=i)
            features = self.extract_features(date, historical_data)
            sequence.append(features)
        
        return np.array(sequence, dtype=np.float32)


class LSTMUtilizationPredictor(IUtilizationPredictor):
    def __init__(
        self,
        config: IConfiguration = None,
        input_size: int = None,
        hidden_size: int = 64,
        num_layers: int = 2,
        dropout: float = 0.2,
        sequence_length: int = 14
    ):
        self._config = config or get_config()
        self._input_size = input_size or TemporalFeaturesExtractor.get_feature_count()
        self._hidden_size = hidden_size
        self._num_layers = num_layers
        self._dropout = dropout
        self._sequence_length = sequence_length
        
        self._model = UtilizationLSTM(
            input_size=self._input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout
        )
        
        self._feature_extractor = TemporalFeaturesExtractor()
        self._training_history = []
        self._is_trained = False
        self._device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self._model.to(self._device)
        
        logger.info(f"Initialized LSTM Utilization Predictor on {self._device}")
    
    def predict(
        self,
        space_id: int,
        features: Dict[str, Any],
        horizon: ForecastHorizon = ForecastHorizon.DAILY,
        days_ahead: int = 7
    ) -> List[UtilizationForecast]:
        self._model.eval()
        
        predictions = []
        start_date = features.get('start_date', datetime.now())
        if isinstance(start_date, str):
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
        
        historical = features.get('historical_data', {})
        
        with torch.no_grad():
            for day in range(days_ahead):
                forecast_date = start_date + timedelta(days=day)
                
                sequence = self._feature_extractor.create_sequence(
                    start_date=forecast_date - timedelta(days=self._sequence_length - 1),
                    sequence_length=self._sequence_length,
                    historical_data=historical
                )
                
                sequence_tensor = torch.tensor(sequence, dtype=torch.float32).unsqueeze(0).to(self._device)
                
                prediction, attention = self._model(sequence_tensor)
                utilization_rate = float(prediction[0, 0].cpu().numpy())
                
                utilization_rate = max(0.0, min(1.0, utilization_rate))
                
                trend = self._calculate_trend(utilization_rate, historical)
                seasonality = self._extract_seasonality(forecast_date, historical)
                
                forecast = UtilizationForecast(
                    space_id=space_id,
                    forecast_date=forecast_date.strftime('%Y-%m-%d'),
                    utilization_rate=round(utilization_rate * 100, 2),
                    confidence=round(0.7 + 0.2 * (1 - abs(utilization_rate - 0.5)), 4),
                    forecast_horizon=horizon,
                    features={
                        'day_of_week': forecast_date.weekday(),
                        'month': forecast_date.month,
                        'is_weekend': forecast_date.weekday() >= 5,
                        'attention_weights': attention[0].cpu().numpy().tolist()
                    },
                    trend=trend,
                    seasonality=seasonality
                )
                
                predictions.append(forecast)
        
        return predictions
    
    def _calculate_trend(self, current_utilization: float, historical: Dict[str, Any]) -> str:
        avg_7d = historical.get('avg_utilization_7d', current_utilization)
        avg_30d = historical.get('avg_utilization_30d', current_utilization)
        
        if current_utilization > avg_7d * 1.1:
            return 'increasing'
        elif current_utilization < avg_7d * 0.9:
            return 'decreasing'
        else:
            return 'stable'
    
    def _extract_seasonality(self, date: datetime, historical: Dict[str, Any]) -> Dict[str, float]:
        day_of_week = date.weekday()
        month = date.month
        
        return {
            'day_of_week_factor': 1.0 + (0.1 if day_of_week >= 5 else 0.05),
            'month_factor': 1.0 + (0.1 if month in [1, 2, 12] else 0.0),
            'quarter_factor': 1.0 + (0.05 if month in [3, 4, 5, 9, 10, 11] else 0.0)
        }
    
    def train(
        self,
        training_data: List[Dict[str, Any]],
        epochs: int = 100,
        batch_size: int = 32,
        learning_rate: float = 0.001,
        validation_split: float = 0.2,
        **kwargs
    ) -> Dict[str, Any]:
        if not training_data:
            raise ValueError("Training data cannot be empty")
        
        logger.info(f"Starting training with {len(training_data)} samples")
        
        X, y = self._prepare_training_data(training_data)
        
        n_samples = len(X)
        val_size = int(n_samples * validation_split)
        
        indices = np.random.permutation(n_samples)
        train_idx, val_idx = indices[val_size:], indices[:val_size]
        
        X_train, X_val = X[train_idx], X[val_idx]
        y_train, y_val = y[train_idx], y[val_idx]
        
        train_dataset = TensorDataset(
            torch.tensor(X_train, dtype=torch.float32),
            torch.tensor(y_train, dtype=torch.float32)
        )
        train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)
        
        criterion = nn.MSELoss()
        optimizer = optim.Adam(self._model.parameters(), lr=learning_rate)
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', patience=10, factor=0.5)
        
        history = {
            'train_loss': [],
            'val_loss': [],
            'learning_rates': []
        }
        
        best_val_loss = float('inf')
        patience_count = 0
        early_stopping_patience = 20
        
        for epoch in range(epochs):
            self._model.train()
            train_losses = []
            
            for batch_X, batch_y in train_loader:
                batch_X = batch_X.to(self._device)
                batch_y = batch_y.to(self._device)
                
                optimizer.zero_grad()
                outputs, _ = self._model(batch_X)
                loss = criterion(outputs.squeeze(-1), batch_y)
                
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self._model.parameters(), max_norm=1.0)
                optimizer.step()
                
                train_losses.append(loss.item())
            
            self._model.eval()
            with torch.no_grad():
                X_val_tensor = torch.tensor(X_val, dtype=torch.float32).to(self._device)
                y_val_tensor = torch.tensor(y_val, dtype=torch.float32).to(self._device)
                val_outputs, _ = self._model(X_val_tensor)
                val_loss = criterion(val_outputs.squeeze(-1), y_val_tensor).item()
            
            avg_train_loss = np.mean(train_losses)
            history['train_loss'].append(avg_train_loss)
            history['val_loss'].append(val_loss)
            history['learning_rates'].append(optimizer.param_groups[0]['lr'])
            
            if (epoch + 1) % 10 == 0:
                logger.info(
                    f"Epoch {epoch+1}/{epochs} - "
                    f"Train Loss: {avg_train_loss:.4f}, "
                    f"Val Loss: {val_loss:.4f}"
                )
            
            scheduler.step(val_loss)
            
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                patience_count = 0
            else:
                patience_count += 1
                if patience_count >= early_stopping_patience:
                    logger.info(f"Early stopping at epoch {epoch+1}")
                    break
        
        self._is_trained = True
        self._training_history = history
        
        return {
            'status': 'success',
            'epochs_completed': len(history['train_loss']),
            'final_train_loss': history['train_loss'][-1],
            'final_val_loss': history['val_loss'][-1],
            'best_val_loss': best_val_loss,
            'training_samples': len(training_data),
            'device': str(self._device)
        }
    
    def _prepare_training_data(
        self,
        training_data: List[Dict[str, Any]]
    ) -> Tuple[np.ndarray, np.ndarray]:
        X_list = []
        y_list = []
        
        for sample in training_data:
            date = sample.get('date', datetime.now())
            if isinstance(date, str):
                date = datetime.fromisoformat(date)
            
            utilization = sample.get('utilization_rate', 0.5)
            
            historical = sample.get('historical_data', {})
            
            sequence = self._feature_extractor.create_sequence(
                start_date=date - timedelta(days=self._sequence_length - 1),
                sequence_length=self._sequence_length,
                historical_data=historical
            )
            
            X_list.append(sequence)
            y_list.append(utilization)
        
        return np.array(X_list, dtype=np.float32), np.array(y_list, dtype=np.float32)
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        model_data = {
            'model_state_dict': self._model.state_dict(),
            'config': {
                'input_size': self._input_size,
                'hidden_size': self._hidden_size,
                'num_layers': self._num_layers,
                'dropout': self._dropout,
                'sequence_length': self._sequence_length
            },
            'training_history': self._training_history,
            'is_trained': self._is_trained,
            'saved_at': datetime.now().isoformat()
        }
        
        torch.save(model_data, path)
        logger.info(f"Model saved to {path}")
    
    def load(self, path: str) -> None:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Model file not found: {path}")
        
        model_data = torch.load(path, map_location=self._device)
        
        config = model_data['config']
        self._input_size = config['input_size']
        self._hidden_size = config['hidden_size']
        self._num_layers = config['num_layers']
        self._dropout = config['dropout']
        self._sequence_length = config['sequence_length']
        
        self._model = UtilizationLSTM(
            input_size=self._input_size,
            hidden_size=self._hidden_size,
            num_layers=self._num_layers,
            dropout=self._dropout
        )
        self._model.load_state_dict(model_data['model_state_dict'])
        self._model.to(self._device)
        
        self._training_history = model_data.get('training_history', [])
        self._is_trained = model_data.get('is_trained', False)
        
        logger.info(f"Model loaded from {path}, trained: {self._is_trained}")


utilization_predictor = LSTMUtilizationPredictor()
