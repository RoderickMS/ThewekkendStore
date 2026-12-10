"""
S02 — Comprobante del pedido en PDF (Etapa 4).

Solo existe para pedidos con pago confirmado (`Order.has_receipt`). Incluye
número de pedido, cliente, dirección, productos, descuento, total y la
referencia del pago en PayPal Sandbox. Todo sale de la copia guardada en el
pedido, así que el comprobante no cambia si el producto se edita después.
"""
from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

INK = colors.HexColor("#2f211d")
LINE = colors.HexColor("#cfc5bf")
PAPER = colors.HexColor("#f4f1ef")


def _money(value) -> str:
    return f"${value:,.2f}"


def _p(text, style):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def build_receipt_pdf(order) -> bytes:
    payment = order.payment
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Comprobante {order.number}",
        author="The Weekend Store",
    )
    styles = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=colors.HexColor("#6b5a54"))
    title = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22)
    label = ParagraphStyle("label", parent=small, fontName="Helvetica-Bold")
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)

    local = timezone.localtime
    story = [
        _p("THE WEEKEND STORE", label),
        Spacer(1, 2 * mm),
        _p("Comprobante de pago", title),
        _p(f"Pedido {order.number}", base),
        Spacer(1, 6 * mm),
    ]

    customer = order.user.get_full_name() or order.user.username
    paid_at = local(payment.paid_at).strftime("%d/%m/%Y %H:%M") if payment.paid_at else "—"
    info = Table(
        [
            [_p("CLIENTE", label), _p("ENTREGA", label), _p("PAGO", label)],
            [
                _p(f"{customer}\n{order.user.email}", base),
                _p(f"{order.shipping_name}\n{order.shipping_address}"
                   + (f"\nTel. {order.shipping_phone}" if order.shipping_phone else ""), base),
                _p(f"{payment.provider_label}\nRef. {payment.reference}\nFecha: {paid_at}\n"
                   f"Estado: {payment.get_status_display()}", base),
            ],
        ],
        colWidths=[58 * mm, 58 * mm, 58 * mm],
    )
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, 0), 2)]))
    story += [info, Spacer(1, 8 * mm)]

    label_right = ParagraphStyle("label_right", parent=label, alignment=TA_RIGHT)
    rows = [[_p("PRODUCTO", label), _p("PRECIO", label_right), _p("CANT.", label_right), _p("SUBTOTAL", label_right)]]
    for item in order.items.all():
        name = item.product_name + (f"\n{item.variant_label}" if item.variant_label else "")
        rows.append([_p(name, base), _p(_money(item.unit_price), right), _p(item.quantity, right), _p(_money(item.subtotal), right)])
    rows.append(["", "", _p("Subtotal", right), _p(_money(order.subtotal), right)])
    if order.discount:
        rows.append(["", "", _p(f"Descuento {order.coupon_code}", right), _p("-" + _money(order.discount), right)])
    if order.shipping_zone_name:  # Etapa 5
        shipping = _money(order.shipping_cost) if order.shipping_cost else "Gratis"
        rows.append(["", "", _p(f"Envío ({order.shipping_zone_name})", right), _p(shipping, right)])
    if order.gift_wrap_name:
        rows.append(["", "", _p(f"Empaque: {order.gift_wrap_name}", right), _p(_money(order.gift_wrap_cost), right)])
    rows.append(["", "", Paragraph("<b>TOTAL USD</b>", right), Paragraph(f"<b>{_money(order.total)}</b>", right)])

    items = Table(rows, colWidths=[90 * mm, 28 * mm, 26 * mm, 30 * mm], repeatRows=1)
    items_count = order.items.count()
    items.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
                ("LINEBELOW", (0, 1), (-1, items_count), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("BACKGROUND", (2, -1), (-1, -1), PAPER),
            ]
        )
    )
    story += [items, Spacer(1, 10 * mm)]

    if order.gift_message:
        story += [_p("MENSAJE DE REGALO", label), _p(order.gift_message, base), Spacer(1, 6 * mm)]

    if payment.status == "reembolsado":
        story.append(_p("Este pedido fue cancelado y el pago se registró como reembolsado.", base))
        story.append(Spacer(1, 4 * mm))
    story += [
        _p(f"Estado del pedido: {order.get_status_display()} · Emitido el "
           f"{local(timezone.now()).strftime('%d/%m/%Y %H:%M')}", small),
        _p("Pago procesado en PayPal Sandbox (entorno de pruebas): este documento no tiene validez fiscal.", small),
    ]
    doc.build(story)
    return buffer.getvalue()
