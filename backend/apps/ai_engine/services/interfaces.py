from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Generic, TypeVar
from dataclasses import dataclass, field
from enum import Enum


T = TypeVar('T')


class EngineType(Enum):
    BAYESIAN = 'bayesian'
    REINFORCEMENT_LEARNING = 'reinforcement_learning'
    RULE_BASED = 'rule_based'
    HYBRID = 'hybrid'


@dataclass
class DecisionContext:
    scenario: str
    features: Dict[str, Any]
    reference_id: Optional[str] = None
    reference_type: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionResult:
    scenario: str
    engine_type: str
    decision: Dict[str, Any]
    confidence: float
    explanation: str
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    risk_assessment: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class IDecisionEngine(ABC):
    @property
    @abstractmethod
    def engine_type(self) -> EngineType:
        pass

    @property
    @abstractmethod
    def supported_scenarios(self) -> List[str]:
        pass

    @abstractmethod
    def can_handle(self, scenario: str) -> bool:
        pass

    @abstractmethod
    def predict(self, context: DecisionContext) -> DecisionResult:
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


class IChurnPredictionEngine(IDecisionEngine):
    @abstractmethod
    def predict_churn(self, features: Dict[str, Any], use_hybrid: bool = True) -> Dict[str, Any]:
        pass


class IPricingEngine(IDecisionEngine):
    @abstractmethod
    def recommend_discount(self, features: Dict[str, Any]) -> Dict[str, Any]:
        pass


class IRetentionEngine(IDecisionEngine):
    @abstractmethod
    def recommend_actions(self, features: Dict[str, Any], churn_probability: float = None) -> Dict[str, Any]:
        pass


class IFeatureExtractor(ABC):
    @abstractmethod
    def extract_from_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        pass


class ICustomerFeatureExtractor(IFeatureExtractor):
    @abstractmethod
    def extract_customer_features(self, customer_data: Dict[str, Any]) -> Dict[str, Any]:
        pass

    @abstractmethod
    def normalize_features(self, features: Dict[str, Any]) -> Dict[str, Any]:
        pass


class IConfiguration(ABC):
    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any:
        pass

    @abstractmethod
    def set(self, key: str, value: Any) -> None:
        pass

    @abstractmethod
    def get_all(self) -> Dict[str, Any]:
        pass


class IStrategyFactory(ABC):
    @abstractmethod
    def get_engine(self, engine_type: str) -> IDecisionEngine:
        pass

    @abstractmethod
    def get_engines_for_scenario(self, scenario: str) -> List[IDecisionEngine]:
        pass

    @abstractmethod
    def register_engine(self, engine: IDecisionEngine) -> None:
        pass


class IRepository(Generic[T], ABC):
    @abstractmethod
    def get_by_id(self, identifier: Any) -> Optional[T]:
        pass

    @abstractmethod
    def get_all(self, filters: Dict[str, Any] = None) -> List[T]:
        pass

    @abstractmethod
    def to_dict(self, entity: T) -> Dict[str, Any]:
        pass
