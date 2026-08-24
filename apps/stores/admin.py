"""
Admin configuration for the stores app.
"""
from django.contrib import admin
from django.utils.html import format_html

from .models import Store, StoreConfig, StoreMember


class StoreMemberInline(admin.TabularInline):
    model = StoreMember
    extra = 0
    readonly_fields = ("joined_at",)


class StoreConfigInline(admin.TabularInline):
    model = StoreConfig
    extra = 0


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "owner",
        "status",
        "is_active",
        "is_verified",
        "member_count_display",
        "created_at",
    )
    list_filter = ("status", "is_active", "is_verified", "currency")
    search_fields = ("name", "slug", "owner__email")
    readonly_fields = ("created_at", "updated_at")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [StoreMemberInline, StoreConfigInline]

    def member_count_display(self, obj):
        return obj.members.filter(is_active=True).count()

    member_count_display.short_description = "Members"


@admin.register(StoreMember)
class StoreMemberAdmin(admin.ModelAdmin):
    list_display = ("user", "store", "role", "is_active", "joined_at")
    list_filter = ("role", "is_active")
    search_fields = ("user__email", "store__name")


@admin.register(StoreConfig)
class StoreConfigAdmin(admin.ModelAdmin):
    list_display = ("store", "key", "value", "updated_at")
    search_fields = ("store__name", "key")
