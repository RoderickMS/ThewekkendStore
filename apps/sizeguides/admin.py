from django.contrib import admin

from .forms import BaseEntryFormSet, SizeGuideEntryForm, SizeGuideForm
from .models import SizeGuide, SizeGuideEntry


class SizeGuideEntryInline(admin.TabularInline):
    model = SizeGuideEntry
    form = SizeGuideEntryForm
    formset = BaseEntryFormSet
    extra = 1


@admin.register(SizeGuide)
class SizeGuideAdmin(admin.ModelAdmin):
    form = SizeGuideForm
    list_display = ("name", "category", "is_active", "updated_at")
    list_filter = ("is_active", "category")
    search_fields = ("name", "category__name")
    inlines = [SizeGuideEntryInline]
