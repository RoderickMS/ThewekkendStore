"""
Datos de demostración de la Etapa 5 (examen semestral).

    python manage.py seed_etapa5

Crea zonas de envío, empaques de regalo, guías de tallas para las
categorías existentes y algunas preguntas de clientes. Se puede ejecutar
varias veces: no duplica lo que ya existe.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Category, Product
from apps.giftwrap.models import GiftWrapOption
from apps.questions.models import ProductQuestion
from apps.shipping.models import ShippingZone
from apps.sizeguides.models import SizeGuide, SizeGuideEntry

ZONES = [
    ("Ciudad de Panamá", "Distritos de Panamá y San Miguelito.", "3.50", "45.00", "1 a 2 días hábiles", 1),
    ("Panamá Oeste y Colón", "Arraiján, La Chorrera, Colón y alrededores.", "5.00", "60.00", "2 a 3 días hábiles", 2),
    ("Interior del país", "Coclé, Herrera, Los Santos, Veraguas, Chiriquí y Bocas del Toro.", "7.50", None, "3 a 5 días hábiles", 3),
    ("Retiro en tienda", "Recoge tu pedido en nuestra tienda de Obarrio.", "0.00", None, "Listo en 24 horas", 4),
]

WRAPS = [
    ("Bolsa de regalo", "Bolsa de papel kraft con papel de seda y tarjeta.", "2.50", True, 1),
    ("Caja premium con lazo", "Caja rígida color crema con lazo de satín y tarjeta.", "6.00", True, 2),
    ("Envoltura ecológica", "Tela reutilizable estilo furoshiki, sin tarjeta.", "3.75", False, 3),
]

GUIDES = {
    "Rostro": (
        "Presentaciones de rostro",
        "Medidas aproximadas del envase. Las presentaciones resaltadas están disponibles para este producto.",
        [
            ("Mini", "Contenido", "10", "ml"), ("Mini", "Alto", "6.5", "cm"), ("Mini", "Diámetro", "2.4", "cm"),
            ("30ml", "Contenido", "30", "ml"), ("30ml", "Alto", "9.5", "cm"), ("30ml", "Diámetro", "3.2", "cm"),
            ("60ml", "Contenido", "60", "ml"), ("60ml", "Alto", "12.5", "cm"), ("60ml", "Diámetro", "3.8", "cm"),
        ],
    ),
    "Labios": (
        "Medidas de productos para labios",
        "El tubo estándar cabe en el estuche «Lip case».",
        [
            ("Tubo estándar", "Contenido", "10", "ml"), ("Tubo estándar", "Largo", "8.6", "cm"), ("Tubo estándar", "Peso", "14", "g"),
            ("Tubo mini", "Contenido", "4", "ml"), ("Tubo mini", "Largo", "5.8", "cm"), ("Tubo mini", "Peso", "6", "g"),
        ],
    ),
}

QUESTIONS = [
    # (producto, pregunta, estado, respuesta)
    ("Glazing milk", "¿Se puede usar todos los días o solo de noche?", "aprobada",
     "Puedes usarlo mañana y noche, después de limpiar el rostro y antes de tu crema."),
    ("Peptide lip treatment", "¿Sirve para labios muy resecos o agrietados?", "aprobada",
     "Sí. Sus péptidos y aceites ayudan a reparar la barrera; aplícalo varias veces al día."),
    ("Pocket blush", "¿El tono Piggy funciona en piel morena?", "aprobada", ""),
    ("Barrier butter", "¿Tiene fragancia? Tengo la piel sensible.", "pendiente", ""),
    ("Peptide lip tint", "¿Cuánto tiempo dura el color en los labios?", "pendiente", ""),
    ("Lip case", "Vendo cremas más baratas, escríbeme al privado.", "oculta", ""),
]


class Command(BaseCommand):
    help = "Carga datos de demostración de la Etapa 5 (envíos, empaques, guías y preguntas)."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, description, rate, free_over, days, order in ZONES:
            ShippingZone.objects.get_or_create(
                name=name,
                defaults=dict(description=description, rate=Decimal(rate), estimated_days=days, order=order,
                              free_over=Decimal(free_over) if free_over else None),
            )
        for name, description, price, allows_message, order in WRAPS:
            GiftWrapOption.objects.get_or_create(
                name=name, defaults=dict(description=description, price=Decimal(price), allows_message=allows_message, order=order)
            )

        guides = 0
        for category_name, (guide_name, description, rows) in GUIDES.items():
            category = Category.objects.filter(name=category_name).first()
            if category is None or SizeGuide.objects.filter(category=category).exists():
                continue
            guide = SizeGuide.objects.create(name=guide_name, category=category, description=description)
            SizeGuideEntry.objects.bulk_create(
                SizeGuideEntry(guide=guide, size_label=s, dimension=d, value=Decimal(v), unit=u, order=i)
                for i, (s, d, v, u) in enumerate(rows)
            )
            guides += 1

        customers = list(User.objects.filter(role=User.Role.CLIENTE, is_active=True).order_by("pk")[:2])
        admin = User.objects.filter(role=User.Role.ADMIN).first() or User.objects.filter(is_superuser=True).first()
        questions = 0
        for i, (product_name, text, status, answer) in enumerate(QUESTIONS):
            product = Product.objects.filter(name=product_name).first()
            if product is None or not customers or ProductQuestion.objects.filter(product=product, question=text).exists():
                continue
            ProductQuestion.objects.create(
                product=product, user=customers[i % len(customers)], question=text, status=status, answer=answer,
                answered_by=admin if answer else None, answered_at=timezone.now() if answer else None,
            )
            questions += 1

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {ShippingZone.objects.count()} zonas, {GiftWrapOption.objects.count()} empaques, "
            f"{guides} guías nuevas y {questions} preguntas nuevas."
        ))
