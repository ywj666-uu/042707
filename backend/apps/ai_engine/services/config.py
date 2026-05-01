import os
import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

from django.conf import settings

from .interfaces import IConfiguration, IStrategyFactory, IDecisionEngine, EngineType


DEFAULT_CONFIG = {
    "churn_prediction": {
        "risk_thresholds": {
            "critical": 70,
            "high": 50,
            "medium": 30,
            "low": 0
        },
        "evidence_mapping": {
            "contract_days_remaining": {
                "very_close": {"max": 30, "weight": 30},
                "close": {"max": 60, "min": 30, "weight": 15},
                "medium": {"max": 90, "min": 60, "weight": 5},
                "far": {"min": 90, "weight": 0}
            },
            "days_since_last_booking": {
                "recent": {"max": 7, "weight": 0},
                "moderate": {"max": 30, "min": 7, "weight": 0},
                "long": {"max": 60, "min": 30, "weight": 15},
                "very_long": {"min": 60, "weight": 25}
            },
            "booking_trend": {
                "increasing": {"min": 0.1, "weight": 0},
                "stable": {"max": 0.1, "min": -0.1, "weight": 0},
                "declining": {"max": -0.1, "min": -0.3, "weight": 10},
                "sharp_declining": {"max": -0.3, "weight": 25}
            },
            "customer_rating": {
                "low": {"max": 2, "weight": 20},
                "medium": {"max": 3, "min": 2, "weight": 5},
                "high": {"max": 4, "min": 3, "weight": 0},
                "excellent": {"min": 4, "weight": 0}
            }
        },
        "rule_based_weights": {
            "contract_very_close": 30,
            "contract_close": 15,
            "contract_medium": 5,
            "no_booking_60d": 25,
            "no_booking_30d": 15,
            "trend_sharp_down": 20,
            "trend_down": 10,
            "cancellation_high": 10,
            "no_auto_renewal": 10,
            "rating_low": 15,
            "rating_medium": 5
        },
        "hybrid_weights": {
            "bayesian": 0.7,
            "rule_based": 0.3
        }
    },
    "pricing": {
        "discount_levels": [
            {"value": 0.00, "label": "无折扣", "renewal_boost": 0.0},
            {"value": 0.05, "label": "5%折扣", "renewal_boost": 0.10},
            {"value": 0.10, "label": "10%折扣", "renewal_boost": 0.20},
            {"value": 0.15, "label": "15%折扣", "renewal_boost": 0.30},
            {"value": 0.20, "label": "20%折扣", "renewal_boost": 0.40}
        ],
        "revenue_impact": {
            "discount_0": 0.20,
            "discount_5": 0.15,
            "discount_10": 0.10,
            "discount_15": 0.05,
            "discount_20": 0.00
        },
        "renewal_probability_factors": {
            "contract_days_penalty": {
                "30d": -0.3,
                "60d": -0.15
            },
            "churn_risk_penalty": 0.4,
            "loyalty_boost": 0.2,
            "customer_value_boost": 0.1
        }
    },
    "retention": {
        "action_priorities": {
            "critical": [
                {"action": "紧急联系", "priority": "critical", "success_rate": 0.40, "cost": "high"},
                {"action": "专属优惠方案", "priority": "critical", "success_rate": 0.50, "cost": "high"}
            ],
            "high": [
                {"action": "主动回访", "priority": "high", "success_rate": 0.30, "cost": "medium"},
                {"action": "定向推荐", "priority": "high", "success_rate": 0.25, "cost": "low"}
            ],
            "medium": [
                {"action": "满意度调查", "priority": "medium", "success_rate": 0.35, "cost": "medium"},
                {"action": "推广自动续约", "priority": "medium", "success_rate": 0.20, "cost": "low"}
            ],
            "low": [
                {"action": "常规维护", "priority": "low", "success_rate": 0.10, "cost": "low"}
            ]
        },
        "churn_triggers": {
            "contract_expiring": {
                "threshold_days": 60,
                "action": "续约提醒与洽谈",
                "priority": "high"
            },
            "no_booking": {
                "threshold_days": 30,
                "action": "定向推荐",
                "priority": "high"
            },
            "low_rating": {
                "threshold_rating": 2,
                "action": "满意度调查",
                "priority": "high"
            }
        }
    },
    "feature_extraction": {
        "normalization": {
            "avg_monthly_spend_max": 10000,
            "booking_frequency_max": 4,
            "rfm_score_max": 100
        },
        "customer_value_weights": {
            "rfm_score": 0.4,
            "loyalty_score": 0.3,
            "spend_score": 0.3
        },
        "default_values": {
            "total_bookings": 0,
            "total_spent": 0.0,
            "avg_monthly_spent": 0.0,
            "customer_lifetime_months": 0,
            "cancellation_rate": 0.0,
            "no_show_rate": 0.0,
            "booking_frequency": 0.0,
            "rfm_score": 50,
            "loyalty_score": 0.5,
            "customer_rating": 3,
            "historical_cancellation_rate": 0.0
        }
    },
    "reinforcement_learning": {
        "dqn": {
            "learning_rate": 0.001,
            "gamma": 0.99,
            "epsilon_start": 1.0,
            "epsilon_end": 0.01,
            "epsilon_decay": 0.995,
            "batch_size": 64,
            "target_update_freq": 100,
            "replay_buffer_capacity": 100000,
            "hidden_dims": [128, 64]
        },
        "ppo": {
            "learning_rate": 0.0003,
            "gamma": 0.99,
            "gae_lambda": 0.95,
            "clip_epsilon": 0.2,
            "value_coef": 0.5,
            "entropy_coef": 0.01,
            "max_grad_norm": 0.5,
            "n_epochs": 10,
            "batch_size": 64
        },
        "environment": {
            "state_dim": 8,
            "action_dim": 5,
            "discount_factor": 0.99
        }
    },
    "bayesian_network": {
        "nodes": [
            {"name": "contract_days_remaining", "states": ["very_close", "close", "medium", "far"]},
            {"name": "days_since_last_booking", "states": ["recent", "moderate", "long", "very_long"]},
            {"name": "booking_trend", "states": ["increasing", "stable", "declining", "sharp_declining"]},
            {"name": "customer_rating", "states": ["low", "medium", "high", "excellent"]},
            {"name": "auto_renewal", "states": ["yes", "no"]},
            {"name": "churn_risk", "states": ["low", "medium", "high", "critical"]}
        ],
        "edges": [
            ["contract_days_remaining", "churn_risk"],
            ["days_since_last_booking", "churn_risk"],
            ["booking_trend", "churn_risk"],
            ["customer_rating", "churn_risk"],
            ["auto_renewal", "churn_risk"]
        ],
        "smoothing": 1.0
    }
}


class JsonConfiguration(IConfiguration):
    def __init__(self, config_path: str = None):
        self._config: Dict[str, Any] = {}
        self._config_path = config_path or self._get_default_path()
        self._load_config()
    
    def _get_default_path(self) -> str:
        base_dir = getattr(settings, 'BASE_DIR', Path(__file__).parent.parent.parent.parent.parent)
        config_dir = Path(base_dir) / 'config'
        config_dir.mkdir(parents=True, exist_ok=True)
        return str(config_dir / 'ai_engine_config.json')
    
    def _load_config(self) -> None:
        try:
            if os.path.exists(self._config_path):
                with open(self._config_path, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
            else:
                self._config = DEFAULT_CONFIG.copy()
                self._save_config()
        except Exception:
            self._config = DEFAULT_CONFIG.copy()
    
    def _save_config(self) -> None:
        try:
            with open(self._config_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
    
    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split('.')
        value = self._config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def set(self, key: str, value: Any) -> None:
        keys = key.split('.')
        config = self._config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        self._save_config()
    
    def get_all(self) -> Dict[str, Any]:
        return self._config.copy()
    
    def reset_to_defaults(self) -> None:
        self._config = DEFAULT_CONFIG.copy()
        self._save_config()


class StrategyFactory(IStrategyFactory):
    def __init__(self, config: IConfiguration = None):
        self._config = config or JsonConfiguration()
        self._engines: Dict[str, IDecisionEngine] = {}
        self._scenario_engines: Dict[str, List[IDecisionEngine]] = {}
    
    def register_engine(self, engine: IDecisionEngine) -> None:
        engine_key = engine.engine_type.value
        self._engines[engine_key] = engine
        
        for scenario in engine.supported_scenarios:
            if scenario not in self._scenario_engines:
                self._scenario_engines[scenario] = []
            self._scenario_engines[scenario].append(engine)
    
    def get_engine(self, engine_type: str) -> IDecisionEngine:
        if engine_type not in self._engines:
            raise ValueError(f"Unknown engine type: {engine_type}. Available: {list(self._engines.keys())}")
        return self._engines[engine_type]
    
    def get_engines_for_scenario(self, scenario: str) -> List[IDecisionEngine]:
        return self._scenario_engines.get(scenario, [])
    
    def has_engine(self, engine_type: str) -> bool:
        return engine_type in self._engines
    
    def list_engines(self) -> List[str]:
        return list(self._engines.keys())


global_config = JsonConfiguration()
global_factory = StrategyFactory(global_config)


def get_config() -> IConfiguration:
    return global_config


def get_factory() -> IStrategyFactory:
    return global_factory
