"""
Admin configuration for the reviews app.
"""
from django.contrib import admin

from .models import Review, ReviewVote


class ReviewVoteInline(admin.TabularInline):
    model = ReviewVote
    extra = 0
    readonly_fields = ("user", "vote_type", "created_at")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "is_approved", "is_verified", "helpful_count", "created_at")
    list_filter = ("is_approved", "is_verified", "rating")
    search_fields = ("product__name", "user__email", "title", "body")
    actions = ["approve_reviews", "reject_reviews"]
    inlines = [ReviewVoteInline]

    def approve_reviews(self, request, queryset):
        queryset.update(is_approved=True)
    approve_reviews.short_description = "Approve selected reviews"

    def reject_reviews(self, request, queryset):
        queryset.update(is_approved=False)
    reject_reviews.short_description = "Reject selected reviews"
