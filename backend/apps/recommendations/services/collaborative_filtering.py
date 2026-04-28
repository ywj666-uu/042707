import os
import numpy as np
import pandas as pd
from datetime import date, timedelta
from django.conf import settings
from django.db.models import Count, Sum, Avg, Q
from ..models import (
    UserPreference, SpaceRating, Recommendation, 
    UserSimilarity, SpaceSimilarity, RecommendationFeedback
)
from apps.customers.models import Customer
from apps.spaces.models import Space
from apps.bookings.models import Booking


class CollaborativeFilteringService:
    def __init__(self):
        self.user_item_matrix = None
        self.user_ids = []
        self.space_ids = []
    
    def build_user_item_matrix(self, tenant=None):
        bookings = Booking.objects.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED]
        )
        
        if tenant:
            bookings = bookings.filter(space__site__tenant=tenant)
        
        data = []
        for booking in bookings:
            if booking.customer:
                data.append({
                    'customer_id': booking.customer.id,
                    'space_id': booking.space.id,
                    'rating': self._calculate_implicit_rating(booking)
                })
        
        ratings = SpaceRating.objects.all()
        if tenant:
            ratings = ratings.filter(tenant=tenant)
        
        for rating in ratings:
            data.append({
                'customer_id': rating.customer.id,
                'space_id': rating.space.id,
                'rating': rating.rating
            })
        
        feedbacks = RecommendationFeedback.objects.filter(
            feedback_type__in=[
                RecommendationFeedback.FEEDBACK_TYPE_CLICK,
                RecommendationFeedback.FEEDBACK_TYPE_BOOK,
                RecommendationFeedback.FEEDBACK_TYPE_LIKE
            ]
        )
        if tenant:
            feedbacks = feedbacks.filter(tenant=tenant)
        
        for feedback in feedbacks:
            data.append({
                'customer_id': feedback.customer.id,
                'space_id': feedback.space.id,
                'rating': feedback.feedback_value * 5
            })
        
        if not data:
            return None, [], []
        
        df = pd.DataFrame(data)
        
        user_item_df = df.pivot_table(
            index='customer_id',
            columns='space_id',
            values='rating',
            aggfunc='mean'
        ).fillna(0)
        
        self.user_item_matrix = user_item_df.values
        self.user_ids = list(user_item_df.index)
        self.space_ids = list(user_item_df.columns)
        
        return self.user_item_matrix, self.user_ids, self.space_ids
    
    def _calculate_implicit_rating(self, booking):
        base_rating = 3.0
        
        if booking.total_amount > 0:
            amount_factor = min(booking.total_amount / 5000, 1.0)
            base_rating += amount_factor
        
        if booking.customer:
            customer_bookings = Booking.objects.filter(
                customer=booking.customer,
                space=booking.space,
                status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED]
            ).count()
            frequency_factor = min(customer_bookings * 0.2, 1.0)
            base_rating += frequency_factor
        
        duration_hours = booking.get_duration_hours()
        if duration_hours > 4:
            base_rating += 0.5
        
        return min(base_rating, 5.0)
    
    def calculate_user_similarity(self, user_item_matrix=None):
        if user_item_matrix is None:
            user_item_matrix = self.user_item_matrix
        
        if user_item_matrix is None or len(user_item_matrix) == 0:
            return []
        
        norm = np.linalg.norm(user_item_matrix, axis=1, keepdims=True)
        norm[norm == 0] = 1
        normalized = user_item_matrix / norm
        
        cosine_sim = np.dot(normalized, normalized.T)
        
        return cosine_sim
    
    def calculate_jaccard_similarity(self, user_item_matrix=None):
        if user_item_matrix is None:
            user_item_matrix = self.user_item_matrix
        
        if user_item_matrix is None or len(user_item_matrix) == 0:
            return []
        
        binary_matrix = (user_item_matrix > 0).astype(int)
        
        n_users = binary_matrix.shape[0]
        jaccard_sim = np.zeros((n_users, n_users))
        
        for i in range(n_users):
            for j in range(i, n_users):
                if i == j:
                    jaccard_sim[i, j] = 1.0
                else:
                    intersection = np.sum(binary_matrix[i] & binary_matrix[j])
                    union = np.sum(binary_matrix[i] | binary_matrix[j])
                    if union > 0:
                        jaccard_sim[i, j] = intersection / union
                        jaccard_sim[j, i] = jaccard_sim[i, j]
        
        return jaccard_sim
    
    def find_similar_users(self, customer_id, top_n=10, tenant=None):
        if self.user_item_matrix is None:
            self.build_user_item_matrix(tenant)
        
        if self.user_item_matrix is None or customer_id not in self.user_ids:
            return []
        
        user_idx = self.user_ids.index(customer_id)
        
        cosine_sim = self.calculate_user_similarity()
        jaccard_sim = self.calculate_jaccard_similarity()
        
        combined_sim = (cosine_sim + jaccard_sim) / 2
        
        similarities = []
        for i, sim in enumerate(combined_sim[user_idx]):
            if i != user_idx and sim > 0:
                similarities.append({
                    'customer_id': self.user_ids[i],
                    'cosine_similarity': float(cosine_sim[user_idx, i]),
                    'jaccard_similarity': float(jaccard_sim[user_idx, i]),
                    'similarity_score': float(sim)
                })
        
        similarities.sort(key=lambda x: x['similarity_score'], reverse=True)
        return similarities[:top_n]
    
    def user_based_recommendation(self, customer_id, top_n=10, tenant=None):
        similar_users = self.find_similar_users(customer_id, top_n=20, tenant=tenant)
        
        if not similar_users:
            return []
        
        if self.user_item_matrix is None:
            self.build_user_item_matrix(tenant)
        
        if customer_id not in self.user_ids:
            return []
        
        user_idx = self.user_ids.index(customer_id)
        user_ratings = self.user_item_matrix[user_idx]
        
        scores = {}
        total_sim = 0
        
        for sim_user in similar_users:
            sim_idx = self.user_ids.index(sim_user['customer_id'])
            sim_score = sim_user['similarity_score']
            
            sim_user_ratings = self.user_item_matrix[sim_idx]
            
            for space_idx, rating in enumerate(sim_user_ratings):
                if rating > 0 and user_ratings[space_idx] == 0:
                    space_id = self.space_ids[space_idx]
                    
                    if space_id not in scores:
                        scores[space_id] = 0
                    
                    scores[space_id] += rating * sim_score
            
            total_sim += sim_score
        
        if total_sim > 0:
            for space_id in scores:
                scores[space_id] /= total_sim
        
        recommendations = []
        for space_id, score in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_n]:
            try:
                space = Space.objects.get(id=space_id)
                recommendations.append({
                    'space': space,
                    'score': score,
                    'recommendation_type': Recommendation.RECOMMENDATION_TYPE_COLLABORATIVE,
                    'reason': '基于相似用户的预订偏好推荐'
                })
            except Space.DoesNotExist:
                continue
        
        return recommendations
    
    def calculate_space_similarity(self, tenant=None):
        spaces = Space.objects.filter(is_active=True)
        if tenant:
            spaces = spaces.filter(site__tenant=tenant)
        
        space_list = list(spaces)
        n_spaces = len(space_list)
        
        if n_spaces < 2:
            return None, [], []
        
        content_sim = np.zeros((n_spaces, n_spaces))
        
        for i in range(n_spaces):
            for j in range(i, n_spaces):
                if i == j:
                    content_sim[i, j] = 1.0
                else:
                    sim = self._calculate_content_similarity(space_list[i], space_list[j])
                    content_sim[i, j] = sim
                    content_sim[j, i] = sim
        
        return content_sim, [s.id for s in space_list], space_list
    
    def _calculate_content_similarity(self, space1, space2):
        score = 0.0
        total_weight = 0.0
        
        if space1.space_type == space2.space_type:
            score += 0.3
        total_weight += 0.3
        
        if space1.site == space2.site:
            score += 0.2
        total_weight += 0.2
        
        if space1.floor == space2.floor:
            score += 0.1
        total_weight += 0.1
        
        if space1.hourly_rate and space2.hourly_rate:
            price_diff = abs(space1.hourly_rate - space2.hourly_rate)
            price_max = max(space1.hourly_rate, space2.hourly_rate)
            if price_max > 0:
                price_sim = 1 - (price_diff / price_max)
                score += price_sim * 0.2
        total_weight += 0.2
        
        if space1.amenities and space2.amenities:
            amenities1 = set(space1.amenities)
            amenities2 = set(space2.amenities)
            if amenities1 and amenities2:
                intersection = len(amenities1 & amenities2)
                union = len(amenities1 | amenities2)
                if union > 0:
                    amenity_sim = intersection / union
                    score += amenity_sim * 0.2
        total_weight += 0.2
        
        return score / total_weight if total_weight > 0 else 0.0
    
    def item_based_recommendation(self, customer_id, top_n=10, tenant=None):
        try:
            customer = Customer.objects.get(id=customer_id)
        except Customer.DoesNotExist:
            return []
        
        customer_bookings = Booking.objects.filter(
            customer=customer,
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED]
        ).order_by('-start_time')[:10]
        
        if not customer_bookings:
            return []
        
        booked_space_ids = set(b.space.id for b in customer_bookings)
        
        content_sim, space_ids, space_list = self.calculate_space_similarity(tenant)
        
        if content_sim is None:
            return []
        
        scores = {}
        
        for booking in customer_bookings:
            if booking.space.id in space_ids:
                space_idx = space_ids.index(booking.space.id)
                
                for i, sim in enumerate(content_sim[space_idx]):
                    if sim > 0 and space_ids[i] not in booked_space_ids:
                        space_id = space_ids[i]
                        
                        if space_id not in scores:
                            scores[space_id] = 0
                        
                        scores[space_id] += sim
        
        recommendations = []
        for space_id, score in sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_n]:
            try:
                space = Space.objects.get(id=space_id)
                recommendations.append({
                    'space': space,
                    'score': score,
                    'recommendation_type': Recommendation.RECOMMENDATION_TYPE_CONTENT_BASED,
                    'reason': '基于您预订过的相似空间推荐'
                })
            except Space.DoesNotExist:
                continue
        
        return recommendations
    
    def hybrid_recommendation(self, customer_id, top_n=10, tenant=None):
        user_based = self.user_based_recommendation(customer_id, top_n=top_n * 2, tenant=tenant)
        item_based = self.item_based_recommendation(customer_id, top_n=top_n * 2, tenant=tenant)
        
        all_scores = {}
        
        for rec in user_based:
            space_id = rec['space'].id
            if space_id not in all_scores:
                all_scores[space_id] = {
                    'space': rec['space'],
                    'user_score': rec['score'],
                    'item_score': 0,
                    'reason': []
                }
            else:
                all_scores[space_id]['user_score'] = rec['score']
            all_scores[space_id]['reason'].append(rec['reason'])
        
        for rec in item_based:
            space_id = rec['space'].id
            if space_id not in all_scores:
                all_scores[space_id] = {
                    'space': rec['space'],
                    'user_score': 0,
                    'item_score': rec['score'],
                    'reason': []
                }
            else:
                all_scores[space_id]['item_score'] = rec['score']
            all_scores[space_id]['reason'].append(rec['reason'])
        
        recommendations = []
        for space_id, data in all_scores.items():
            combined_score = data['user_score'] * 0.6 + data['item_score'] * 0.4
            recommendations.append({
                'space': data['space'],
                'score': combined_score,
                'recommendation_type': Recommendation.RECOMMENDATION_TYPE_HYBRID,
                'reason': '; '.join(data['reason'])
            })
        
        recommendations.sort(key=lambda x: x['score'], reverse=True)
        return recommendations[:top_n]
    
    def popularity_recommendation(self, top_n=10, tenant=None, space_type=None):
        thirty_days_ago = date.today() - timedelta(days=30)
        
        bookings = Booking.objects.filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN, Booking.STATUS_COMPLETED],
            start_time__date__gte=thirty_days_ago
        )
        
        if tenant:
            bookings = bookings.filter(space__site__tenant=tenant)
        
        if space_type:
            bookings = bookings.filter(space__space_type=space_type)
        
        space_counts = bookings.values('space').annotate(
            booking_count=Count('id'),
            total_amount=Sum('total_amount')
        ).order_by('-booking_count')
        
        recommendations = []
        for item in space_counts[:top_n]:
            try:
                space = Space.objects.get(id=item['space'])
                if space.is_active:
                    score = item['booking_count'] / max(1, space_counts[0]['booking_count'])
                    recommendations.append({
                        'space': space,
                        'score': score,
                        'recommendation_type': Recommendation.RECOMMENDATION_TYPE_POPULARITY,
                        'reason': f'热门推荐 - 近30天被预订{item["booking_count"]}次'
                    })
            except Space.DoesNotExist:
                continue
        
        return recommendations
    
    def get_personalized_recommendations(self, customer_id, top_n=10, tenant=None, 
                                          scenario=Recommendation.RECOMMENDATION_SCENARIO_PERSONAL,
                                          space_type=None, site_id=None,
                                          start_time=None, end_time=None):
        recommendations = []
        
        try:
            customer = Customer.objects.get(id=customer_id)
            
            hybrid_recs = self.hybrid_recommendation(customer_id, top_n=top_n, tenant=tenant)
            
            if hybrid_recs:
                recommendations = hybrid_recs
            else:
                user_based = self.user_based_recommendation(customer_id, top_n=top_n, tenant=tenant)
                if user_based:
                    recommendations = user_based
                else:
                    item_based = self.item_based_recommendation(customer_id, top_n=top_n, tenant=tenant)
                    if item_based:
                        recommendations = item_based
        except Customer.DoesNotExist:
            pass
        
        if not recommendations:
            recommendations = self.popularity_recommendation(top_n=top_n, tenant=tenant, space_type=space_type)
        
        filtered_recommendations = []
        for rec in recommendations:
            space = rec['space']
            
            if space_type and space.space_type != space_type:
                continue
            
            if site_id and space.site.id != site_id:
                continue
            
            if start_time and end_time:
                if not space.is_available_at(start_time, end_time):
                    continue
            
            filtered_recommendations.append(rec)
        
        return filtered_recommendations[:top_n]
    
    def get_similar_spaces(self, space_id, top_n=5, tenant=None,
                            include_content=True, include_collaborative=True):
        try:
            target_space = Space.objects.get(id=space_id)
        except Space.DoesNotExist:
            return []
        
        recommendations = []
        
        if include_content:
            content_sim, space_ids, space_list = self.calculate_space_similarity(tenant)
            
            if content_sim is not None and space_id in space_ids:
                space_idx = space_ids.index(space_id)
                
                for i, sim in enumerate(content_sim[space_idx]):
                    if i != space_idx and sim > 0:
                        recommendations.append({
                            'space': space_list[i],
                            'score': sim,
                            'similarity_type': 'content',
                            'reason': '内容相似'
                        })
        
        if include_collaborative:
            if self.user_item_matrix is None:
                self.build_user_item_matrix(tenant)
            
            if self.user_item_matrix is not None and space_id in self.space_ids:
                space_idx = self.space_ids.index(space_id)
                
                space_ratings = self.user_item_matrix[:, space_idx]
                
                user_correlations = np.zeros(self.user_item_matrix.shape[1])
                
                for other_space_idx in range(self.user_item_matrix.shape[1]):
                    if other_space_idx != space_idx:
                        other_ratings = self.user_item_matrix[:, other_space_idx]
                        
                        valid_indices = (space_ratings > 0) & (other_ratings > 0)
                        if np.sum(valid_indices) >= 2:
                            corr = np.corrcoef(space_ratings[valid_indices], other_ratings[valid_indices])[0, 1]
                            if not np.isnan(corr) and corr > 0:
                                try:
                                    other_space = Space.objects.get(id=self.space_ids[other_space_idx])
                                    recommendations.append({
                                        'space': other_space,
                                        'score': corr,
                                        'similarity_type': 'collaborative',
                                        'reason': '用户预订行为相似'
                                    })
                                except Space.DoesNotExist:
                                    continue
        
        seen_spaces = set()
        unique_recommendations = []
        for rec in sorted(recommendations, key=lambda x: x['score'], reverse=True):
            if rec['space'].id not in seen_spaces:
                seen_spaces.add(rec['space'].id)
                unique_recommendations.append(rec)
        
        return unique_recommendations[:top_n]
    
    def save_recommendations(self, customer, recommendations, scenario, tenant):
        today = date.today()
        
        for rank, rec in enumerate(recommendations, 1):
            Recommendation.objects.create(
                tenant=tenant,
                customer=customer,
                space=rec['space'],
                recommendation_type=rec['recommendation_type'],
                scenario=scenario,
                score=rec['score'],
                rank=rank,
                reason=rec.get('reason', ''),
                recommendation_date=today,
                expires_at=today + timedelta(days=7)
            )


collaborative_service = CollaborativeFilteringService()
