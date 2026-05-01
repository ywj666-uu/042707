import os
import pickle
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from collections import deque
import random

from .interfaces import (
    IDecisionEngine, IPricingEngine,
    DecisionContext, DecisionResult, EngineType
)
from .config import IConfiguration, get_config


@dataclass
class Transition:
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool


class ReplayBuffer:
    def __init__(self, capacity: int = 100000):
        self.buffer = deque(maxlen=capacity)
    
    def push(self, transition: Transition) -> None:
        self.buffer.append(transition)
    
    def sample(self, batch_size: int) -> List[Transition]:
        return random.sample(self.buffer, min(batch_size, len(self.buffer)))
    
    def __len__(self) -> int:
        return len(self.buffer)


class QNetwork:
    def __init__(self, state_dim: int, action_dim: int, hidden_dims: List[int] = None):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.hidden_dims = hidden_dims or [128, 64]
        
        self.weights = {}
        self.biases = {}
        
        prev_dim = state_dim
        for i, dim in enumerate(self.hidden_dims):
            self.weights[f'fc_{i}'] = np.random.randn(prev_dim, dim) * np.sqrt(2.0 / prev_dim)
            self.biases[f'fc_{i}'] = np.zeros(dim)
            prev_dim = dim
        
        self.weights['out'] = np.random.randn(prev_dim, action_dim) * np.sqrt(2.0 / prev_dim)
        self.biases['out'] = np.zeros(action_dim)
    
    def forward(self, state: np.ndarray) -> np.ndarray:
        x = state
        for i in range(len(self.hidden_dims)):
            x = np.dot(x, self.weights[f'fc_{i}']) + self.biases[f'fc_{i}']
            x = np.maximum(0, x)
        
        return np.dot(x, self.weights['out']) + self.biases['out']
    
    def predict(self, state: np.ndarray) -> np.ndarray:
        if len(state.shape) == 1:
            state = state.reshape(1, -1)
        return self.forward(state)
    
    def get_params(self) -> Dict[str, np.ndarray]:
        params = {}
        params.update(self.weights)
        params.update(self.biases)
        return params
    
    def set_params(self, params: Dict[str, np.ndarray]) -> None:
        for key, value in params.items():
            if key in self.weights:
                self.weights[key] = value
            elif key in self.biases:
                self.biases[key] = value


class DQNAgent:
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
        
        rl_config = self._config.get('reinforcement_learning.dqn', {
            'learning_rate': 0.001,
            'gamma': 0.99,
            'epsilon_start': 1.0,
            'epsilon_end': 0.01,
            'epsilon_decay': 0.995,
            'batch_size': 64,
            'target_update_freq': 100,
            'replay_buffer_capacity': 100000,
            'hidden_dims': [128, 64]
        })
        
        env_config = self._config.get('reinforcement_learning.environment', {
            'state_dim': 8,
            'action_dim': 5
        })
        
        self.state_dim = env_config.get('state_dim', 8)
        self.action_dim = env_config.get('action_dim', 5)
        
        self.learning_rate = rl_config.get('learning_rate', 0.001)
        self.gamma = rl_config.get('gamma', 0.99)
        self.epsilon = rl_config.get('epsilon_start', 1.0)
        self.epsilon_end = rl_config.get('epsilon_end', 0.01)
        self.epsilon_decay = rl_config.get('epsilon_decay', 0.995)
        self.batch_size = rl_config.get('batch_size', 64)
        self.target_update_freq = rl_config.get('target_update_freq', 100)
        
        hidden_dims = rl_config.get('hidden_dims', [128, 64])
        
        self.q_network = QNetwork(self.state_dim, self.action_dim, hidden_dims)
        self.target_network = QNetwork(self.state_dim, self.action_dim, hidden_dims)
        self.target_network.set_params(self.q_network.get_params())
        
        buffer_capacity = rl_config.get('replay_buffer_capacity', 100000)
        self.replay_buffer = ReplayBuffer(buffer_capacity)
        
        self.total_steps = 0
        self.episode_rewards = []
        self.loss_history = []
    
    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        if training and random.random() < self.epsilon:
            return random.randint(0, self.action_dim - 1)
        
        q_values = self.q_network.predict(state)
        return int(np.argmax(q_values[0]))
    
    def update_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)
    
    def train_step(self) -> float:
        if len(self.replay_buffer) < self.batch_size:
            return 0.0
        
        batch = self.replay_buffer.sample(self.batch_size)
        
        states = np.array([t.state for t in batch])
        actions = np.array([t.action for t in batch])
        rewards = np.array([t.reward for t in batch])
        next_states = np.array([t.next_state for t in batch])
        dones = np.array([t.done for t in batch])
        
        current_q = self.q_network.forward(states)
        current_q = current_q[np.arange(len(batch)), actions]
        
        next_q = self.target_network.forward(next_states)
        max_next_q = np.max(next_q, axis=1)
        
        target_q = rewards + self.gamma * max_next_q * (1 - dones.astype(float))
        
        loss = np.mean((current_q - target_q) ** 2)
        
        params = self.q_network.get_params()
        grads = self._compute_grads(states, actions, target_q, params)
        
        for key in params:
            params[key] -= self.learning_rate * grads.get(key, 0)
        
        self.q_network.set_params(params)
        
        self.total_steps += 1
        if self.total_steps % self.target_update_freq == 0:
            self.target_network.set_params(self.q_network.get_params())
        
        self.update_epsilon()
        
        self.loss_history.append(loss)
        return float(loss)
    
    def _compute_grads(
        self, 
        states: np.ndarray, 
        actions: np.ndarray, 
        target_q: np.ndarray,
        params: Dict[str, np.ndarray]
    ) -> Dict[str, np.ndarray]:
        grads = {}
        epsilon = 1e-5
        
        for key, param in params.items():
            grads[key] = np.zeros_like(param)
            
            it = np.nditer(param, flags=['multi_index'])
            count = 0
            while not it.finished and count < 10:
                idx = it.multi_index
                original_val = param[idx]
                
                param[idx] = original_val + epsilon
                self.q_network.set_params(params)
                current_q_plus = self.q_network.forward(states)
                current_q_plus = current_q_plus[np.arange(len(states)), actions]
                loss_plus = np.mean((current_q_plus - target_q) ** 2)
                
                param[idx] = original_val - epsilon
                self.q_network.set_params(params)
                current_q_minus = self.q_network.forward(states)
                current_q_minus = current_q_minus[np.arange(len(states)), actions]
                loss_minus = np.mean((current_q_minus - target_q) ** 2)
                
                param[idx] = original_val
                
                grads[key][idx] = (loss_plus - loss_minus) / (2 * epsilon)
                
                count += 1
                it.iternext()
        
        return grads
    
    def store_transition(self, transition: Transition) -> None:
        self.replay_buffer.push(transition)
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            'state_dim': self.state_dim,
            'action_dim': self.action_dim,
            'q_params': self.q_network.get_params(),
            'target_params': self.target_network.get_params(),
            'epsilon': self.epsilon,
            'total_steps': self.total_steps,
            'episode_rewards': self.episode_rewards,
            'loss_history': self.loss_history
        }
        with open(path, 'wb') as f:
            pickle.dump(data, f)
    
    @classmethod
    def load(cls, path: str, config: IConfiguration = None) -> 'DQNAgent':
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        agent = cls(config)
        agent.state_dim = data['state_dim']
        agent.action_dim = data['action_dim']
        agent.q_network.set_params(data['q_params'])
        agent.target_network.set_params(data['target_params'])
        agent.epsilon = data['epsilon']
        agent.total_steps = data['total_steps']
        agent.episode_rewards = data.get('episode_rewards', [])
        agent.loss_history = data.get('loss_history', [])
        
        return agent


class RenewalPricingEnvironment:
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
        
        env_config = self._config.get('reinforcement_learning.environment', {
            'state_dim': 8,
            'action_dim': 5
        })
        
        self.state_dim = env_config.get('state_dim', 8)
        self.action_dim = env_config.get('action_dim', 5)
        
        self.discount_levels = self._config.get('pricing.discount_levels', [
            {'value': 0.00, 'label': '无折扣'},
            {'value': 0.05, 'label': '5%折扣'},
            {'value': 0.10, 'label': '10%折扣'},
            {'value': 0.15, 'label': '15%折扣'},
            {'value': 0.20, 'label': '20%折扣'}
        ])
        
        self.revenue_config = self._config.get('pricing.revenue_impact', {
            'discount_0': 0.20,
            'discount_5': 0.15,
            'discount_10': 0.10,
            'discount_15': 0.05,
            'discount_20': 0.00
        })
        
        self.renewal_factors = self._config.get('pricing.renewal_probability_factors', {
            'contract_days_penalty': {'30d': -0.3, '60d': -0.15},
            'churn_risk_penalty': 0.4,
            'loyalty_boost': 0.2,
            'customer_value_boost': 0.1
        })
        
        self.current_state = None
        self.reset()
    
    def reset(self) -> np.ndarray:
        contract_days = np.random.randint(1, 365)
        customer_value = np.random.uniform(0, 1)
        churn_risk = np.random.uniform(0, 1)
        competitor_activity = np.random.uniform(0, 1)
        historical_discount = np.random.uniform(0, 0.3)
        avg_monthly_spend = np.random.uniform(0, 1)
        loyalty_score = np.random.uniform(0, 1)
        interaction_frequency = np.random.uniform(0, 1)
        
        self.current_state = np.array([
            contract_days / 365,
            customer_value,
            churn_risk,
            competitor_activity,
            historical_discount,
            avg_monthly_spend,
            loyalty_score,
            interaction_frequency
        ])
        
        return self.current_state
    
    def step(self, action: int) -> Tuple[np.ndarray, float, bool, Dict[str, Any]]:
        discount = self.discount_levels[action]['value']
        
        contract_days = self.current_state[0] * 365
        churn_risk = self.current_state[2]
        customer_value = self.current_state[1]
        loyalty_score = self.current_state[6]
        
        renewal_probability = self._calculate_renewal_probability(
            contract_days, churn_risk, customer_value, loyalty_score, discount
        )
        
        revenue_impact = self._calculate_revenue_impact(customer_value, discount)
        
        done = np.random.random() < 0.1
        
        if renewal_probability > 0.7:
            if discount <= 0.05:
                reward = 1.0 + revenue_impact
            elif discount <= 0.10:
                reward = 0.8 + revenue_impact * 0.8
            else:
                reward = 0.5 + revenue_impact * 0.5
        elif renewal_probability > 0.5:
            if discount >= 0.10:
                reward = 0.6 + revenue_impact * 0.6
            else:
                reward = 0.3
        else:
            if discount >= 0.15:
                reward = 0.3
            else:
                reward = -0.2
        
        if not done:
            next_state = self.current_state.copy()
            next_state[0] = max(0, next_state[0] - np.random.uniform(0, 0.05))
            next_state[2] = min(1, next_state[2] + np.random.uniform(-0.05, 0.05))
            self.current_state = next_state
        else:
            next_state = self.reset()
        
        info = {
            'renewal_probability': renewal_probability,
            'discount_applied': discount,
            'revenue_impact': revenue_impact
        }
        
        return next_state, reward, done, info
    
    def _calculate_renewal_probability(
        self,
        contract_days: float,
        churn_risk: float,
        customer_value: float,
        loyalty_score: float,
        discount: float
    ) -> float:
        base_prob = 0.5
        
        penalties = self.renewal_factors.get('contract_days_penalty', {})
        if contract_days < 30:
            base_prob += penalties.get('30d', -0.3)
        elif contract_days < 60:
            base_prob += penalties.get('60d', -0.15)
        
        base_prob -= churn_risk * self.renewal_factors.get('churn_risk_penalty', 0.4)
        base_prob += loyalty_score * self.renewal_factors.get('loyalty_boost', 0.2)
        base_prob += customer_value * self.renewal_factors.get('customer_value_boost', 0.1)
        
        if discount > 0:
            base_prob += min(0.3, discount * 2)
        
        return np.clip(base_prob, 0, 1)
    
    def _calculate_revenue_impact(self, customer_value: float, discount: float) -> float:
        discount_key = f'discount_{int(discount * 100)}'
        return self.revenue_config.get(discount_key, 0.0)


class RLPricingEngine(IPricingEngine):
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
        self._env = RenewalPricingEnvironment(self._config)
        self._dqn_agent = DQNAgent(self._config)
        self._model_path: Optional[str] = None
    
    @property
    def engine_type(self) -> EngineType:
        return EngineType.REINFORCEMENT_LEARNING
    
    @property
    def supported_scenarios(self) -> List[str]:
        return ['pricing_recommendation', 'discount_optimization']
    
    def can_handle(self, scenario: str) -> bool:
        return scenario in self.supported_scenarios
    
    def recommend_discount(self, features: Dict[str, Any]) -> Dict[str, Any]:
        discount_levels = self._config.get('pricing.discount_levels', [
            {'value': 0.00, 'label': '无折扣'},
            {'value': 0.05, 'label': '5%折扣'},
            {'value': 0.10, 'label': '10%折扣'},
            {'value': 0.15, 'label': '15%折扣'},
            {'value': 0.20, 'label': '20%折扣'}
        ])
        
        state = self._features_to_state(features)
        
        action = self._dqn_agent.select_action(state, training=False)
        
        discount = discount_levels[action]['value']
        label = discount_levels[action]['label']
        
        contract_days = features.get('contract_days_remaining', 180)
        churn_risk = features.get('churn_probability', 0) / 100
        customer_value = features.get('customer_value_score', 0.5)
        loyalty_score = features.get('loyalty_score', 0.5)
        
        renewal_prob = self._env._calculate_renewal_probability(
            contract_days, churn_risk, customer_value, loyalty_score, discount
        )
        
        recommendations = []
        q_values = self._dqn_agent.q_network.predict(state)[0]
        
        for i, dl in enumerate(discount_levels):
            prob = self._env._calculate_renewal_probability(
                contract_days, churn_risk, customer_value, loyalty_score, dl['value']
            )
            recommendations.append({
                'discount': dl['value'],
                'label': dl['label'],
                'q_value': float(q_values[i]),
                'estimated_renewal_probability': round(prob * 100, 2)
            })
        
        recommendations.sort(key=lambda x: x['q_value'], reverse=True)
        
        return {
            'recommended_discount': discount,
            'recommended_label': label,
            'action_index': action,
            'estimated_renewal_probability': round(renewal_prob * 100, 2),
            'all_recommendations': recommendations,
            'engine_type': 'dqn'
        }
    
    def _features_to_state(self, features: Dict[str, Any]) -> np.ndarray:
        contract_days = features.get('contract_days_remaining', 180)
        customer_value = features.get('customer_value_score', 0.5)
        churn_risk = features.get('churn_probability', 0) / 100
        competitor_activity = features.get('competitor_activity_score', 0.3)
        historical_discount = features.get('historical_discount_rate', 0.05)
        avg_monthly_spend = features.get('avg_monthly_spend_normalized', 0.5)
        loyalty_score = features.get('loyalty_score', 0.5)
        interaction_frequency = features.get('interaction_frequency_score', 0.5)
        
        return np.array([
            contract_days / 365,
            customer_value,
            churn_risk,
            competitor_activity,
            historical_discount,
            avg_monthly_spend,
            loyalty_score,
            interaction_frequency
        ])
    
    def _generate_explanation(self, result: Dict[str, Any], features: Dict[str, Any]) -> str:
        discount = result['recommended_discount']
        label = result['recommended_label']
        renewal_prob = result['estimated_renewal_probability']
        
        explanations = []
        
        explanations.append(f"推荐{label}。")
        explanations.append(f"预计续约成功率约为 {renewal_prob}%。")
        
        churn_prob = features.get('churn_probability', 30)
        if churn_prob >= 50:
            explanations.append(f"鉴于客户当前流失概率较高（{churn_prob}%），适度的价格优惠有助于提升续约意愿。")
        
        customer_value = features.get('customer_value_score', 0.5)
        if customer_value >= 0.7:
            explanations.append("该客户价值较高，建议重点维护。")
        
        if discount == 0:
            explanations.append("综合评估后，认为无需提供折扣即可维持较高续约概率。")
        elif discount <= 0.10:
            explanations.append("建议提供适度折扣以平衡续约成功率和收入影响。")
        else:
            explanations.append("考虑到客户流失风险，建议提供较大力度的折扣以挽留客户。")
        
        return "".join(explanations)
    
    def predict(self, context: DecisionContext) -> DecisionResult:
        features = context.features
        pricing_result = self.recommend_discount(features)
        
        explanation = self._generate_explanation(pricing_result, features)
        
        return DecisionResult(
            scenario=context.scenario,
            engine_type=self.engine_type.value,
            decision={
                'recommended_discount': pricing_result['recommended_discount'],
                'recommended_label': pricing_result['recommended_label'],
                'estimated_renewal_probability': pricing_result['estimated_renewal_probability']
            },
            confidence=self._calculate_confidence(features),
            explanation=explanation,
            alternatives=pricing_result.get('all_recommendations', [])[1:5],
            risk_assessment={
                'discount_applied': pricing_result['recommended_discount'],
                'renewal_probability': pricing_result['estimated_renewal_probability'],
                'q_value': pricing_result.get('all_recommendations', [])[0].get('q_value', 0) if pricing_result.get('all_recommendations') else 0
            },
            metadata={
                'features': features,
                'action_index': pricing_result['action_index'],
                'engine_specific': {'dqn_result': pricing_result}
            }
        )
    
    def _calculate_confidence(self, features: Dict[str, Any]) -> float:
        confidence = 0.6
        
        if self._dqn_agent.total_steps > 1000:
            confidence += 0.1
        if features.get('churn_probability') is not None:
            confidence += 0.05
        if features.get('customer_value_score') is not None:
            confidence += 0.05
        
        return min(0.95, max(0.5, confidence))
    
    def train(self, training_data: List[Dict[str, Any]] = None, **kwargs) -> Dict[str, Any]:
        n_episodes = kwargs.get('n_episodes', 1000)
        verbose = kwargs.get('verbose', False)
        
        episode_rewards = []
        
        for episode in range(n_episodes):
            state = self._env.reset()
            episode_reward = 0
            done = False
            
            while not done:
                action = self._dqn_agent.select_action(state)
                next_state, reward, done, info = self._env.step(action)
                
                transition = Transition(
                    state=state,
                    action=action,
                    reward=reward,
                    next_state=next_state,
                    done=done
                )
                self._dqn_agent.store_transition(transition)
                
                loss = self._dqn_agent.train_step()
                
                state = next_state
                episode_reward += reward
            
            episode_rewards.append(episode_reward)
            self._dqn_agent.episode_rewards.append(episode_reward)
            
            if verbose and (episode + 1) % 100 == 0:
                avg_reward = np.mean(episode_rewards[-100:])
                print(f"Episode {episode + 1}/{n_episodes}, Avg Reward: {avg_reward:.4f}, Epsilon: {self._dqn_agent.epsilon:.4f}")
        
        return {
            'status': 'success',
            'total_episodes': n_episodes,
            'final_epsilon': self._dqn_agent.epsilon,
            'average_reward': np.mean(episode_rewards),
            'engine_type': self.engine_type.value
        }
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._dqn_agent.save(path)
        self._model_path = path
    
    def load(self, path: str) -> None:
        self._dqn_agent = DQNAgent.load(path, self._config)
        self._model_path = path


rl_pricing_engine = RLPricingEngine()
