"""
S06 — Favoritos / lista de deseos (Etapa 4).

Guarda productos para consultarlos después. Es solo una referencia: no
reserva ni descuenta inventario.
"""
from django.conf import settings
from django.db import models


class WishlistItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="wishlist", on_delete=models.CASCADE, verbose_name="cliente"
    )
    product = models.ForeignKey(
        "catalog.Product", related_name="wishlisted_by", on_delete=models.CASCADE, verbose_name="producto"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "favorito"
        verbose_name_plural = "favoritos"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="unique_wishlist_product")
        ]

    def __str__(self):
        return f"{self.user} ♥ {self.product}"
