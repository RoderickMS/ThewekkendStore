from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Category, Product, ProductVariant
from apps.coupons.models import Coupon
from apps.inventory.models import StockMovement
from apps.reviews.models import Review
from apps.testing import make_category, make_user, make_variant

from .forms import MovementForm


def product_payload(category, variants=(), images=0, **overrides):
    """POST del formulario de producto con sus dos formsets."""
    data = {
        "name": "Sérum Glaze",
        "category": str(category.pk),
        "short_description": "Brillo y humectación",
        "description": "",
        "base_price": "24.50",
        "low_stock_threshold": "3",
        "is_active": "on",
        "variantes-TOTAL_FORMS": str(len(variants)),
        "variantes-INITIAL_FORMS": str(sum(1 for v in variants if v.get("id"))),
        "variantes-MIN_NUM_FORMS": "0",
        "variantes-MAX_NUM_FORMS": "1000",
        "imagenes-TOTAL_FORMS": str(images),
        "imagenes-INITIAL_FORMS": "0",
        "imagenes-MIN_NUM_FORMS": "0",
        "imagenes-MAX_NUM_FORMS": "12",
    }
    for i, variant in enumerate(variants):
        for key, value in variant.items():
            data[f"variantes-{i}-{key}"] = value
    data.update(overrides)
    return data


class AccessTests(TestCase):
    def test_only_admins_can_use_the_panel(self):
        variant = make_variant()
        urls = [
            reverse("backoffice:category_list"),
            reverse("backoffice:category_create"),
            reverse("backoffice:product_list"),
            reverse("backoffice:product_create"),
            reverse("backoffice:product_edit", args=[variant.product_id]),
            reverse("backoffice:movement_list"),
            reverse("backoffice:movement_create"),
            reverse("backoffice:coupon_list"),
            reverse("backoffice:review_list"),
        ]
        self.client.force_login(make_user("cliente"))
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(
            self.client.post(reverse("backoffice:product_toggle", args=[variant.product_id])).status_code, 403
        )
        self.client.logout()
        self.assertEqual(self.client.get(urls[0]).status_code, 302)

        self.client.force_login(make_user("jefa", role=User.Role.ADMIN))
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)


class AdminTestCase(TestCase):
    def setUp(self):
        self.admin = make_user("admin1", role=User.Role.ADMIN)
        self.client.force_login(self.admin)


class CategoryPanelTests(AdminTestCase):
    def test_create_subcategory_and_toggle(self):
        root = make_category("Cuidado facial")
        response = self.client.post(
            reverse("backoffice:category_create"),
            {"name": "  Sérums ", "parent": root.pk, "description": "", "order": "1", "is_active": "on"},
        )
        self.assertRedirects(response, reverse("backoffice:category_list"))
        child = Category.objects.get(name="Sérums")
        self.assertEqual((child.parent, child.slug), (root, "serums"))

        self.client.post(reverse("backoffice:category_toggle", args=[child.pk]))
        child.refresh_from_db()
        self.assertFalse(child.is_active)

    def test_rejects_equivalent_name_and_cycles(self):
        root = make_category("Labios")
        child = make_category("Bálsamos", parent=root)
        response = self.client.post(reverse("backoffice:category_create"), {"name": "LABIOS", "order": "0"})
        self.assertContains(response, "Ya existe la categoría")
        # Una categoría no puede colgar de sí misma ni de una hija suya.
        response = self.client.post(
            reverse("backoffice:category_edit", args=[root.pk]), {"name": "Labios", "parent": child.pk, "order": "0"}
        )
        self.assertEqual(response.status_code, 200)
        root.refresh_from_db()
        self.assertIsNone(root.parent)

    def test_rename_keeps_public_url(self):
        category = make_category("Rostro")
        self.client.post(reverse("backoffice:category_edit", args=[category.pk]), {"name": "Rostro y cuello", "order": "0", "is_active": "on"})
        category.refresh_from_db()
        self.assertEqual((category.name, category.slug), ("Rostro y cuello", "rostro"))


class ProductPanelTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        self.category = make_category("Rostro")

    def test_create_product_with_variant_registers_initial_stock_movement(self):
        response = self.client.post(
            reverse("backoffice:product_create"),
            product_payload(
                self.category,
                variants=[{"sku": "glz 30", "attribute_name": "Presentación", "attribute_value": "30 ml", "is_active": "on", "initial_stock": "12"}],
            ),
        )
        product = Product.objects.get(name="Sérum Glaze")
        self.assertRedirects(response, reverse("backoffice:product_edit", args=[product.pk]))
        variant = product.variants.get()
        self.assertEqual((variant.sku, variant.stock_quantity), ("GLZ-30", 12))
        movement = StockMovement.objects.get(variant=variant)
        self.assertEqual(
            (movement.movement_type, movement.quantity, movement.stock_after, movement.responsible),
            (StockMovement.MovementType.ENTRADA, 12, 12, self.admin),
        )

    def test_product_needs_a_variant_and_valid_price(self):
        response = self.client.post(reverse("backoffice:product_create"), product_payload(self.category))
        self.assertContains(response, "Agrega al menos una variante")
        response = self.client.post(
            reverse("backoffice:product_create"),
            product_payload(self.category, variants=[{"sku": "A1", "is_active": "on"}], base_price="0"),
        )
        self.assertContains(response, "mayor que 0")
        self.assertFalse(Product.objects.exists())

    def test_duplicate_sku_and_attribute_are_rejected(self):
        ProductVariant.objects.filter(pk=make_variant().pk).update(sku="EXISTE-1")
        payload = product_payload(
            self.category,
            variants=[
                {"sku": "existe-1", "attribute_name": "Presentación", "attribute_value": "30 ml", "is_active": "on"},
            ],
        )
        self.assertContains(self.client.post(reverse("backoffice:product_create"), payload), "ya lo usa otra variante")
        payload = product_payload(
            self.category,
            variants=[
                {"sku": "N-1", "attribute_name": "Presentación", "attribute_value": "30 ml", "is_active": "on"},
                {"sku": "N-2", "attribute_name": "presentación", "attribute_value": "30 ML", "is_active": "on"},
            ],
        )
        self.assertContains(self.client.post(reverse("backoffice:product_create"), payload), "mismo atributo")
        self.assertFalse(Product.objects.filter(name="Sérum Glaze").exists())

    def test_editing_existing_variant_cannot_change_stock(self):
        variant = make_variant(stock=4, category=self.category, name="Bálsamo")
        product = variant.product
        payload = product_payload(
            self.category,
            name="Bálsamo",
            variants=[
                {
                    "id": str(variant.pk),
                    "product": str(product.pk),
                    "sku": variant.sku,
                    "attribute_name": "Presentación",
                    "attribute_value": "Único",
                    "is_active": "",  # se desactiva
                    "stock_quantity": "999",  # campo ajeno al formulario: se ignora
                }
            ],
        )
        response = self.client.post(reverse("backoffice:product_edit", args=[product.pk]), payload)
        self.assertRedirects(response, reverse("backoffice:product_edit", args=[product.pk]))
        variant.refresh_from_db()
        self.assertEqual(variant.stock_quantity, 4)
        self.assertFalse(variant.is_active)

        payload["variantes-0-initial_stock"] = "10"
        response = self.client.post(reverse("backoffice:product_edit", args=[product.pk]), payload)
        self.assertContains(response, "registra un movimiento")

    def test_list_filters_and_toggle(self):
        visible = make_variant(category=self.category, name="Crema día").product
        hidden = make_variant(category=self.category, name="Crema noche").product
        hidden.is_active = False
        hidden.save()
        response = self.client.get(reverse("backoffice:product_list"), {"q": "crema", "estado": "inactivos"})
        self.assertContains(response, "Crema noche")
        self.assertNotContains(response, "Crema día")

        self.client.post(reverse("backoffice:product_toggle", args=[visible.pk]))
        visible.refresh_from_db()
        self.assertFalse(visible.is_active)


class MovementPanelTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        self.variant = make_variant(stock=5)

    def post(self, kind, quantity, reason="Conteo físico", **extra):
        return self.client.post(
            reverse("backoffice:movement_create"),
            {"variant": self.variant.pk, "movement_type": kind, "quantity": quantity, "reason": reason, **extra},
        )

    def test_entry_and_adjustment_update_stock_and_history(self):
        response = self.post("entrada", "10", reason="Pedido al proveedor", next=reverse("inventory:low_stock"))
        self.assertRedirects(response, reverse("inventory:low_stock"))
        self.post("ajuste", "-3", reason="Merma por daño")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 12)
        self.assertEqual(
            list(StockMovement.objects.order_by("pk").values_list("quantity", "stock_after", "responsible")),
            [(10, 15, self.admin.pk), (-3, 12, self.admin.pk)],
        )
        history = self.client.get(reverse("backoffice:movement_list"), {"tipo": "ajuste"})
        self.assertContains(history, "Merma por daño")
        self.assertNotContains(history, "Pedido al proveedor")

    def test_rules(self):
        cases = [
            ("entrada", "0", "no puede ser cero"),
            ("entrada", "-2", "usa un número positivo"),
            ("devolucion", "-1", "usa un número positivo"),
            ("ajuste", "-6", "no puede quedar negativo"),
            ("venta", "1", ""),  # las ventas solo las registra el sistema
        ]
        for kind, qty, text in cases:
            form = MovementForm({"variant": self.variant.pk, "movement_type": kind, "quantity": qty, "reason": "Motivo"})
            self.assertFalse(form.is_valid(), (kind, qty))
            if text:
                self.assertIn(text, str(form.errors))
        self.assertContains(self.post("ajuste", "-1", reason=" a  "), "Explica el motivo", status_code=200)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 5)
        self.assertFalse(StockMovement.objects.exists())

    def test_external_next_is_ignored(self):
        response = self.post("entrada", "1", next="https://evil.example.com/")
        self.assertRedirects(response, reverse("backoffice:movement_list"))

    def test_form_preselects_variant(self):
        response = self.client.get(reverse("backoffice:movement_create"), {"variante": self.variant.pk})
        self.assertContains(response, f'<option value="{self.variant.pk}" selected>')


class CouponPanelTests(AdminTestCase):
    def payload(self, **overrides):
        data = {
            "code": "finde 15",
            "description": "Fin de semana",
            "discount_type": "porcentaje",
            "value": "15",
            "min_order_total": "20",
            "valid_from": "2026-12-01T00:00",
            "valid_until": "2026-12-31T23:59",
            "max_uses": "100",
            "max_uses_per_user": "1",
            "is_active": "on",
        }
        data.update(overrides)
        return data

    def test_create_edit_toggle(self):
        response = self.client.post(reverse("backoffice:coupon_create"), self.payload())
        self.assertRedirects(response, reverse("backoffice:coupon_list"))
        coupon = Coupon.objects.get()
        self.assertEqual(coupon.code, "FINDE15")
        self.client.post(reverse("backoffice:coupon_edit", args=[coupon.pk]), self.payload(code="FINDE15", value="20"))
        coupon.refresh_from_db()
        self.assertEqual(coupon.value, Decimal("20"))
        self.client.post(reverse("backoffice:coupon_toggle", args=[coupon.pk]))
        coupon.refresh_from_db()
        self.assertFalse(coupon.is_active)

    def test_validation_reuses_model_rules(self):
        Coupon.objects.create(code="YAEXISTE", value=Decimal("5"))
        cases = [
            ({"code": "yaexiste"}, "Ya existe un cupón"),
            ({"code": "MAL$"}, "solo letras"),
            ({"value": "150"}, "entre 1 y 99"),
            ({"valid_until": "2026-11-01T00:00"}, "posterior a la inicial"),
            ({"max_uses": "0"}, ""),
        ]
        for overrides, text in cases:
            response = self.client.post(reverse("backoffice:coupon_create"), self.payload(**overrides))
            self.assertEqual(response.status_code, 200, overrides)
            if text:
                self.assertContains(response, text)
        self.assertEqual(Coupon.objects.count(), 1)

    def test_list_marks_expired(self):
        Coupon.objects.create(
            code="VIEJO", value=Decimal("5"), valid_from=timezone.now() - timedelta(days=10),
            valid_until=timezone.now() - timedelta(days=1),
        )
        self.assertContains(self.client.get(reverse("backoffice:coupon_list")), "vencido")


class ReviewPanelTests(AdminTestCase):
    def test_hide_and_show_review(self):
        variant = make_variant()
        review = Review.objects.create(product=variant.product, user=make_user("ana"), rating=2, comment="No me gustó")
        response = self.client.post(reverse("backoffice:review_toggle", args=[review.pk]))
        self.assertRedirects(response, reverse("backoffice:review_list"))
        review.refresh_from_db()
        self.assertFalse(review.is_visible)
        listing = self.client.get(reverse("backoffice:review_list"), {"estado": "ocultas", "estrellas": "2"})
        self.assertContains(listing, "No me gustó")
        self.assertNotContains(self.client.get(reverse("backoffice:review_list"), {"estado": "visibles"}), "No me gustó")
        self.assertEqual(self.client.get(reverse("backoffice:review_toggle", args=[review.pk])).status_code, 405)


class AdminLandingAndStorePreviewTests(TestCase):
    """El admin entra al panel; la tienda la recorre solo en «vista de cliente»."""

    def setUp(self):
        self.admin = make_user("jefa", role=User.Role.ADMIN)

    def test_admin_login_goes_to_panel_and_customer_to_store(self):
        response = self.client.post(reverse("accounts:login"), {"username": "jefa", "password": "pass12345!"})
        self.assertRedirects(response, reverse("catalog:panel_home"))
        self.client.logout()
        make_user("ana")
        response = self.client.post(reverse("accounts:login"), {"username": "ana", "password": "pass12345!"})
        self.assertRedirects(response, reverse("catalog:home"))

    def test_explicit_next_is_respected(self):
        target = reverse("backoffice:coupon_list")
        response = self.client.post(
            f"{reverse('accounts:login')}?next={target}", {"username": "jefa", "password": "pass12345!"}
        )
        self.assertRedirects(response, target)

    def test_home_redirects_admin_until_preview_is_enabled(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("catalog:home")), reverse("catalog:panel_home"))

        panel = self.client.get(reverse("catalog:panel_home"))
        self.assertContains(panel, "panel admin")
        self.assertContains(panel, reverse("backoffice:preview_start"))
        self.assertNotContains(panel, "brilla este finde")  # sin el pie de la tienda

        self.assertRedirects(self.client.get(reverse("backoffice:preview_start")), reverse("catalog:home"))
        home = self.client.get(reverse("catalog:home"))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, "vista de cliente")
        self.assertContains(home, reverse("backoffice:preview_stop"))

        self.assertRedirects(self.client.get(reverse("backoffice:preview_stop")), reverse("catalog:panel_home"))
        self.assertRedirects(self.client.get(reverse("catalog:home")), reverse("catalog:panel_home"))

    def test_preview_can_open_a_specific_page_but_not_external_sites(self):
        self.client.force_login(self.admin)
        product = make_variant().product
        url = product.get_absolute_url()
        self.assertRedirects(
            self.client.get(reverse("backoffice:preview_start"), {"next": url}), url, fetch_redirect_response=False
        )
        response = self.client.get(reverse("backoffice:preview_start"), {"next": "https://evil.example.com/"})
        self.assertRedirects(response, reverse("catalog:home"))

    def test_customers_and_guests_are_not_affected(self):
        self.assertEqual(self.client.get(reverse("catalog:home")).status_code, 200)
        self.client.force_login(make_user("ana"))
        home = self.client.get(reverse("catalog:home"))
        self.assertEqual(home.status_code, 200)
        self.assertNotContains(home, "vista de cliente")
        self.assertEqual(self.client.get(reverse("backoffice:preview_start")).status_code, 403)


class VariantRowsTests(AdminTestCase):
    """Caso reportado: al editar un producto con una sola variante, la fila
    nueva venía precargada con «Presentación / Único» y parecía obligatoria."""

    def setUp(self):
        super().setUp()
        self.variant = make_variant(stock=40, name="Spot case")
        self.variant.attribute_name, self.variant.attribute_value = "Presentación", "Único"
        self.variant.save()
        self.product = self.variant.product
        self.url = reverse("backoffice:product_edit", args=[self.product.pk])

    def existing_row(self):
        return {
            "id": str(self.variant.pk),
            "product": str(self.product.pk),
            "sku": self.variant.sku,
            "attribute_name": "Presentación",
            "attribute_value": "Único",
            "is_active": "on",
        }

    def test_edit_page_has_no_extra_empty_variant_row(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="variantes-TOTAL_FORMS" value="1"')

    def test_product_with_single_variant_saves_and_blank_new_row_is_ignored(self):
        payload = product_payload(
            self.product.category,
            name="Spot case",
            variants=[self.existing_row(), {"sku": "", "attribute_name": "", "attribute_value": "", "is_active": "on"}],
        )
        self.assertRedirects(self.client.post(self.url, payload), self.url)
        self.assertEqual(self.product.variants.count(), 1)

    def test_duplicate_new_variant_shows_clear_message(self):
        payload = product_payload(
            self.product.category,
            name="Spot case",
            variants=[self.existing_row(), {"sku": "SCM-002", "attribute_name": "", "attribute_value": "", "is_active": "on"}],
        )
        response = self.client.post(self.url, payload)
        self.assertContains(response, "mismo atributo y valor")
        self.assertContains(response, "Presentación: Único")
        self.assertNotContains(response, "dato duplicado")  # mensaje genérico de Django
        self.assertEqual(self.product.variants.count(), 1)

    def test_second_variant_with_distinct_value_is_created(self):
        payload = product_payload(
            self.product.category,
            name="Spot case",
            variants=[self.existing_row(), {"sku": "SCM-002", "attribute_name": "", "attribute_value": "Grande", "is_active": "on", "initial_stock": "5"}],
        )
        self.assertRedirects(self.client.post(self.url, payload), self.url)
        new = self.product.variants.get(sku="SCM-002")
        self.assertEqual((new.attribute_name, new.attribute_value, new.stock_quantity), ("Presentación", "Grande", 5))

    def test_new_product_with_blank_attributes_uses_unico(self):
        category = make_category("Accesorios")
        response = self.client.post(
            reverse("backoffice:product_create"),
            product_payload(category, name="Neceser", variants=[{"sku": "NEC-1", "attribute_name": "", "attribute_value": "", "is_active": "on"}]),
        )
        product = Product.objects.get(name="Neceser")
        self.assertRedirects(response, reverse("backoffice:product_edit", args=[product.pk]))
        self.assertEqual(product.variants.get().label, "Presentación: Único")
