from django.contrib import admin

from .models import Coupon, SavedCoupon
from .services import _active_uses


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "discount_type",
        "value",
        "min_order_total",
        "valid_from",
        "valid_until",
        "uses_display",
        "max_uses",
        "is_active",
    )
    list_filter = ("is_active", "discount_type")
    search_fields = ("code", "description")

    @admin.display(description="usos vigentes")
    def uses_display(self, obj):
        return _active_uses(obj)


@admin.register(SavedCoupon)
class SavedCouponAdmin(admin.ModelAdmin):
    list_display = ("coupon", "user", "saved_at")
    list_filter = ("coupon",)
    search_fields = ("coupon__code", "user__username")
