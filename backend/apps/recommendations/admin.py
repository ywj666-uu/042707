from django.contrib import admin
from .models import UserPreference, SpaceRating, Recommendation, UserSimilarity, SpaceSimilarity, RecommendationFeedback


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'tenant', 'explicit_preferences', 'booking_frequency', 'last_updated', 'created_at')
    list_filter = ('explicit_preferences', 'last_updated', 'created_at')
    search_fields = ('customer__name',)
    readonly_fields = ('created_at', 'last_updated')


@admin.register(SpaceRating)
class SpaceRatingAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'space', 'rating', 'is_verified', 'is_anonymous', 'helpful_count', 'rated_at')
    list_filter = ('rating', 'is_verified', 'is_anonymous', 'rated_at')
    search_fields = ('customer__name', 'space__name', 'comment')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'rated_at'


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'space', 'recommendation_type', 'scenario', 'score', 'rank', 'was_clicked', 'was_booked', 'recommendation_date')
    list_filter = ('recommendation_type', 'scenario', 'was_clicked', 'was_booked', 'recommendation_date')
    search_fields = ('customer__name', 'space__name', 'reason')
    readonly_fields = ('created_at',)
    date_hierarchy = 'recommendation_date'


@admin.register(UserSimilarity)
class UserSimilarityAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer1', 'customer2', 'similarity_score', 'cosine_similarity', 'calculated_at')
    list_filter = ('calculated_at',)
    search_fields = ('customer1__name', 'customer2__name')
    readonly_fields = ('calculated_at',)


@admin.register(SpaceSimilarity)
class SpaceSimilarityAdmin(admin.ModelAdmin):
    list_display = ('id', 'space1', 'space2', 'similarity_score', 'content_similarity', 'space_type_match', 'site_match', 'calculated_at')
    list_filter = ('space_type_match', 'site_match', 'calculated_at')
    search_fields = ('space1__name', 'space2__name')
    readonly_fields = ('calculated_at',)


@admin.register(RecommendationFeedback)
class RecommendationFeedbackAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'space', 'feedback_type', 'feedback_value', 'created_at')
    list_filter = ('feedback_type', 'created_at')
    search_fields = ('customer__name', 'space__name', 'comment')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'
