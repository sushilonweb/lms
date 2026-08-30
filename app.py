import os
import sqlite3
import uuid
import json
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, date
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, 
    url_for, session, flash, g
)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "scholar_lms_pro_master_2026")
DATABASE = os.path.join(BASE_DIR, "scholar_lms.db")

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465
SMTP_EMAIL = os.environ.get("SMTP_EMAIL", "yourschoollibrary@gmail.com")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "your-google-app-password")

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, timeout=30.0)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA journal_mode = WAL")
        g.db.execute("PRAGMA busy_timeout = 30000")
    return g.db

@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE, timeout=30.0)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    cur = conn.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS system_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT CHECK(role IN ('ADMIN', 'LIBRARIAN', 'TEACHER', 'STUDENT')) NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            student_id TEXT UNIQUE NOT NULL,
            class_grade TEXT NOT NULL,
            section TEXT NOT NULL,
            roll_no TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            teacher_id TEXT UNIQUE NOT NULL,
            department TEXT NOT NULL,
            designation TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS authors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS publishers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            isbn TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            author_id INTEGER NOT NULL,
            publisher_id INTEGER NOT NULL,
            category_id INTEGER NOT NULL,
            shelf_rack TEXT NOT NULL,
            edition TEXT DEFAULT '1st Edition',
            publication_year INTEGER,
            price REAL DEFAULT 0.0,
            FOREIGN KEY (author_id) REFERENCES authors(id),
            FOREIGN KEY (publisher_id) REFERENCES publishers(id),
            FOREIGN KEY (category_id) REFERENCES categories(id)
        );

        CREATE TABLE IF NOT EXISTS book_copies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            barcode TEXT UNIQUE NOT NULL,
            copy_number INTEGER NOT NULL,
            status TEXT CHECK(status IN ('AVAILABLE', 'ISSUED', 'LOST', 'DAMAGED')) DEFAULT 'AVAILABLE',
            FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            txn_code TEXT UNIQUE NOT NULL,
            copy_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            issued_by INTEGER NOT NULL,
            returned_by INTEGER,
            issue_date DATE NOT NULL,
            due_date DATE NOT NULL,
            return_date DATE,
            renewal_count INTEGER DEFAULT 0,
            fine_amount REAL DEFAULT 0.0,
            fine_paid_status TEXT CHECK(fine_paid_status IN ('NONE', 'UNPAID', 'PAID')) DEFAULT 'NONE',
            status TEXT CHECK(status IN ('ISSUED', 'RETURNED', 'OVERDUE', 'LOST', 'DAMAGED')) DEFAULT 'ISSUED',
            notes TEXT,
            FOREIGN KEY (copy_id) REFERENCES book_copies(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS lost_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            class_grade TEXT,
            section TEXT,
            roll_no TEXT,
            book_title TEXT NOT NULL,
            barcode TEXT,
            isbn TEXT,
            price REAL DEFAULT 0.0,
            copy_id INTEGER,
            notes TEXT,
            date_recorded TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'UNRESOLVED'
        );

        CREATE TABLE IF NOT EXISTS fine_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_id INTEGER,
            student_name TEXT NOT NULL,
            class_grade TEXT,
            section TEXT,
            roll_no TEXT,
            book_title TEXT NOT NULL,
            amount_paid REAL NOT NULL,
            collected_by TEXT NOT NULL,
            receipt_no TEXT UNIQUE NOT NULL,
            notes TEXT NOT NULL,
            payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (transaction_id) REFERENCES transactions(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS dismissed_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            txn_id INTEGER,
            UNIQUE(user_id, txn_id)
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            module TEXT NOT NULL,
            details TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    migrations = [
        "ALTER TABLE transactions ADD COLUMN notes TEXT",
        "ALTER TABLE books ADD COLUMN price REAL DEFAULT 0.0",
        "ALTER TABLE fine_payments ADD COLUMN student_name TEXT",
        "ALTER TABLE fine_payments ADD COLUMN class_grade TEXT",
        "ALTER TABLE fine_payments ADD COLUMN section TEXT",
        "ALTER TABLE fine_payments ADD COLUMN roll_no TEXT",
        "ALTER TABLE fine_payments ADD COLUMN book_title TEXT",
        "ALTER TABLE fine_payments ADD COLUMN notes TEXT"
    ]
    for mig in migrations:
        try:
            cur.execute(mig)
        except sqlite3.OperationalError:
            pass

    cur.execute("SELECT COUNT(*) FROM users WHERE role IN ('ADMIN', 'LIBRARIAN')")
    if cur.fetchone()[0] == 0:
        pw = generate_password_hash("Password123")
        cur.execute("INSERT OR IGNORE INTO users (username, password_hash, role, full_name, email) VALUES ('admin', ?, 'ADMIN', 'Principal Office', 'principal@school.edu')", (pw,))
        cur.execute("INSERT OR IGNORE INTO users (username, password_hash, role, full_name, email) VALUES ('librarian', ?, 'LIBRARIAN', 'Head Librarian', 'librarian@school.edu')", (pw,))
        
        cur.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('school_name', 'Gyanodya school kawasoti')")
        cur.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('fine_per_day_student', '5.0')")
        cur.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('grace_period_days', '2')")

    conn.commit()
    conn.close()

@app.context_processor
def inject_global_settings():
    db = get_db()
    rows = db.execute("SELECT key, value FROM system_settings").fetchall()
    settings_dict = {row["key"]: row["value"] for row in rows}
    if "school_name" not in settings_dict:
        settings_dict["school_name"] = "Gyanodya school kawasoti"
    return dict(settings=settings_dict)

def log_activity(user_id, action, module, details=""):
    try:
        db = get_db()
        db.execute("INSERT INTO activity_logs (user_id, action, module, details) VALUES (?, ?, ?, ?)", 
                   (user_id, action, module, details))
        db.commit()
    except Exception as e:
        print(f"Log Error: {e}")

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to access the desk.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

def recalculate_fines():
    db = get_db()
    today = date.today()
    grace_period = 2
    fine_per_day = 5.0

    active_loans = db.execute("SELECT id, due_date, fine_paid_status FROM transactions WHERE status = 'ISSUED'").fetchall()
    for loan in active_loans:
        due = datetime.strptime(loan["due_date"], "%Y-%m-%d").date()
        if today > due:
            overdue_days = (today - due).days
            chargeable_days = max(0, overdue_days - grace_period)
            calculated_fine = float(chargeable_days * fine_per_day)
            fine_status = "UNPAID" if calculated_fine > 0 and loan["fine_paid_status"] == "NONE" else loan["fine_paid_status"]
            db.execute("UPDATE transactions SET fine_amount = ?, fine_paid_status = ? WHERE id = ?", 
                       (calculated_fine, fine_status, loan["id"]))
    db.commit()

def send_real_gmail_otp(target_email, otp_code, recipient_name="User"):
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "ScholarLMS - Password Reset OTP Code"
        msg["From"] = f"Library Desk <{SMTP_EMAIL}>"
        msg["To"] = target_email

        html = f"""
        <div style="font-family: Arial, sans-serif; padding: 25px; background: #f8fafc; border-radius: 16px; border: 1px solid #e2e8f0; max-width: 500px;">
            <h2 style="color: #4f46e5; margin-top: 0;">ScholarLMS Password Recovery</h2>
            <p style="color: #334155; font-size: 14px;">Hello <strong>{recipient_name}</strong>,</p>
            <p style="color: #334155; font-size: 14px;">Use the following 6-digit OTP to reset your account password:</p>
            <div style="font-size: 32px; font-weight: 800; letter-spacing: 6px; color: #1e1b4b; background: #e0e7ff; padding: 14px 24px; border-radius: 12px; display: inline-block; margin: 15px 0;">
                {otp_code}
            </div>
            <p style="color: #64748b; font-size: 12px;">This OTP expires in 10 minutes. If you did not request this, please ignore this email.</p>
        </div>
        """
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=12) as server:
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.sendmail(SMTP_EMAIL, target_email, msg.as_string())
        return True, f"A 6-digit OTP code has been dispatched directly to {target_email}!"
    except Exception as e:
        return False, f"Failed to send email to Gmail: {str(e)}. Please check your SMTP settings."

# --- Auth Routes ---
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = request.form["identifier"].strip()
        password = request.form["password"]

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE (username = ? OR email = ?) AND is_active = 1", (identifier, identifier)).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["full_name"] = user["full_name"]
            log_activity(user["id"], "LOGIN", "AUTH", f"{user['full_name']} logged in")
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("dashboard", tab="issue"))
        
        flash("Invalid credentials or unauthorized account.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Signed out successfully.", "success")
    return redirect(url_for("login"))

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    step = request.args.get("step", "request_otp")

    if request.method == "POST":
        action = request.form.get("action")

        if action == "send_otp":
            identifier = request.form.get("identifier", "").strip()
            db = get_db()
            user = db.execute("SELECT id, username, email, full_name FROM users WHERE username = ? OR email = ?", (identifier, identifier)).fetchone()

            if user and user["email"] and "@" in user["email"] and not user["email"].endswith(".local"):
                otp = f"{random.randint(100000, 999999)}"
                session["reset_user_id"] = user["id"]
                session["reset_otp"] = otp
                session["reset_email"] = user["email"]

                success, msg = send_real_gmail_otp(user["email"], otp, user["full_name"])
                if success:
                    flash(msg, "success")
                    return redirect(url_for("forgot_password", step="verify_otp"))
                else:
                    flash(msg, "error")
            else:
                flash("No registered staff account found with that email address or username.", "error")

        elif action == "verify_and_reset":
            entered_otp = request.form.get("otp", "").strip()
            new_password = request.form.get("new_password", "").strip()
            stored_otp = session.get("reset_otp")
            user_id = session.get("reset_user_id")

            if not user_id or not stored_otp:
                flash("Session expired. Please request a new OTP.", "error")
                return redirect(url_for("forgot_password", step="request_otp"))

            if entered_otp == stored_otp:
                db = get_db()
                new_hash = generate_password_hash(new_password)
                db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
                db.commit()

                log_activity(user_id, "RESET_PW_OTP", "AUTH", "Password reset successfully via Gmail OTP")
                session.pop("reset_user_id", None)
                session.pop("reset_otp", None)
                session.pop("reset_email", None)

                flash("Password updated successfully! You can now log in.", "success")
                return redirect(url_for("login"))
            else:
                flash("Invalid OTP code. Please check your Gmail and try again.", "error")
                return redirect(url_for("forgot_password", step="verify_otp"))

    return render_template("forgot_password.html", step=step, email=session.get("reset_email"))

# --- Workspace Dashboard ---
@app.route("/")
@login_required
def dashboard():
    recalculate_fines()
    tab = request.args.get("tab", "issue")
    db = get_db()
    today_str = date.today().strftime("%Y-%m-%d")

    total_titles = db.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    total_copies = db.execute("SELECT COUNT(*) FROM book_copies").fetchone()[0]
    available_copies = db.execute("SELECT COUNT(*) FROM book_copies WHERE status = 'AVAILABLE'").fetchone()[0]
    issued_copies = db.execute("SELECT COUNT(*) FROM book_copies WHERE status = 'ISSUED'").fetchone()[0]
    overdue_count = db.execute("SELECT COUNT(*) FROM transactions WHERE status = 'ISSUED' AND due_date < ?", (today_str,)).fetchone()[0]
    lost_count = db.execute("SELECT COUNT(*) FROM lost_records WHERE status = 'UNRESOLVED'").fetchone()[0]
    fine_count = db.execute("SELECT COUNT(*) FROM fine_payments").fetchone()[0]

    popular_books = db.execute("""
        SELECT b.id, b.title, b.isbn, b.shelf_rack, a.name AS author_name, c.name AS category_name,
               (SELECT COUNT(*) FROM book_copies bc WHERE bc.book_id = b.id AND bc.status = 'AVAILABLE') AS available_copies,
               (SELECT COUNT(*) FROM transactions tr JOIN book_copies bc ON tr.copy_id = bc.id WHERE bc.book_id = b.id) AS borrow_count
        FROM books b
        JOIN authors a ON b.author_id = a.id
        JOIN categories c ON b.category_id = c.id
        ORDER BY borrow_count DESC, b.id DESC LIMIT 4
    """).fetchall()

    overdue_alerts = db.execute("""
        SELECT tr.id AS txn_id, tr.due_date, tr.fine_amount,
               b.title AS book_title, u.full_name AS student_name, s.class_grade, s.section, s.roll_no,
               CAST((julianday(?) - julianday(tr.due_date)) AS INTEGER) AS days_late
        FROM transactions tr
        JOIN book_copies bc ON tr.copy_id = bc.id
        JOIN books b ON bc.book_id = b.id
        JOIN users u ON tr.user_id = u.id
        LEFT JOIN students s ON u.id = s.user_id
        WHERE tr.status = 'ISSUED' AND tr.due_date < ?
          AND tr.id NOT IN (SELECT txn_id FROM dismissed_notifications WHERE user_id = ?)
        ORDER BY tr.due_date ASC
    """, (today_str, today_str, session["user_id"])).fetchall()

    categories = db.execute("SELECT * FROM categories ORDER BY name ASC").fetchall()

    search_q = request.args.get("q", "").strip()
    selected_cat = request.args.get("cat", "").strip()

    book_query = """
        SELECT b.*, a.name AS author_name, c.name AS category_name,
               (SELECT COUNT(*) FROM book_copies bc WHERE bc.book_id = b.id) AS total_copies,
               (SELECT COUNT(*) FROM book_copies bc WHERE bc.book_id = b.id AND bc.status = 'AVAILABLE') AS available_copies
        FROM books b
        JOIN authors a ON b.author_id = a.id
        JOIN categories c ON b.category_id = c.id
        WHERE 1=1
    """
    b_params = []
    if search_q:
        book_query += " AND (b.title LIKE ? OR a.name LIKE ? OR b.shelf_rack LIKE ?)"
        b_params.extend([f"%{search_q}%", f"%{search_q}%", f"%{search_q}%"])
    if selected_cat:
        book_query += " AND c.name = ?"
        b_params.append(selected_cat)

    book_query += " ORDER BY b.id DESC"
    books = db.execute(book_query, b_params).fetchall()

    class_list = ['Class 1', 'Class 2', 'Class 3', 'Class 4', 'Class 5', 'Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10']
    user_search = request.args.get("uq", "").strip()

    all_students_raw = db.execute("""
        SELECT u.id AS user_id, u.full_name, u.username, u.email, u.phone, u.role,
               s.id AS student_tbl_id, s.class_grade, s.section, s.roll_no,
               (SELECT COUNT(*) FROM transactions tr WHERE tr.user_id = u.id AND tr.status = 'ISSUED') AS active_borrows
        FROM users u
        JOIN students s ON u.id = s.user_id
        WHERE u.role = 'STUDENT'
        ORDER BY s.class_grade ASC, s.section ASC, CAST(s.roll_no AS INTEGER) ASC, u.full_name ASC
    """).fetchall()

    grouped_students = {cl: [] for cl in class_list}
    active_students_json = []

    for st in all_students_raw:
        item = dict(st)
        cl = item["class_grade"]
        if cl in grouped_students:
            if not user_search or (user_search.lower() in item["full_name"].lower() or user_search in item["roll_no"] or (item["email"] and user_search.lower() in item["email"].lower())):
                grouped_students[cl].append(item)

        active_students_json.append({
            "user_id": item["user_id"],
            "name": item["full_name"],
            "email": item["email"] if item["email"] and not item["email"].endswith(".local") else "",
            "class_grade": item["class_grade"],
            "section": item["section"],
            "roll_no": item["roll_no"]
        })

    available_books_raw = db.execute("""
        SELECT bc.id AS copy_id, bc.barcode, b.id AS book_id, b.title, b.isbn, b.shelf_rack, a.name AS author_name, c.name AS category_name
        FROM book_copies bc
        JOIN books b ON bc.book_id = b.id
        JOIN authors a ON b.author_id = a.id
        JOIN categories c ON b.category_id = c.id
        WHERE bc.status = 'AVAILABLE'
        ORDER BY b.title ASC
    """).fetchall()

    available_books_json = [
        {
            "copy_id": itm["copy_id"],
            "barcode": itm["barcode"],
            "title": itm["title"],
            "isbn": itm["isbn"],
            "shelf_rack": itm["shelf_rack"],
            "author_name": itm["author_name"],
            "category_name": itm["category_name"]
        }
        for itm in available_books_raw
    ]

    register_search = request.args.get("rq", "").strip()
    filter_date = request.args.get("filter_date", "").strip()

    reg_sql = """
        SELECT tr.id AS txn_id, tr.txn_code, tr.copy_id, tr.issue_date, tr.due_date, tr.fine_amount, tr.status,
               bc.barcode, b.title AS book_title, b.shelf_rack,
               u.id AS user_id, u.full_name AS borrower_name, u.email AS borrower_email,
               s.class_grade, s.section, s.roll_no
        FROM transactions tr
        JOIN book_copies bc ON tr.copy_id = bc.id
        JOIN books b ON bc.book_id = b.id
        JOIN users u ON tr.user_id = u.id
        LEFT JOIN students s ON u.id = s.user_id
        WHERE tr.status = 'ISSUED'
    """
    reg_params = []
    if register_search:
        reg_sql += " AND (u.full_name LIKE ? OR b.title LIKE ? OR bc.barcode LIKE ? OR s.roll_no LIKE ?)"
        reg_params.extend([f"%{register_search}%", f"%{register_search}%", f"%{register_search}%", f"%{register_search}%"])
    if filter_date:
        reg_sql += " AND tr.issue_date = ?"
        reg_params.append(filter_date)

    reg_sql += " ORDER BY tr.issue_date DESC, tr.id DESC"
    raw_active_transactions = db.execute(reg_sql, reg_params).fetchall()

    consolidated_records = {}
    for t in raw_active_transactions:
        uid = t["user_id"]
        if uid not in consolidated_records:
            consolidated_records[uid] = {
                "user_id": uid,
                "borrower_name": t["borrower_name"],
                "borrower_email": t["borrower_email"],
                "class_grade": t["class_grade"] or "N/A",
                "section": t["section"] or "N/A",
                "roll_no": t["roll_no"] or "N/A",
                "issue_date": t["issue_date"],
                "due_date": t["due_date"],
                "total_fine": t["fine_amount"],
                "books": []
            }
        consolidated_records[uid]["books"].append({
            "txn_id": t["txn_id"],
            "title": t["book_title"],
            "barcode": t["barcode"],
            "shelf_rack": t["shelf_rack"],
            "due_date": t["due_date"],
            "fine_amount": t["fine_amount"]
        })
        consolidated_records[uid]["total_fine"] = max(consolidated_records[uid]["total_fine"], t["fine_amount"])

    consolidated_borrowers = list(consolidated_records.values())

    date_stat_count = len(raw_active_transactions) if filter_date else db.execute("SELECT COUNT(*) FROM transactions WHERE issue_date = ? AND status = 'ISSUED'", (today_str,)).fetchone()[0]
    
    # Lost records query with monthly revenue filtering support
    selected_month = request.args.get("month", "").strip()
    lost_sql = "SELECT * FROM lost_records WHERE 1=1"
    lost_params = []
    if selected_month:
        lost_sql += " AND strftime('%m', date_recorded) = ?"
        lost_params.append(selected_month)
    lost_sql += " ORDER BY id DESC"
    lost_records = db.execute(lost_sql, lost_params).fetchall()

    # Calculate monthly revenue from lost/unreturned books for the summary card
    revenue_sql = "SELECT SUM(price) FROM lost_records WHERE 1=1"
    rev_params = []
    if selected_month:
        revenue_sql += " AND strftime('%m', date_recorded) = ?"
        rev_params.append(selected_month)
    total_monthly_revenue = db.execute(revenue_sql, rev_params).fetchone()[0] or 0.0

    fine_records = [dict(row) for row in db.execute("SELECT * FROM fine_payments ORDER BY id DESC").fetchall()]

    activity_logs = []
    if session.get("role") == "ADMIN":
        activity_logs = db.execute("""
            SELECT a.*, u.full_name FROM activity_logs a
            LEFT JOIN users u ON a.user_id = u.id ORDER BY a.id DESC LIMIT 30
        """).fetchall()

    staff_members = db.execute("SELECT * FROM users WHERE role IN ('ADMIN', 'LIBRARIAN', 'TEACHER') ORDER BY role ASC, full_name ASC").fetchall()
    settings_rows = db.execute("SELECT key, value FROM system_settings").fetchall()
    settings_dict = {row["key"]: row["value"] for row in settings_rows}

    return render_template(
        "index.html",
        tab=tab,
        today=today_str,
        total_titles=total_titles,
        total_copies=total_copies,
        available_copies=available_copies,
        issued_copies=issued_copies,
        overdue_count=overdue_count,
        lost_count=lost_count,
        fine_count=fine_count,
        popular_books=popular_books,
        overdue_alerts=overdue_alerts,
        books=books,
        categories=categories,
        selected_cat=selected_cat,
        class_list=class_list,
        grouped_students=grouped_students,
        staff_members=staff_members,
        active_students_json=json.dumps(active_students_json),
        available_books_json=json.dumps(available_books_json),
        consolidated_borrowers=consolidated_borrowers,
        lost_records=lost_records,
        fine_records=fine_records,
        selected_month=selected_month,
        total_monthly_revenue=total_monthly_revenue,
        activity_logs=activity_logs,
        settings=settings_dict,
        search_q=search_q,
        user_search=user_search,
        register_search=register_search,
        filter_date=filter_date,
        date_stat_count=date_stat_count
    )

# --- Multi-Book Issue Desk Route ---
@app.route("/circulation/issue", methods=["POST"])
@login_required
def issue_item():
    db = get_db()
    copy_ids_raw = request.form.get("copy_ids", "").strip()
    duration = int(request.form.get("days", 14))

    student_name = request.form["student_name"].strip()
    student_email = request.form.get("student_email", "").strip().lower()
    class_grade = request.form["class_grade"].strip()
    section = request.form["section"].strip().upper()
    roll_no = request.form["roll_no"].strip()

    if not copy_ids_raw:
        flash("Please select at least one book to issue.", "error")
        return redirect(url_for("dashboard", tab="issue"))

    copy_ids = [int(c.strip()) for c in copy_ids_raw.split(",") if c.strip().isdigit()]

    student_record = db.execute("""
        SELECT s.user_id FROM students s
        WHERE s.class_grade = ? AND s.section = ? AND s.roll_no = ?
    """, (class_grade, section, roll_no)).fetchone()

    if student_record:
        user_id = student_record["user_id"]
        if student_email:
            db.execute("UPDATE users SET email = ? WHERE id = ?", (student_email, user_id))
    else:
        unique_username = f"std_{class_grade.replace(' ', '').lower()}_{section.lower()}_{roll_no}_{uuid.uuid4().hex[:4]}"
        final_email = student_email or f"{unique_username}@student.local"
        cur = db.cursor()
        cur.execute("""
            INSERT INTO users (username, password_hash, role, full_name, email)
            VALUES (?, 'NONE', 'STUDENT', ?, ?)
        """, (unique_username, student_name, final_email))
        user_id = cur.lastrowid
        student_id_code = f"STU-{class_grade.replace(' ', '')[:4].upper()}-{section}-{roll_no}"
        cur.execute("""
            INSERT INTO students (user_id, student_id, class_grade, section, roll_no)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, student_id_code, class_grade, section, roll_no))

    today = date.today()
    due_date = today + timedelta(days=duration)

    issued_count = 0
    for cid in copy_ids:
        copy = db.execute("SELECT id, barcode FROM book_copies WHERE id = ? AND status = 'AVAILABLE'", (cid,)).fetchone()
        if copy:
            txn_code = f"TXN-{uuid.uuid4().hex[:8].upper()}"
            db.execute("""
                INSERT INTO transactions (txn_code, copy_id, user_id, issued_by, issue_date, due_date, status)
                VALUES (?, ?, ?, ?, ?, ?, 'ISSUED')
            """, (txn_code, cid, user_id, session["user_id"], today.strftime("%Y-%m-%d"), due_date.strftime("%Y-%m-%d")))
            db.execute("UPDATE book_copies SET status = 'ISSUED' WHERE id = ?", (cid,))
            issued_count += 1

    db.commit()
    log_activity(session["user_id"], "ISSUE_MULTI_BOOK", "CIRCULATION", f"Issued {issued_count} books to {student_name} ({class_grade}-{section} Roll {roll_no})")
    flash(f"Successfully issued {issued_count} book(s) to {student_name} ({class_grade}-{section}, Roll: {roll_no})! Due: {due_date.strftime('%Y-%m-%d')}.", "success")
    return redirect(url_for("dashboard", tab="register"))

@app.route("/circulation/quick-issue", methods=["POST"])
@login_required
def quick_issue():
    db = get_db()
    book_id = int(request.form["book_id"])
    duration = int(request.form.get("days", 14))

    student_name = request.form["student_name"].strip()
    student_email = request.form.get("student_email", "").strip().lower()
    class_grade = request.form["class_grade"].strip()
    section = request.form["section"].strip().upper()
    roll_no = request.form["roll_no"].strip()

    copy = db.execute("SELECT id, barcode FROM book_copies WHERE book_id = ? AND status = 'AVAILABLE' LIMIT 1", (book_id,)).fetchone()
    if not copy:
        flash("No available physical copies left for this book.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="issue"))

    student_record = db.execute("""
        SELECT s.user_id FROM students s WHERE s.class_grade = ? AND s.section = ? AND s.roll_no = ?
    """, (class_grade, section, roll_no)).fetchone()

    if student_record:
        user_id = student_record["user_id"]
        if student_email:
            db.execute("UPDATE users SET email = ? WHERE id = ?", (student_email, user_id))
    else:
        unique_username = f"std_{class_grade.replace(' ', '').lower()}_{section.lower()}_{roll_no}_{uuid.uuid4().hex[:4]}"
        final_email = student_email or f"{unique_username}@student.local"
        cur = db.cursor()
        cur.execute("INSERT INTO users (username, password_hash, role, full_name, email) VALUES (?, 'NONE', 'STUDENT', ?, ?)", (unique_username, student_name, final_email))
        user_id = cur.lastrowid
        student_id_code = f"STU-{class_grade.replace(' ', '')[:4].upper()}-{section}-{roll_no}"
        cur.execute("INSERT INTO students (user_id, student_id, class_grade, section, roll_no) VALUES (?, ?, ?, ?, ?)", (user_id, student_id_code, class_grade, section, roll_no))

    today = date.today()
    due_date = today + timedelta(days=duration)
    txn_code = f"TXN-{uuid.uuid4().hex[:8].upper()}"

    db.execute("""
        INSERT INTO transactions (txn_code, copy_id, user_id, issued_by, issue_date, due_date, status)
        VALUES (?, ?, ?, ?, ?, ?, 'ISSUED')
    """, (txn_code, copy["id"], user_id, session["user_id"], today.strftime("%Y-%m-%d"), due_date.strftime("%Y-%m-%d")))
    db.execute("UPDATE book_copies SET status = 'ISSUED' WHERE id = ?", (copy["id"],))
    db.commit()

    log_activity(session["user_id"], "QUICK_ISSUE", "CIRCULATION", f"Issued {copy['barcode']} to {student_name}")
    flash(f"Book issued to {student_name} ({class_grade}-{section})! Due: {due_date.strftime('%Y-%m-%d')}.", "success")
    return redirect(url_for("dashboard", tab="register"))

# --- Return Single Book with Fine System & Receipt Logging ---
@app.route("/circulation/return/<int:txn_id>", methods=["POST"])
@login_required
def return_item(txn_id):
    db = get_db()
    fine_amount = float(request.form.get("fine_amount", 0.0) or 0.0)
    fine_notes = request.form.get("fine_notes", "").strip()

    if fine_amount > 0 and not fine_notes:
        flash("Compulsory Note/Reason is required when imposing a fine.", "error")
        return redirect(url_for("dashboard", tab="register"))

    txn = db.execute("""
        SELECT t.*, u.full_name AS student_name, s.class_grade, s.section, s.roll_no, b.title AS book_title
        FROM transactions t
        JOIN users u ON t.user_id = u.id
        LEFT JOIN students s ON u.id = s.user_id
        JOIN book_copies bc ON t.copy_id = bc.id
        JOIN books b ON bc.book_id = b.id
        WHERE t.id = ?
    """, (txn_id,)).fetchone()

    if txn and txn["status"] == "ISSUED":
        today = date.today().strftime("%Y-%m-%d")
        db.execute("UPDATE transactions SET return_date = ?, returned_by = ?, status = 'RETURNED', fine_amount = ? WHERE id = ?", 
                   (today, session["user_id"], fine_amount, txn_id))
        db.execute("UPDATE book_copies SET status = 'AVAILABLE' WHERE id = ?", (txn["copy_id"],))

        if fine_amount > 0:
            receipt_no = f"REC-{uuid.uuid4().hex[:8].upper()}"
            class_grade = txn["class_grade"] or "N/A"
            section = txn["section"] or "N/A"
            roll_no = txn["roll_no"] or "N/A"
            db.execute("""
                INSERT INTO fine_payments (transaction_id, student_name, class_grade, section, roll_no, book_title, amount_paid, collected_by, receipt_no, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (txn_id, txn["student_name"], class_grade, section, roll_no, txn["book_title"], fine_amount, session["full_name"], receipt_no, fine_notes))

        db.commit()

        student_info = f"{txn['student_name']} ({txn['class_grade']}-{txn['section']} Roll {txn['roll_no']})" if txn['class_grade'] else txn['student_name']
        log_activity(session["user_id"], "RETURN_BOOK", "CIRCULATION", f"Returned '{txn['book_title']}' for {student_info}. Fine: NPR {fine_amount:.2f}")
        flash(f"Book returned successfully! Fine collected: NPR {fine_amount:.2f}", "success")
    return redirect(url_for("dashboard", tab="register"))

# --- Return All Books For Student ---
@app.route("/circulation/return-all-student/<int:user_id>", methods=["POST"])
@login_required
def return_all_student_books(user_id):
    db = get_db()
    today = date.today().strftime("%Y-%m-%d")
    
    student = db.execute("""
        SELECT u.full_name, s.class_grade, s.section, s.roll_no 
        FROM users u 
        LEFT JOIN students s ON u.id = s.user_id 
        WHERE u.id = ?
    """, (user_id,)).fetchone()
    
    student_name = student["full_name"] if student else "Student"
    student_info = f"{student['full_name']} ({student['class_grade']}-{student['section']} Roll {student['roll_no']})" if student and student['class_grade'] else student_name

    loans = db.execute("SELECT id, copy_id FROM transactions WHERE user_id = ? AND status = 'ISSUED'", (user_id,)).fetchall()
    
    for l in loans:
        db.execute("UPDATE transactions SET return_date = ?, returned_by = ?, status = 'RETURNED' WHERE id = ?", (today, session["user_id"], l["id"]))
        db.execute("UPDATE book_copies SET status = 'AVAILABLE' WHERE id = ?", (l["copy_id"],))
    
    db.commit()
    log_activity(session["user_id"], "RETURN_ALL_STUDENT", "CIRCULATION", f"Returned {len(loans)} books for {student_info}")
    flash(f"All {len(loans)} book(s) returned successfully for {student_name}!", "success")
    return redirect(url_for("dashboard", tab="register"))

@app.route("/circulation/renew/<int:txn_id>", methods=["POST"])
@login_required
def renew_item(txn_id):
    db = get_db()
    txn = db.execute("SELECT * FROM transactions WHERE id = ?", (txn_id,)).fetchone()
    if txn and txn["status"] == "ISSUED":
        curr_due = datetime.strptime(txn["due_date"], "%Y-%m-%d").date()
        new_due = curr_due + timedelta(days=7)
        db.execute("UPDATE transactions SET due_date = ?, renewal_count = renewal_count + 1 WHERE id = ?", 
                   (new_due.strftime("%Y-%m-%d"), txn_id))
        db.commit()
        log_activity(session["user_id"], "RENEW_LOAN", "CIRCULATION", f"Extended TXN #{txn['txn_code']} to {new_due}")
        flash(f"Loan extended by 7 days to {new_due.strftime('%Y-%m-%d')}.", "success")
    return redirect(url_for("dashboard", tab="register"))

@app.route("/circulation/mark-lost/<int:txn_id>", methods=["POST"])
@login_required
def mark_book_lost(txn_id):
    notes = request.form.get("notes", "Marked as lost/never returned from desk.").strip()
    db = get_db()
    txn = db.execute("""
        SELECT t.*, u.full_name AS student_name, s.class_grade, s.section, s.roll_no,
               b.title AS book_title, b.isbn, b.price AS book_price, bc.barcode, bc.id AS copy_id
        FROM transactions t
        JOIN users u ON t.user_id = u.id
        LEFT JOIN students s ON u.id = s.user_id
        JOIN book_copies bc ON t.copy_id = bc.id
        JOIN books b ON bc.book_id = b.id
        WHERE t.id = ?
    """, (txn_id,)).fetchone()

    if txn:
        db.execute("""
            INSERT INTO lost_records (student_name, class_grade, section, roll_no, book_title, barcode, isbn, price, copy_id, notes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'UNRESOLVED')
        """, (txn["student_name"], txn["class_grade"], txn["section"], txn["roll_no"], txn["book_title"], txn["barcode"], txn["isbn"], txn["book_price"] or 0.0, txn["copy_id"], notes))

        db.execute("UPDATE book_copies SET status = 'LOST' WHERE id = ?", (txn["copy_id"],))
        db.execute("UPDATE transactions SET status = 'LOST', notes = ? WHERE id = ?", (notes, txn_id))
        db.commit()

        log_activity(session["user_id"], "MARK_LOST", "CIRCULATION", f"Book '{txn['book_title']}' marked as Lost by {txn['student_name']}. Notes: {notes}")
        flash(f"Book '{txn['book_title']}' moved to Lost & Still Not Returned register.", "warning")

    return redirect(url_for("dashboard", tab="defaulters"))

# --- Fine Collection Ledger Actions ---
@app.route("/fines/delete/<int:fine_id>", methods=["POST"])
@login_required
def delete_fine_record(fine_id):
    db = get_db()
    db.execute("DELETE FROM fine_payments WHERE id = ?", (fine_id,))
    db.commit()
    log_activity(session["user_id"], "DELETE_FINE", "FINES", f"Deleted fine record #{fine_id}")
    flash("Fine collection record deleted.", "success")
    return redirect(url_for("dashboard", tab="fines"))

@app.route("/fines/clear-all", methods=["POST"])
@login_required
def clear_all_fines():
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM fine_payments").fetchone()[0]
    db.execute("DELETE FROM fine_payments")
    db.commit()
    log_activity(session["user_id"], "CLEAR_ALL_FINES", "FINES", f"Cleared all {count} fine records")
    flash(f"Cleared all {count} fine collection records.", "success")
    return redirect(url_for("dashboard", tab="fines"))

# --- Lost Records Actions ---
@app.route("/lost-records/restock/<int:record_id>", methods=["POST"])
@login_required
def restock_lost_book(record_id):
    db = get_db()
    record = db.execute("SELECT * FROM lost_records WHERE id = ?", (record_id,)).fetchone()
    if record and record["copy_id"]:
        db.execute("UPDATE book_copies SET status = 'AVAILABLE' WHERE id = ?", (record["copy_id"],))
        db.execute("UPDATE lost_records SET status = 'RESTOCKED' WHERE id = ?", (record_id,))
        db.commit()
        log_activity(session["user_id"], "RESTOCK_LOST", "INVENTORY", f"Returned '{record['book_title']}' back to shelf inventory")
        flash(f"Book '{record['book_title']}' returned to library inventory as AVAILABLE!", "success")
    return redirect(url_for("dashboard", tab="defaulters"))

@app.route("/lost-records/writeoff/<int:record_id>", methods=["POST"])
@login_required
def writeoff_lost_book(record_id):
    db = get_db()
    record = db.execute("SELECT * FROM lost_records WHERE id = ?", (record_id,)).fetchone()
    if record and record["copy_id"]:
        db.execute("DELETE FROM book_copies WHERE id = ?", (record["copy_id"],))
        db.execute("UPDATE lost_records SET status = 'WRITTEN_OFF' WHERE id = ?", (record_id,))
        db.commit()
        log_activity(session["user_id"], "WRITEOFF_LOST", "INVENTORY", f"Subtracted '{record['book_title']}' copy from total inventory count")
        flash(f"Physical copy of '{record['book_title']}' removed permanently. Total stock count updated.", "warning")
    return redirect(url_for("dashboard", tab="defaulters"))

@app.route("/lost-records/delete/<int:record_id>", methods=["POST"])
@login_required
def delete_single_lost_record(record_id):
    db = get_db()
    db.execute("DELETE FROM lost_records WHERE id = ?", (record_id,))
    db.commit()
    log_activity(session["user_id"], "DELETE_LOST_RECORD", "CIRCULATION", f"Deleted lost record #{record_id}")
    flash("Record deleted from Lost & Not Returned ledger.", "success")
    return redirect(url_for("dashboard", tab="defaulters"))

@app.route("/lost-records/clear-resolved", methods=["POST"])
@login_required
def clear_resolved_lost_records():
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM lost_records WHERE status IN ('RESOLVED', 'RESTOCKED', 'WRITTEN_OFF')").fetchone()[0]
    db.execute("DELETE FROM lost_records WHERE status IN ('RESOLVED', 'RESTOCKED', 'WRITTEN_OFF')")
    db.commit()
    log_activity(session["user_id"], "CLEAR_RESOLVED_LOST", "CIRCULATION", f"Cleared {count} settled/restocked records")
    flash(f"Cleared {count} completed records.", "success")
    return redirect(url_for("dashboard", tab="defaulters"))

@app.route("/lost-records/clear-all", methods=["POST"])
@login_required
def clear_all_lost_records():
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM lost_records").fetchone()[0]
    db.execute("DELETE FROM lost_records")
    db.commit()
    log_activity(session["user_id"], "CLEAR_ALL_LOST", "CIRCULATION", f"Cleared all {count} lost records")
    flash(f"Cleared all {count} lost/unreturned records.", "success")
    return redirect(url_for("dashboard", tab="defaulters"))

# --- User Management ---
@app.route("/users/update-email/<int:user_id>", methods=["POST"])
@login_required
def update_user_email(user_id):
    new_email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()

    db = get_db()
    user = db.execute("SELECT full_name FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        db.execute("UPDATE users SET email = ?, phone = ? WHERE id = ?", (new_email, phone, user_id))
        db.commit()
        log_activity(session.get("user_id"), "UPDATE_EMAIL", "MEMBERS", f"Updated email ({new_email}) for {user['full_name']}")
        flash(f"Gmail for '{user['full_name']}' updated to '{new_email}'!", "success")
    return redirect(request.referrer or url_for("dashboard", tab="members"))

@app.route("/users/add-staff", methods=["POST"])
@login_required
def add_staff():
    if session.get("role") != "ADMIN":
        flash("Permission Denied: Only Administrators can create staff accounts.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    db = get_db()
    username = request.form["username"].strip().lower()
    full_name = request.form["full_name"].strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    role = request.form.get("role", "LIBRARIAN").upper()
    raw_password = request.form.get("password", "Password123").strip()

    if not email or "@" not in email:
        flash("A valid Gmail address is compulsory for creating staff accounts.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    pw_hash = generate_password_hash(raw_password)
    try:
        cur = db.cursor()
        cur.execute("""
            INSERT INTO users (username, password_hash, role, full_name, email, phone)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (username, pw_hash, role, full_name, email, phone))
        user_id = cur.lastrowid

        if role == "TEACHER":
            dept = request.form.get("department", "Faculty").strip()
            cur.execute("INSERT INTO teachers (user_id, teacher_id, department, designation) VALUES (?, ?, ?, 'Teacher')",
                        (user_id, f"TCH-{user_id:03d}", dept))

        db.commit()
        log_activity(session["user_id"], "ADD_STAFF", "MEMBERS", f"Created {role}: {full_name} (@{username}) with Gmail: {email}")
        flash(f"Staff account '{full_name}' ({role}) created successfully! Password: '{raw_password}'.", "success")
    except sqlite3.IntegrityError:
        flash("Username or Email is already registered.", "error")

    return redirect(request.referrer or url_for("dashboard", tab="members"))

@app.route("/users/edit-staff/<int:user_id>", methods=["POST"])
@login_required
def edit_staff(user_id):
    if session.get("role") != "ADMIN":
        flash("Permission Denied: Only Principal/Admin can edit user login credentials.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    db = get_db()
    full_name = request.form["full_name"].strip()
    username = request.form["username"].strip().lower()
    email = request.form["email"].strip().lower()
    role = request.form.get("role", "LIBRARIAN").upper()
    new_password = request.form.get("new_password", "").strip()

    if not email or "@" not in email:
        flash("Gmail address is compulsory.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    try:
        if new_password:
            pw_hash = generate_password_hash(new_password)
            db.execute("""
                UPDATE users 
                SET full_name = ?, username = ?, email = ?, role = ?, password_hash = ?
                WHERE id = ?
            """, (full_name, username, email, role, pw_hash, user_id))
        else:
            db.execute("""
                UPDATE users 
                SET full_name = ?, username = ?, email = ?, role = ?
                WHERE id = ?
            """, (full_name, username, email, role, user_id))

        db.commit()
        log_activity(session.get("user_id"), "EDIT_USER_LOGIN", "STAFF", f"Updated login credentials for {full_name} (@{username})")
        flash(f"Login details for '{full_name}' updated successfully!", "success")
    except sqlite3.IntegrityError:
        flash("Username or Email is already in use by another account.", "error")

    return redirect(request.referrer or url_for("dashboard", tab="members"))

@app.route("/users/update-password/<int:user_id>", methods=["POST"])
@login_required
def admin_update_password(user_id):
    if session.get("role") != "ADMIN":
        flash("Permission Denied: Only Administrators can change staff passwords.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    new_pw = request.form.get("new_password", "").strip()
    if not new_pw:
        flash("Password cannot be empty.", "error")
        return redirect(request.referrer or url_for("dashboard", tab="members"))

    db = get_db()
    user = db.execute("SELECT full_name, username FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        pw_hash = generate_password_hash(new_pw)
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pw_hash, user_id))
        db.commit()
        log_activity(session.get("user_id"), "UPDATE_PASSWORD", "STAFF", f"Updated password for {user['full_name']} (@{user['username']})")
        flash(f"Password for '{user['full_name']}' updated to '{new_pw}' successfully!", "success")
    return redirect(request.referrer or url_for("dashboard", tab="members"))

@app.route("/users/delete-student/<int:user_id>", methods=["POST"])
@login_required
def delete_student_with_notes(user_id):
    notes = request.form.get("notes", "Student deleted from roster. Book marked as lost/unreturned.").strip()
    db = get_db()

    user = db.execute("SELECT full_name FROM users WHERE id = ?", (user_id,)).fetchone()
    name = user["full_name"] if user else "Student"

    active_loans = db.execute("""
        SELECT t.id, t.copy_id, s.class_grade, s.section, s.roll_no,
               b.title AS book_title, b.isbn, b.price AS book_price, bc.barcode
        FROM transactions t
        JOIN students s ON t.user_id = s.user_id
        JOIN book_copies bc ON t.copy_id = bc.id
        JOIN books b ON bc.book_id = b.id
        WHERE t.user_id = ? AND t.status = 'ISSUED'
    """, (user_id,)).fetchall()

    for loan in active_loans:
        db.execute("""
            INSERT INTO lost_records (student_name, class_grade, section, roll_no, book_title, barcode, isbn, price, copy_id, notes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'UNRESOLVED')
        """, (name, loan["class_grade"], loan["section"], loan["roll_no"], loan["book_title"], loan["barcode"], loan["isbn"], loan["book_price"] or 0.0, loan["copy_id"], notes))
        db.execute("UPDATE book_copies SET status = 'LOST' WHERE id = ?", (loan["copy_id"],))

    txns = db.execute("SELECT id FROM transactions WHERE user_id = ?", (user_id,)).fetchall()
    for txn in txns:
        db.execute("DELETE FROM fine_payments WHERE transaction_id = ?", (txn["id"],))
    db.execute("DELETE FROM transactions WHERE user_id = ?", (user_id,))
    
    db.execute("DELETE FROM dismissed_notifications WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM students WHERE user_id = ?", (user_id,))
    db.execute("UPDATE activity_logs SET user_id = NULL WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()

    if len(active_loans) > 0:
        log_activity(session.get("user_id"), "DELETE_STUDENT", "MEMBERS", f"Removed {name}. {len(active_loans)} unreturned book(s) moved to Lost records. Notes: {notes}")
        flash(f"Student '{name}' removed. {len(active_loans)} unreturned book(s) moved to Lost & Still Not Returned section.", "warning")
    else:
        log_activity(session.get("user_id"), "DELETE_STUDENT", "MEMBERS", f"Removed student {name}")
        flash(f"Student '{name}' removed successfully.", "success")

    return redirect(request.referrer or url_for("dashboard", tab="members"))

@app.route("/users/clear-class", methods=["POST"])
@login_required
def clear_class_students():
    db = get_db()
    class_grade = request.form.get("class_grade", "").strip()
    
    student_users = db.execute("SELECT user_id FROM students WHERE class_grade = ?", (class_grade,)).fetchall()
    for row in student_users:
        uid = row["user_id"]
        active_loans = db.execute("""
            SELECT t.id, t.copy_id, u.full_name, s.class_grade, s.section, s.roll_no,
                   b.title AS book_title, b.isbn, b.price AS book_price, bc.barcode
            FROM transactions t
            JOIN users u ON t.user_id = u.id
            JOIN students s ON t.user_id = s.user_id
            JOIN book_copies bc ON t.copy_id = bc.id
            JOIN books b ON bc.book_id = b.id
            WHERE t.user_id = ? AND t.status = 'ISSUED'
        """, (uid,)).fetchall()

        for loan in active_loans:
            db.execute("""
                INSERT INTO lost_records (student_name, class_grade, section, roll_no, book_title, barcode, isbn, price, copy_id, notes, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Bulk cleared with class roster', 'UNRESOLVED')
            """, (loan["full_name"], loan["class_grade"], loan["section"], loan["roll_no"], loan["book_title"], loan["barcode"], loan["isbn"], loan["book_price"] or 0.0, loan["copy_id"]))
            db.execute("UPDATE book_copies SET status = 'LOST' WHERE id = ?", (loan["copy_id"],))

        txns = db.execute("SELECT id FROM transactions WHERE user_id = ?", (uid,)).fetchall()
        for txn in txns:
            db.execute("DELETE FROM fine_payments WHERE transaction_id = ?", (txn["id"],))
        db.execute("DELETE FROM transactions WHERE user_id = ?", (uid,))
        db.execute("DELETE FROM dismissed_notifications WHERE user_id = ?", (uid,))
        db.execute("DELETE FROM students WHERE user_id = ?", (uid,))
        db.execute("UPDATE activity_logs SET user_id = NULL WHERE user_id = ?", (uid,))
        db.execute("DELETE FROM users WHERE id = ?", (uid,))

    db.commit()
    log_activity(session.get("user_id"), "CLEAR_CLASS", "MEMBERS", f"Cleared all students in {class_grade}")
    flash(f"All students in {class_grade} cleared. Unreturned books archived to Lost records.", "success")
    return redirect(url_for("dashboard", tab="members"))

# --- Book Cataloging & Editing ---
@app.route("/books/add", methods=["POST"])
@login_required
def add_book():
    db = get_db()
    title = request.form["title"].strip()
    author_name = request.form["author"].strip()
    publisher_name = request.form.get("publisher", "Standard Academic").strip()
    category_name = request.form["category"].strip()
    shelf_rack = request.form.get("shelf_rack", "Rack A-01").strip()
    price = float(request.form.get("price", 0.0) or 0.0)
    copies_count = int(request.form.get("copies_count", 1))

    auto_code = f"BK-{uuid.uuid4().hex[:8].upper()}"

    cur = db.cursor()
    a = cur.execute("SELECT id FROM authors WHERE name = ?", (author_name,)).fetchone()
    author_id = a["id"] if a else cur.execute("INSERT INTO authors (name) VALUES (?)", (author_name,)).lastrowid

    p = cur.execute("SELECT id FROM publishers WHERE name = ?", (publisher_name,)).fetchone()
    pub_id = p["id"] if p else cur.execute("INSERT INTO publishers (name) VALUES (?)", (publisher_name,)).lastrowid

    c = cur.execute("SELECT id FROM categories WHERE name = ?", (category_name,)).fetchone()
    cat_id = c["id"] if c else cur.execute("INSERT INTO categories (name) VALUES (?)", (category_name,)).lastrowid

    cur.execute("""
        INSERT INTO books (isbn, title, author_id, publisher_id, category_id, shelf_rack, price)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (auto_code, title, author_id, pub_id, cat_id, shelf_rack, price))
    book_id = cur.lastrowid

    for i in range(1, copies_count + 1):
        barcode = f"{auto_code}-{i:03d}"
        cur.execute("INSERT INTO book_copies (book_id, barcode, copy_number, status) VALUES (?, ?, ?, 'AVAILABLE')", 
                    (book_id, barcode, i))
    db.commit()
    log_activity(session["user_id"], "ADD_BOOK", "CATALOG", f"Cataloged '{title}' ({copies_count} copies)")
    flash(f"Book '{title}' added with {copies_count} copies.", "success")

    return redirect(url_for("dashboard", tab="books"))

@app.route("/books/edit/<int:book_id>", methods=["POST"])
@login_required
def edit_book(book_id):
    db = get_db()
    title = request.form["title"].strip()
    author_name = request.form["author"].strip()
    category_name = request.form["category"].strip()
    shelf_rack = request.form.get("shelf_rack", "Rack A-01").strip()
    price = float(request.form.get("price", 0.0) or 0.0)
    new_quantity = int(request.form.get("total_copies", 1))

    cur = db.cursor()
    a = cur.execute("SELECT id FROM authors WHERE name = ?", (author_name,)).fetchone()
    author_id = a["id"] if a else cur.execute("INSERT INTO authors (name) VALUES (?)", (author_name,)).lastrowid

    c = cur.execute("SELECT id FROM categories WHERE name = ?", (category_name,)).fetchone()
    cat_id = c["id"] if c else cur.execute("INSERT INTO categories (name) VALUES (?)", (category_name,)).lastrowid

    cur.execute("""
        UPDATE books 
        SET title = ?, author_id = ?, category_id = ?, shelf_rack = ?, price = ?
        WHERE id = ?
    """, (title, author_id, cat_id, shelf_rack, price, book_id))

    current_copies = cur.execute("SELECT id, status, copy_number FROM book_copies WHERE book_id = ? ORDER BY copy_number ASC", (book_id,)).fetchall()
    current_count = len(current_copies)
    book_isbn = cur.execute("SELECT isbn FROM books WHERE id = ?", (book_id,)).fetchone()["isbn"]

    if new_quantity > current_count:
        highest_copy_no = max([c["copy_number"] for c in current_copies] or [0])
        for i in range(1, (new_quantity - current_count) + 1):
            next_num = highest_copy_no + i
            barcode = f"{book_isbn}-{next_num:03d}"
            cur.execute("INSERT INTO book_copies (book_id, barcode, copy_number, status) VALUES (?, ?, ?, 'AVAILABLE')",
                        (book_id, barcode, next_num))
    elif new_quantity < current_count:
        difference = current_count - new_quantity
        available_copies = [c for c in current_copies if c["status"] == "AVAILABLE"]
        
        if len(available_copies) < difference:
            flash(f"Cannot reduce total copies to {new_quantity}: Some copies are currently checked out.", "error")
            db.commit()
            return redirect(url_for("dashboard", tab="books"))

        for c in available_copies[-difference:]:
            cur.execute("DELETE FROM book_copies WHERE id = ?", (c["id"],))

    db.commit()
    log_activity(session["user_id"], "EDIT_BOOK", "CATALOG", f"Updated details & quantity ({new_quantity} copies) for '{title}'")
    flash(f"Book '{title}' updated successfully!", "success")
    return redirect(url_for("dashboard", tab="books"))

@app.route("/books/delete/<int:book_id>", methods=["POST"])
@login_required
def delete_book(book_id):
    db = get_db()
    book = db.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()
    title = book["title"] if book else "Book"

    copies = db.execute("SELECT id FROM book_copies WHERE book_id = ?", (book_id,)).fetchall()
    for c in copies:
        txns = db.execute("SELECT id FROM transactions WHERE copy_id = ?", (c["id"],)).fetchall()
        for t in txns:
            db.execute("DELETE FROM fine_payments WHERE transaction_id = ?", (t["id"],))
        db.execute("DELETE FROM transactions WHERE copy_id = ?", (c["id"],))
    
    db.execute("DELETE FROM book_copies WHERE book_id = ?", (book_id,))
    db.execute("DELETE FROM books WHERE id = ?", (book_id,))
    db.commit()

    log_activity(session.get("user_id"), "DELETE_BOOK", "CATALOG", f"Deleted '{title}'")
    flash(f"Book '{title}' removed from catalog.", "success")
    return redirect(url_for("dashboard", tab="books"))

@app.route("/circulation/clear-history", methods=["POST"])
@login_required
def clear_returned_history():
    db = get_db()
    txns = db.execute("SELECT id FROM transactions WHERE status = 'RETURNED'").fetchall()
    for t in txns:
        db.execute("DELETE FROM fine_payments WHERE transaction_id = ?", (t["id"],))
    db.execute("DELETE FROM transactions WHERE status = 'RETURNED'")
    db.commit()
    log_activity(session.get("user_id"), "CLEAR_HISTORY", "CIRCULATION", f"Cleared {len(txns)} return records")
    flash(f"Cleared {len(txns)} completed return records.", "success")
    return redirect(url_for("dashboard", tab="register"))

@app.route("/notifications/clear-all", methods=["POST"])
@login_required
def clear_all_notifications():
    db = get_db()
    today_str = date.today().strftime("%Y-%m-%d")
    overdue_txns = db.execute("SELECT id FROM transactions WHERE status = 'ISSUED' AND due_date < ?", (today_str,)).fetchall()
    for t in overdue_txns:
        db.execute("INSERT OR IGNORE INTO dismissed_notifications (user_id, txn_id) VALUES (?, ?)", (session["user_id"], t["id"]))
    db.commit()
    flash("Overdue alerts cleared.", "success")
    return redirect(request.referrer or url_for("dashboard"))

@app.route("/notifications/dismiss/<int:txn_id>", methods=["POST"])
@login_required
def dismiss_notification(txn_id):
    db = get_db()
    db.execute("INSERT OR IGNORE INTO dismissed_notifications (user_id, txn_id) VALUES (?, ?)", (session["user_id"], txn_id))
    db.commit()
    return redirect(request.referrer or url_for("dashboard"))

init_db()

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
