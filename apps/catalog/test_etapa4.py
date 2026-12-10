"""Etapa 4 en catálogo: filtros (S01), relacionados (C02) y comparación (C04)."""
from django.test import TestCase
from django.urls import reverse

from apps.testing import make_category, make_variant


def names(response):
    return [p.name for p in response.context["page_obj"]]


class ListingFilterTests(TestCase):
    def setUp(self):
        self.cat = make_category("Labios")
        make_variant(stock=3, price="8.00", name="Bálsamo barato", category=self.cat)
        make_variant(stock=0, price="30.00", name="Bálsamo agotado", category=self.cat)
        make_variant(stock=2, price="55.00", name="Bálsamo lujo", category=self.cat)

    def test_price_range_availability_and_sort(self):
        url = reverse("catalog:shop")
        self.assertEqual(names(self.client.get(url, {"precio_min": "10", "precio_max": "40"})), ["Bálsamo agotado"])
        self.assertNotIn("Bálsamo agotado", names(self.client.get(url, {"disponible": "1"})))
        self.assertEqual(
            names(self.client.get(url, {"orden": "precio-desc"})),
            ["Bálsamo lujo", "Bálsamo agotado", "Bálsamo barato"],
        )

    def test_filters_work_inside_search_and_category(self):
        search = self.client.get(reverse("catalog:search"), {"q": "bálsamo", "precio_max": "10"})
        self.assertEqual(names(search), ["Bálsamo barato"])
        category = self.client.get(self.cat.get_absolute_url(), {"disponible": "1", "orden": "precio-asc"})
        self.assertEqual(names(category), ["Bálsamo barato", "Bálsamo lujo"])

    def test_invalid_values_show_message_and_do_not_break(self):
        url = reverse("catalog:shop")
        response = self.client.get(url, {"precio_min": "abc", "orden": "hack"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "debe ser un número")
        self.assertEqual(len(names(response)), 3)
        response = self.client.get(url, {"precio_min": "50", "precio_max": "10"})
        self.assertContains(response, "no puede ser mayor que el máximo")
        self.assertEqual(len(names(response)), 3)

    def test_pagination_keeps_filters(self):
        for i in range(13):
            make_variant(stock=1, price="9.00", name=f"Extra {i:02d}", category=self.cat)
        response = self.client.get(reverse("catalog:shop"), {"disponible": "1"})
        self.assertContains(response, "disponible=1&amp;page=2")


class RelatedProductsTests(TestCase):
    def test_manual_first_then_same_category_never_itself_or_inactive(self):
        lips = make_category("Labios")
        face = make_category("Rostro")
        main = make_variant(name="Principal", category=lips).product
        manual = make_variant(name="Manual", category=face).product
        sibling = make_variant(name="Hermano", category=lips).product
        hidden = make_variant(name="Oculto", category=lips).product
        hidden.is_active = False
        hidden.save()
        main.related_products.add(manual)
        page = self.client.get(main.get_absolute_url())
        related = [p.name for p in page.context["related_products"]]
        self.assertEqual(related[0], "Manual")
        self.assertIn("Hermano", related)
        self.assertNotIn("Principal", related)
        self.assertNotIn("Oculto", related)
        self.assertContains(page, "también te puede gustar")
        self.assertIsNotNone(sibling)


class CompareTests(TestCase):
    def setUp(self):
        self.lips = make_category("Labios")
        self.a = make_variant(name="Gloss A", category=self.lips, price="10.00").product
        self.b = make_variant(name="Gloss B", category=self.lips, price="12.00").product

    def add(self, product):
        return self.client.post(reverse("catalog:compare_add", args=[product.pk]), follow=True)

    def test_compare_same_category(self):
        self.add(self.a)
        self.add(self.b)
        page = self.client.get(reverse("catalog:compare"))
        self.assertEqual([p.name for p in page.context["products"]], ["Gloss A", "Gloss B"])
        self.assertContains(page, "comparar (2)")
        self.client.post(reverse("catalog:compare_remove", args=[self.a.pk]))
        self.assertEqual(len(self.client.get(reverse("catalog:compare")).context["products"]), 1)
        self.client.post(reverse("catalog:compare_clear"))
        self.assertContains(self.client.get(reverse("catalog:compare")), "Aún no agregaste productos")

    def test_rejects_other_category_and_limit(self):
        self.add(self.a)
        other = make_variant(name="Crema", category=make_category("Rostro")).product
        self.assertContains(self.add(other), "misma categoría")
        for i in range(4):
            self.add(make_variant(name=f"Gloss {i}", category=self.lips).product)
        self.assertEqual(len(self.client.session["compare_ids"]), 4)

    def test_inactive_products_drop_out(self):
        self.add(self.a)
        self.a.is_active = False
        self.a.save()
        self.assertEqual(self.client.get(reverse("catalog:compare")).context["products"], [])
        self.assertEqual(self.client.post(reverse("catalog:compare_add", args=[self.a.pk])).status_code, 404)


class CategoryCoverTests(TestCase):
    def test_cards_never_render_without_background(self):
        from apps.catalog.views import CATEGORY_FALLBACK_IMAGES

        make_category("Sin imagen")
        page = self.client.get(reverse("catalog:home"))
        categories = page.context["categories"]
        self.assertTrue(categories)
        for category in categories:
            self.assertTrue(category.cover_url)
            self.assertFalse(category.cover_is_own)
        self.assertIn(categories[0].cover_url, CATEGORY_FALLBACK_IMAGES)
        self.assertContains(page, "category-card is-fallback")
