from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "is_visible", "created_at")
    list_filter = ("is_visible", "rating")
    search_fields = ("product__name", "user__username", "comment")
    list_editable = ("is_visible",)
    readonly_fields = ("product", "user", "rating", "comment", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False
