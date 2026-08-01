import csv
from io import StringIO
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, Response
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, login_user, logout_user, login_required, current_user

# Import models and helper utilities
from models import db, User, Book, Category, BorrowRecord
from helpers import calculate_fine, generate_qr_code, get_recommendations

# --- APPLICATION CONFIGURATION ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'super-secret-library-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///library.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# --- AUTOMATIC DATABASE SEEDER (Guarantees Books Exist!) ---
def auto_seed_database():
    """Checks if books exist in the DB; if empty, automatically creates them."""
    if Book.query.count() == 0:
        print("⚡ Database is empty. Automatically seeding default books with images...")
        
        # Create Category if missing
        tech_cat = Category.query.filter_by(name="Computer Science").first()
        if not tech_cat:
            tech_cat = Category(name="Computer Science")
            db.session.add(tech_cat)
            db.session.commit()

        # Create Default Books matching your design
        default_books = [
            Book(
                title="Python Programming",
                author="John Smith",
                isbn="9780131103627",
                category_id=tech_cat.id,
                total_copies=5,
                available_copies=5,
                price=25.00,
                cover_url="https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=500&q=80",
                description="Comprehensive guide to learning Python programming from scratch."
            ),
            Book(
                title="Data Science",
                author="David Lee",
                isbn="9780132350884",
                category_id=tech_cat.id,
                total_copies=4,
                available_copies=4,
                price=30.00,
                cover_url="https://images.unsplash.com/photo-1512820790803-83ca734da794?w=500&q=80",
                description="Master data analysis, statistical modeling, and visualization techniques."
            ),
            Book(
                title="Machine Learning",
                author="James",
                isbn="9780735211292",
                category_id=tech_cat.id,
                total_copies=3,
                available_copies=3,
                price=35.00,
                cover_url="https://images.unsplash.com/photo-1532012197267-da84d127e765?w=500&q=80",
                description="Introduction to machine learning algorithms, neural networks, and AI applications."
            ),
            Book(
                title="Database Systems",
                author="Robert",
                isbn="9780062316097",
                category_id=tech_cat.id,
                total_copies=6,
                available_copies=6,
                price=28.00,
                cover_url="https://images.unsplash.com/photo-1497633762265-9d179a990aa6?w=500&q=80",
                description="In-depth exploration of relational databases, SQL optimization, and architecture."
            )
        ]
        
        db.session.add_all(default_books)
        db.session.commit()
        print("✅ Books successfully seeded into database!")


# --- HOME & CATALOG ROUTES ---

@app.route('/')
def home():
    """Neat & Clear Home Page with featured books."""
    featured_books = Book.query.limit(4).all()
    categories = Category.query.all()
    total_books = Book.query.count()
    return render_template('index.html', featured_books=featured_books, categories=categories, total_books=total_books)


@app.route('/catalog')
def catalog():
    """Browse available books with search and category filtering."""
    query = request.args.get('q', '').strip()
    category_id = request.args.get('category_id', '').strip()
    
    books_query = Book.query
    if query:
        books_query = books_query.filter(Book.title.icontains(query) | Book.author.icontains(query))
    if category_id:
        books_query = books_query.filter_by(category_id=category_id)

    books = books_query.all()
    categories = Category.query.all()
    return render_template('catalog.html', books=books, categories=categories)


@app.route('/book/<int:book_id>')
def book_detail(book_id):
    """View detailed book page with cover image, availability, price & generated QR code."""
    book = Book.query.get_or_404(book_id)
    qr_code = generate_qr_code(f"ISBN:{book.isbn}|Title:{book.title}")
    return render_template('book_detail.html', book=book, qr_code=qr_code)


@app.route('/buy/<int:book_id>', methods=['POST'])
@login_required
def buy_book(book_id):
    """Simulates buying a book with payment processing."""
    book = Book.query.get_or_404(book_id)
    payment_method = request.form.get('payment_method', 'Credit/Debit Card')
    
    if book.available_copies > 0:
        book.available_copies -= 1
        db.session.commit()
        flash(f'🎉 Payment Successful via {payment_method}! You purchased "{book.title}" for ${book.price:.2f}.', 'success')
    else:
        flash('Sorry, this book is currently out of stock for purchase.', 'danger')

    return redirect(url_for('book_detail', book_id=book.id))


# --- AUTHENTICATION ROUTES ---

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration route."""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username').strip()
        email = request.form.get('email').strip().lower()
        password = request.form.get('password')

        if User.query.filter_by(email=email).first():
            flash('Email address is already registered.', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username is already taken.', 'danger')
            return redirect(url_for('register'))

        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(username=username, email=email, password_hash=hashed_pw)
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created successfully! You can now log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """User and Admin login route."""
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard' if current_user.is_admin else 'dashboard'))

    if request.method == 'POST':
        email = request.form.get('email').strip().lower()
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('admin_dashboard' if user.is_admin else 'dashboard'))
        
        flash('Invalid email or password. Please try again.', 'danger')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    """Logout current user."""
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# --- USER TRANSACTIONS & DASHBOARD ---

@app.route('/dashboard')
@login_required
def dashboard():
    """User dashboard displaying borrow history and book cards with images."""
    if current_user.is_admin:
        return redirect(url_for('admin_dashboard'))

    records = BorrowRecord.query.filter_by(user_id=current_user.id).all()
    
    # Calculate live active fines
    for r in records:
        if r.status == 'ISSUED':
            r.fine_amount = calculate_fine(r.due_date)

    # Always fetch all available books to display as cards
    all_books = Book.query.all()
    return render_template('dashboard.html', records=records, recommendations=all_books)


@app.route('/borrow/<int:book_id>', methods=['POST'])
@login_required
def borrow_book(book_id):
    """Borrow a book if stock is available."""
    book = Book.query.get_or_404(book_id)

    existing_loan = BorrowRecord.query.filter_by(user_id=current_user.id, book_id=book.id, status='ISSUED').first()
    if existing_loan:
        flash('You currently have an active loan for this book.', 'warning')
        return redirect(url_for('dashboard'))

    if book.available_copies > 0:
        book.available_copies -= 1
        due_date = datetime.utcnow() + timedelta(days=14)
        
        record = BorrowRecord(user_id=current_user.id, book_id=book.id, due_date=due_date)
        db.session.add(record)
        db.session.commit()
        flash(f'Successfully borrowed "{book.title}"! Due date: {due_date.strftime("%Y-%m-%d")}', 'success')
    else:
        flash('Sorry, this book is currently out of stock.', 'danger')

    return redirect(url_for('dashboard'))


@app.route('/return/<int:record_id>', methods=['POST'])
@login_required
def return_book(record_id):
    """Return a borrowed book and compute final fine."""
    record = BorrowRecord.query.get_or_404(record_id)

    if record.user_id == current_user.id and record.status == 'ISSUED':
        record.return_date = datetime.utcnow()
        record.fine_amount = calculate_fine(record.due_date, record.return_date)
        record.status = 'RETURNED'
        record.book.available_copies += 1
        
        db.session.commit()
        if record.fine_amount > 0:
            flash(f'Book returned. Outstanding fine applied: ${record.fine_amount:.2f}', 'warning')
        else:
            flash('Book returned on time! Thank you.', 'success')

    return redirect(url_for('dashboard'))


# --- ADMIN DASHBOARD & BOOK CRUD MANAGEMENT ---

@app.route('/admin')
@login_required
def admin_dashboard():
    """Admin Overview & Statistics Panel."""
    if not current_user.is_admin:
        flash('Access denied. Administrator privileges required.', 'danger')
        return redirect(url_for('dashboard'))

    total_books = Book.query.count()
    total_users = User.query.filter_by(is_admin=False).count()
    active_loans = BorrowRecord.query.filter_by(status='ISSUED').count()
    total_fines = db.session.query(db.func.sum(BorrowRecord.fine_amount)).scalar() or 0.0

    return render_template(
        'admin_dashboard.html',
        total_books=total_books,
        total_users=total_users,
        active_loans=active_loans,
        total_fines=total_fines
    )


@app.route('/admin/books', methods=['GET'])
@login_required
def manage_books():
    """View and manage book inventory."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    books = Book.query.all()
    categories = Category.query.all()
    return render_template('manage_books.html', books=books, categories=categories)


@app.route('/admin/books/add', methods=['POST'])
@login_required
def add_book():
    """Add a new book into inventory."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    title = request.form.get('title')
    author = request.form.get('author')
    isbn = request.form.get('isbn')
    category_id = request.form.get('category_id')
    total_copies = int(request.form.get('total_copies', 1))
    price = float(request.form.get('price', 19.99))
    cover_url = request.form.get('cover_url', '')
    description = request.form.get('description', '')

    if Book.query.filter_by(isbn=isbn).first():
        flash('A book with this ISBN already exists.', 'warning')
        return redirect(url_for('manage_books'))

    new_book = Book(
        title=title,
        author=author,
        isbn=isbn,
        category_id=category_id,
        total_copies=total_copies,
        available_copies=total_copies,
        price=price,
        cover_url=cover_url,
        description=description
    )
    db.session.add(new_book)
    db.session.commit()

    flash(f'Book "{title}" added successfully!', 'success')
    return redirect(url_for('manage_books'))


@app.route('/admin/books/edit/<int:book_id>', methods=['POST'])
@login_required
def edit_book(book_id):
    """Edit existing book details."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    book = Book.query.get_or_404(book_id)
    book.title = request.form.get('title')
    book.author = request.form.get('author')
    book.isbn = request.form.get('isbn')
    book.category_id = request.form.get('category_id')
    book.price = float(request.form.get('price', book.price))
    book.cover_url = request.form.get('cover_url', '')
    book.description = request.form.get('description', '')

    new_total = int(request.form.get('total_copies'))
    diff = new_total - book.total_copies
    book.total_copies = new_total
    book.available_copies = max(0, book.available_copies + diff)

    db.session.commit()
    flash(f'Book "{book.title}" updated successfully!', 'info')
    return redirect(url_for('manage_books'))


@app.route('/admin/books/delete/<int:book_id>', methods=['POST'])
@login_required
def delete_book(book_id):
    """Delete a book from inventory."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    book = Book.query.get_or_404(book_id)

    if BorrowRecord.query.filter_by(book_id=book_id, status='ISSUED').count() > 0:
        flash(f'Cannot delete "{book.title}" because it has active issued copies.', 'danger')
        return redirect(url_for('manage_books'))

    BorrowRecord.query.filter_by(book_id=book_id).delete()
    db.session.delete(book)
    db.session.commit()

    flash(f'Book "{book.title}" deleted successfully!', 'warning')
    return redirect(url_for('manage_books'))


@app.route('/admin/categories/add', methods=['POST'])
@login_required
def add_category():
    """Add new book category."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    name = request.form.get('name', '').strip()
    if name:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
            db.session.commit()
            flash(f'Category "{name}" added.', 'success')
        else:
            flash('Category already exists.', 'info')

    return redirect(url_for('manage_books'))


@app.route('/admin/export/borrow-report')
@login_required
def export_borrow_report():
    """Export all loan records into downloadable CSV format."""
    if not current_user.is_admin:
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    records = BorrowRecord.query.all()
    si = StringIO()
    cw = csv.writer(si)

    cw.writerow([
        'Record ID', 'User Name', 'User Email', 'Book Title',
        'ISBN', 'Issue Date', 'Due Date', 'Return Date',
        'Fine Amount ($)', 'Status'
    ])

    for r in records:
        cw.writerow([
            r.id,
            r.user.username if r.user else 'N/A',
            r.user.email if r.user else 'N/A',
            r.book.title if r.book else 'N/A',
            r.book.isbn if r.book else 'N/A',
            r.issue_date.strftime('%Y-%m-%d %H:%M:%S') if r.issue_date else '',
            r.due_date.strftime('%Y-%m-%d %H:%M:%S') if r.due_date else '',
            r.return_date.strftime('%Y-%m-%d %H:%M:%S') if r.return_date else 'Not Returned',
            f"{r.fine_amount:.2f}",
            r.status
        ])

    return Response(
        si.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=borrow_report.csv"}
    )


# --- APP INITIALIZATION ---

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        auto_seed_database()  # <--- THIS GUARANTEES BOOKS ARE INJECTED AUTOMATICALLY!
    app.run(debug=True)