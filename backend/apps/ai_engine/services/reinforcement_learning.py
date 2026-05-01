import os
import json
import numpy as np
from typing import Dict, List, Any, Optional, Tuple, Callable
from dataclasses import dataclass, field
from collections import deque, defaultdict
import random
import pickle
from datetime import datetime
from abc import ABC, abstractmethod

from django.conf import settings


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
    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        learning_rate: float = 0.001,
        gamma: float = 0.99,
        epsilon_start: float = 1.0,
        epsilon_end: float = 0.01,
        epsilon_decay: float = 0.995,
        batch_size: int = 64,
        target_update_freq: int = 100,
        replay_buffer_capacity: int = 100000
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.learning_rate = learning_rate
        self.gamma = gamma
        self.epsilon = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.batch_size = batch_size
        self.target_update_freq = target_update_freq
        
        self.q_network = QNetwork(state_dim, action_dim)
        self.target_network = QNetwork(state_dim, action_dim)
        self.target_network.set_params(self.q_network.get_params())
        
        self.replay_buffer = ReplayBuffer(replay_buffer_capacity)
        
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
    def load(cls, path: str, **kwargs) -> 'DQNAgent':
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        agent = cls(
            state_dim=data['state_dim'],
            action_dim=data['action_dim'],
            **kwargs
        )
        agent.q_network.set_params(data['q_params'])
        agent.target_network.set_params(data['target_params'])
        agent.epsilon = data['epsilon']
        agent.total_steps = data['total_steps']
        agent.episode_rewards = data.get('episode_rewards', [])
        agent.loss_history = data.get('loss_history', [])
        
        return agent


class PPOAgent:
    def __init__(
        self,
        state_dim: int,
        action_dim: int,
        learning_rate: float = 0.0003,
        gamma: float = 0.99,
        gae_lambda: float = 0.95,
        clip_epsilon: float = 0.2,
        value_coef: float = 0.5,
        entropy_coef: float = 0.01,
        max_grad_norm: float = 0.5,
        n_epochs: int = 10,
        batch_size: int = 64
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.learning_rate = learning_rate
        self.gamma = gamma
        self.gae_lambda = gae_lambda
        self.clip_epsilon = clip_epsilon
        self.value_coef = value_coef
        self.entropy_coef = entropy_coef
        self.max_grad_norm = max_grad_norm
        self.n_epochs = n_epochs
        self.batch_size = batch_size
        
        self.actor_network = QNetwork(state_dim, action_dim)
        self.critic_network = QNetwork(state_dim, 1)
        
        self.states = []
        self.actions = []
        self.rewards = []
        self.values = []
        self.log_probs = []
        self.dones = []
        
        self.total_steps = 0
        self.episode_rewards = []
    
    def select_action(self, state: np.ndarray, training: bool = True) -> Tuple[int, float, float]:
        logits = self.actor_network.predict(state)[0]
        value = self.critic_network.predict(state)[0][0]
        
        exp_logits = np.exp(logits - np.max(logits))
        probs = exp_logits / np.sum(exp_logits)
        
        if training:
            action = int(np.random.choice(self.action_dim, p=probs))
        else:
            action = int(np.argmax(probs))
        
        log_prob = np.log(probs[action] + 1e-10)
        
        return action, log_prob, value
    
    def store_transition(
        self,
        state: np.ndarray,
        action: int,
        reward: float,
        value: float,
        log_prob: float,
        done: bool
    ) -> None:
        self.states.append(state)
        self.actions.append(action)
        self.rewards.append(reward)
        self.values.append(value)
        self.log_probs.append(log_prob)
        self.dones.append(done)
    
    def compute_gae(self, next_value: float = 0.0) -> Tuple[np.ndarray, np.ndarray]:
        rewards = np.array(self.rewards)
        values = np.array(self.values + [next_value])
        dones = np.array(self.dones + [False])
        
        advantages = np.zeros_like(rewards)
        last_advantage = 0
        
        for t in reversed(range(len(rewards))):
            delta = rewards[t] + self.gamma * values[t + 1] * (1 - dones[t + 1]) - values[t]
            advantages[t] = last_advantage = delta + self.gamma * self.gae_lambda * (1 - dones[t + 1]) * last_advantage
        
        returns = advantages + values[:-1]
        
        return advantages, returns
    
    def train_step(self, next_value: float = 0.0) -> Dict[str, float]:
        advantages, returns = self.compute_gae(next_value)
        
        states = np.array(self.states)
        actions = np.array(self.actions)
        old_log_probs = np.array(self.log_probs)
        
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
        
        total_loss = 0.0
        total_policy_loss = 0.0
        total_value_loss = 0.0
        total_entropy = 0.0
        n_updates = 0
        
        for _ in range(self.n_epochs):
            indices = np.arange(len(states))
            np.random.shuffle(indices)
            
            for start in range(0, len(states), self.batch_size):
                end = start + self.batch_size
                batch_idx = indices[start:end]
                
                batch_states = states[batch_idx]
                batch_actions = actions[batch_idx]
                batch_old_log_probs = old_log_probs[batch_idx]
                batch_advantages = advantages[batch_idx]
                batch_returns = returns[batch_idx]
                
                new_logits = self.actor_network.forward(batch_states)
                new_values = self.critic_network.forward(batch_states).flatten()
                
                exp_logits = np.exp(new_logits - np.max(new_logits, axis=1, keepdims=True))
                new_probs = exp_logits / np.sum(exp_logits, axis=1, keepdims=True)
                new_log_probs = np.log(new_probs[np.arange(len(batch_idx)), batch_actions] + 1e-10)
                
                ratio = np.exp(new_log_probs - batch_old_log_probs)
                
                surr1 = ratio * batch_advantages
                surr2 = np.clip(ratio, 1 - self.clip_epsilon, 1 + self.clip_epsilon) * batch_advantages
                policy_loss = -np.mean(np.minimum(surr1, surr2))
                
                value_loss = np.mean((new_values - batch_returns) ** 2)
                
                entropy = -np.mean(np.sum(new_probs * np.log(new_probs + 1e-10), axis=1))
                
                loss = policy_loss + self.value_coef * value_loss - self.entropy_coef * entropy
                
                total_loss += float(loss)
                total_policy_loss += float(policy_loss)
                total_value_loss += float(value_loss)
                total_entropy += float(entropy)
                n_updates += 1
        
        self.states = []
        self.actions = []
        self.rewards = []
        self.values = []
        self.log_probs = []
        self.dones = []
        
        self.total_steps += len(states)
        
        return {
            'total_loss': total_loss / n_updates if n_updates > 0 else 0,
            'policy_loss': total_policy_loss / n_updates if n_updates > 0 else 0,
            'value_loss': total_value_loss / n_updates if n_updates > 0 else 0,
            'entropy': total_entropy / n_updates if n_updates > 0 else 0
        }
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            'state_dim': self.state_dim,
            'action_dim': self.action_dim,
            'actor_params': self.actor_network.get_params(),
            'critic_params': self.critic_network.get_params(),
            'total_steps': self.total_steps,
            'episode_rewards': self.episode_rewards
        }
        with open(path, 'wb') as f:
            pickle.dump(data, f)
    
    @classmethod
    def load(cls, path: str, **kwargs) -> 'PPOAgent':
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        agent = cls(
            state_dim=data['state_dim'],
            action_dim=data['action_dim'],
            **kwargs
        )
        agent.actor_network.set_params(data['actor_params'])
        agent.critic_network.set_params(data['critic_params'])
        agent.total_steps = data['total_steps']
        agent.episode_rewards = data.get('episode_rewards', [])
        
        return agent


class RenewalPricingEnvironment:
    def __init__(self):
        self.state_dim = 8
        self.action_dim = 5
        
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
        discount_levels = [0, 0.05, 0.10, 0.15, 0.20]
        discount = discount_levels[action]
        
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
        
        if contract_days < 30:
            base_prob -= 0.3
        elif contract_days < 60:
            base_prob -= 0.15
        
        base_prob -= churn_risk * 0.4
        base_prob += loyalty_score * 0.2
        base_prob += customer_value * 0.1
        
        if discount > 0:
            base_prob += min(0.3, discount * 2)
        
        return np.clip(base_prob, 0, 1)
    
    def _calculate_revenue_impact(self, customer_value: float, discount: float) -> float:
        if discount == 0:
            return 0.2
        elif discount <= 0.05:
            return 0.15
        elif discount <= 0.10:
            return 0.1
        elif discount <= 0.15:
            return 0.05
        else:
            return 0.0


class RLDecisionEngine:
    def __init__(self):
        self.env = RenewalPricingEnvironment()
        self.dqn_agent = DQNAgent(
            state_dim=self.env.state_dim,
            action_dim=self.env.action_dim
        )
        self.ppo_agent = PPOAgent(
            state_dim=self.env.state_dim,
            action_dim=self.env.action_dim
        )
    
    def get_pricing_recommendation(
        self,
        features: Dict[str, Any],
        use_ppo: bool = False
    ) -> Dict[str, Any]:
        discount_levels = [0, 0.05, 0.10, 0.15, 0.20]
        discount_labels = [
            '无折扣',
            '5%折扣',
            '10%折扣',
            '15%折扣',
            '20%折扣'
        ]
        
        state = self._features_to_state(features)
        
        if use_ppo:
            action, log_prob, value = self.ppo_agent.select_action(state, training=False)
        else:
            action = self.dqn_agent.select_action(state, training=False)
        
        discount = discount_levels[action]
        
        contract_days = features.get('contract_days_remaining', 180)
        churn_risk = features.get('churn_probability', 0) / 100
        customer_value = features.get('customer_value_score', 0.5)
        loyalty_score = features.get('loyalty_score', 0.5)
        
        renewal_prob = self.env._calculate_renewal_probability(
            contract_days, churn_risk, customer_value, loyalty_score, discount
        )
        
        recommendations = []
        q_values = self.dqn_agent.q_network.predict(state)[0]
        
        for i, (dl, label) in enumerate(zip(discount_levels, discount_labels)):
            prob = self.env._calculate_renewal_probability(
                contract_days, churn_risk, customer_value, loyalty_score, dl
            )
            recommendations.append({
                'discount': dl,
                'label': label,
                'q_value': float(q_values[i]),
                'estimated_renewal_probability': round(prob * 100, 2)
            })
        
        recommendations.sort(key=lambda x: x['q_value'], reverse=True)
        
        return {
            'recommended_discount': discount,
            'recommended_label': discount_labels[action],
            'action_index': action,
            'estimated_renewal_probability': round(renewal_prob * 100, 2),
            'all_recommendations': recommendations,
            'engine_type': 'ppo' if use_ppo else 'dqn'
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
    
    def train_dqn(self, n_episodes: int = 1000, verbose: bool = True) -> Dict[str, Any]:
        episode_rewards = []
        
        for episode in range(n_episodes):
            state = self.env.reset()
            episode_reward = 0
            done = False
            
            while not done:
                action = self.dqn_agent.select_action(state)
                next_state, reward, done, info = self.env.step(action)
                
                transition = Transition(
                    state=state,
                    action=action,
                    reward=reward,
                    next_state=next_state,
                    done=done
                )
                self.dqn_agent.store_transition(transition)
                
                loss = self.dqn_agent.train_step()
                
                state = next_state
                episode_reward += reward
            
            episode_rewards.append(episode_reward)
            self.dqn_agent.episode_rewards.append(episode_reward)
            
            if verbose and (episode + 1) % 100 == 0:
                avg_reward = np.mean(episode_rewards[-100:])
                print(f"Episode {episode + 1}/{n_episodes}, Avg Reward: {avg_reward:.4f}, Epsilon: {self.dqn_agent.epsilon:.4f}")
        
        return {
            'total_episodes': n_episodes,
            'final_epsilon': self.dqn_agent.epsilon,
            'average_reward': np.mean(episode_rewards),
            'episode_rewards': episode_rewards
        }
    
    def train_ppo(self, n_episodes: int = 1000, verbose: bool = True) -> Dict[str, Any]:
        episode_rewards = []
        
        for episode in range(n_episodes):
            state = self.env.reset()
            episode_reward = 0
            done = False
            
            while not done:
                action, log_prob, value = self.ppo_agent.select_action(state)
                next_state, reward, done, info = self.env.step(action)
                
                self.ppo_agent.store_transition(state, action, reward, value, log_prob, done)
                
                state = next_state
                episode_reward += reward
            
            next_value = self.ppo_agent.critic_network.predict(state)[0][0]
            metrics = self.ppo_agent.train_step(next_value)
            
            episode_rewards.append(episode_reward)
            self.ppo_agent.episode_rewards.append(episode_reward)
            
            if verbose and (episode + 1) % 100 == 0:
                avg_reward = np.mean(episode_rewards[-100:])
                print(f"Episode {episode + 1}/{n_episodes}, Avg Reward: {avg_reward:.4f}, Loss: {metrics['total_loss']:.4f}")
        
        return {
            'total_episodes': n_episodes,
            'average_reward': np.mean(episode_rewards),
            'episode_rewards': episode_rewards
        }
    
    def save_models(self, base_path: str) -> None:
        self.dqn_agent.save(os.path.join(base_path, 'dqn_agent.pkl'))
        self.ppo_agent.save(os.path.join(base_path, 'ppo_agent.pkl'))
    
    def load_models(self, base_path: str) -> None:
        dqn_path = os.path.join(base_path, 'dqn_agent.pkl')
        ppo_path = os.path.join(base_path, 'ppo_agent.pkl')
        
        if os.path.exists(dqn_path):
            self.dqn_agent = DQNAgent.load(dqn_path)
        
        if os.path.exists(ppo_path):
            self.ppo_agent = PPOAgent.load(ppo_path)


rl_decision_engine = RLDecisionEngine()
