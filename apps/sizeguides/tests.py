from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.testing import make_category, make_user, make_variant

from .models import SizeGuide, SizeGuideEntry
from .services import guide_for_product, table_for_product


def formset_data(rows, prefix="medidas", initial=0):
    data = {f"{prefix}-TOTAL_FORMS": str(len(rows)), f"{prefix}-INITIAL_FORMS": str(initial),
            f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"}
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"{prefix}-{i}-{key}"] = value
    return data


def row(size, dimension, value, unit, order="0"):
    return {"size_label": size, "dimension": dimension, "value": value, "unit": unit, "order": order}


class SizeGuideDisplayTests(TestCase):
    def setUp(self):
        self.root = make_category("SkinCare")
        self.child = make_category("Labios", parent=self.root)
        self.variant = make_variant(category=self.child, attribute_name="Presentación", attribute_value="10 ml")
        self.product = self.variant.product

    def _guide(self, category, name="Guía", **extra):
        guide = SizeGuide.objects.create(name=name, category=category, **extra)
        SizeGuideEntry.objects.create(guide=guide, size_label="10 ml", dimension="Contenido", value=Decimal("10"), unit="ml")
        SizeGuideEntry.objects.create(guide=guide, size_label="10 ml", dimension="Alto", value=Decimal("8.5"), unit="cm", order=1)
        SizeGuideEntry.objects.create(guide=guide, size_label="30 ml", dimension="Contenido", value=Decimal("30"), unit="ml", order=2)
        return guide

    def test_parent_guide_applies_and_most_specific_wins(self):
        parent = self._guide(self.root, "General")
        self.assertEqual(guide_for_product(self.product), parent)
        child = self._guide(self.child, "Labios")
        self.assertEqual(guide_for_product(self.product), child)
        child.is_active = False
        child.save()
        self.assertEqual(guide_for_product(self.product), parent)

    def test_table_pivots_rows_and_highlights_available_size(self):
        self._guide(self.child)
        table = table_for_product(self.product, [self.variant])
        self.assertEqual(table.columns, [("Contenido", "ml"), ("Alto", "cm")])
        self.assertEqual([r["label"] for r in table.rows], ["10 ml", "30 ml"])
        self.assertEqual(table.rows[1]["cells"], [Decimal("30"), None])
        self.assertTrue(table.rows[0]["highlight"])
        self.assertFalse(table.rows[1]["highlight"])

    def test_product_detail_shows_guide_only_when_active(self):
        guide = self._guide(self.child, "Medidas de labiales")
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "guía de tallas y medidas")
        self.assertContains(page, "Medidas de labiales")
        self.assertContains(page, "Contenido")
        guide.is_active = False
        guide.save()
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), "Medidas de labiales")


class SizeGuidePanelTests(TestCase):
    def setUp(self):
        self.category = make_category("Ropa")
        self.client.force_login(make_user("admin1", role=User.Role.ADMIN))

    def _post(self, rows, url=None, **guide):
        data = {"name": "Tallas de camisetas", "category": self.category.pk, "description": "", "is_active": "on"}
        data.update(guide)
        data.update(formset_data(rows))
        return self.client.post(url or reverse("sizeguides_panel:create"), data)

    def test_permissions(self):
        self.client.force_login(make_user("cliente"))
        self.assertEqual(self.client.get(reverse("sizeguides_panel:list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("sizeguides_panel:create")).status_code, 403)

    def test_admin_creates_guide_with_entries(self):
        response = self._post([row("S", "Pecho", "88", "cm"), row("M", "Pecho", "94", "cm"), row("S", "Largo", "68", "cm")])
        self.assertRedirects(response, reverse("sizeguides_panel:list"))
        guide = SizeGuide.objects.get()
        self.assertEqual(guide.entries.count(), 3)
        self.assertContains(self.client.get(reverse("sizeguides_panel:list")), "Tallas de camisetas")

    def test_validation_rules(self):
        cases = [
            ([], "al menos una medida"),
            ([row("S", "Pecho", "88", "cm"), row("s", "pecho", "90", "cm")], "Ya registraste"),
            ([row("S", "Pecho", "88", "cm"), row("M", "Pecho", "37", "in")], "misma unidad"),
            ([row("S", "Pecho", "0", "cm")], "mayor o igual a 0"),
            ([row("S", "Pecho", "-5", "cm")], ""),
            ([row("S", "Pecho", "88", "yardas")], ""),
            ([row("", "Pecho", "88", "cm")], ""),
        ]
        for rows, text in cases:
            response = self._post(rows)
            self.assertEqual(response.status_code, 200, rows)
            if text:
                self.assertContains(response, text)
        self.assertFalse(SizeGuide.objects.exists())

    def test_one_active_guide_per_category(self):
        self._post([row("S", "Pecho", "88", "cm")])
        response = self._post([row("M", "Pecho", "94", "cm")], name="Otra guía")
        self.assertContains(response, "ya tiene la guía activa")
        response = self._post([row("M", "Pecho", "94", "cm")], name="Otra guía", is_active="")
        self.assertRedirects(response, reverse("sizeguides_panel:list"))
        inactive = SizeGuide.objects.get(name="Otra guía")
        self.client.post(reverse("sizeguides_panel:toggle", args=[inactive.pk]))
        inactive.refresh_from_db()
        self.assertFalse(inactive.is_active)

    def test_edit_and_delete_row(self):
        self._post([row("S", "Pecho", "88", "cm"), row("M", "Pecho", "94", "cm")])
        guide = SizeGuide.objects.get()
        entries = list(guide.entries.order_by("id"))
        rows = [
            {**row("S", "Pecho", "89", "cm"), "id": entries[0].pk, "guide": guide.pk},
            {**row("M", "Pecho", "94", "cm"), "id": entries[1].pk, "guide": guide.pk, "DELETE": "on"},
        ]
        data = {"name": guide.name, "category": self.category.pk, "is_active": "on"}
        data.update(formset_data(rows, initial=2))
        response = self.client.post(reverse("sizeguides_panel:edit", args=[guide.pk]), data)
        self.assertRedirects(response, reverse("sizeguides_panel:list"))
        self.assertEqual(list(guide.entries.values_list("value", flat=True)), [Decimal("89.00")])
