# helpers.py
import qrcode
import io
import base64
from datetime import datetime
from models import BorrowRecord, Book

DAILY_FINE_RATE = 2.0  # $2 per day overdue

def calculate_fine(due_date, return_date=None):
    """Calculates late fine based on due date."""
    check_date = return_date if return_date else datetime.utcnow()
    if check_date > due_date:
        overdue_days = (check_date - due_date).days
        return round(overdue_days * DAILY_FINE_RATE, 2)
    return 0.0

def generate_qr_code(data_string):
    """Generates a Base64 encoded QR Code image."""
    qr = qrcode.QRCode(version=1, box_size=5, border=2)
    qr.add_data(data_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode('utf-8')

def get_recommendations(user_id, limit=3):
    """Recommends books based on user's most frequently borrowed categories."""
    user_records = BorrowRecord.query.filter_by(user_id=user_id).all()
    if not user_records:
        return Book.query.order_by(Book.id.desc()).limit(limit).all()

    category_counts = {}
    for rec in user_records:
        cat_id = rec.book.category_id
        category_counts[cat_id] = category_counts.get(cat_id, 0) + 1

    top_category_id = max(category_counts, key=category_counts.get)
    borrowed_book_ids = [rec.book_id for rec in user_records]

    recommendations = Book.query.filter(
        Book.category_id == top_category_id,
        ~Book.id.in_(borrowed_book_ids)
    ).limit(limit).all()

    return recommendations