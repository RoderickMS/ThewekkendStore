from django.contrib import admin

from .models import GiftWrapOption


@admin.register(GiftWrapOption)
class GiftWrapOptionAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "allows_message", "is_active", "order")
    list_editable = ("is_active", "order")
    list_filter = ("is_active", "allows_message")
    search_fields = ("name", "description")
