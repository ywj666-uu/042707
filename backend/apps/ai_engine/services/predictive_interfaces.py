from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum


class ForecastHorizon(Enum):
    DAILY = 'daily'
    WEEKLY = 'weekly'
    MONTHLY = 'monthly'


class SpaceType(Enum):
    DESK = 'desk'
    MEETING_ROOM = 'meeting_room'
    PRIVATE_OFFICE = 'private_office'
    EVENT_SPACE = 'event_space'
    PHONE_BOOTH = 'phone_booth'
    LOUNGE = 'lounge'


@dataclass
class UtilizationForecast:
    space_id: int
    forecast_date: str
    utilization_rate: float
    confidence: float
    forecast_horizon: ForecastHorizon
    features: Dict[str, Any]
    trend: str
    seasonality: Dict[str, float]


@dataclass
class PricingRecommendation:
    space_id: int
    base_rate: float
    recommended_rate: float
    discount_percentage: float
    expected_occupancy: float
    expected_revenue: float
    confidence: float
    strategy: str
    reasoning: str


class IUtilizationPredictor(ABC):
    @abstractmethod
    def predict(
        self,
        space_id: int,
        features: Dict[str, Any],
        horizon: ForecastHorizon = ForecastHorizon.DAILY,
        days_ahead: int = 7
    ) -> List[UtilizationForecast]:
        pass
    
    @abstractmethod
    def train(self, training_data: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def save(self, path: str) -> None:
        pass
    
    @abstractmethod
    def load(self, path: str) -> None:
        pass


class IDynamicPricingEngine(ABC):
    @abstractmethod
    def recommend_price(
        self,
        space_id: int,
        features: Dict[str, Any],
        base_rate: float,
        booking_type: str = 'hourly'
    ) -> PricingRecommendation:
        pass
    
    @abstractmethod
    def optimize(
        self,
        space_id: int,
        features: Dict[str, Any],
        constraints: Dict[str, Any]
    ) -> List[PricingRecommendation]:
        pass
    
    @abstractmethod
    def train(self, training_data: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def save(self, path: str) -> None:
        pass
    
    @abstractmethod
    def load(self, path: str) -> None:
        pass


class IModelRepository(ABC):
    @abstractmethod
    def save_model(self, model_id: str, model_data: Dict[str, Any], metadata: Dict[str, Any] = None) -> str:
        pass
    
    @abstractmethod
    def load_model(self, model_id: str) -> Tuple[Any, Dict[str, Any]]:
        pass
    
    @abstractmethod
    def list_models(self, model_type: str = None) -> List[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def get_latest_version(self, model_name: str) -> Optional[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def archive_model(self, model_id: str) -> bool:
        pass
