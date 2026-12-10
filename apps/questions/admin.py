from django.contrib import admin

from .models import ProductQuestion


@admin.register(ProductQuestion)
class ProductQuestionAdmin(admin.ModelAdmin):
    list_display = ("question_short", "product", "user", "status", "has_answer", "answer_is_visible", "created_at")
    list_editable = ("status", "answer_is_visible")
    list_filter = ("status", "answer_is_visible", "created_at")
    search_fields = ("question", "answer", "product__name", "user__username")
    autocomplete_fields = ("product",)
    readonly_fields = ("user", "answered_by", "answered_at", "created_at")

    @admin.display(description="pregunta")
    def question_short(self, obj):
        return obj.question[:70]

    @admin.display(description="respondida", boolean=True)
    def has_answer(self, obj):
        return bool(obj.answer)

    def save_model(self, request, obj, form, change):
        if "answer" in form.changed_data:
            from django.utils import timezone

            obj.answered_by = request.user if obj.answer else None
            obj.answered_at = timezone.now() if obj.answer else None
        super().save_model(request, obj, form, change)
