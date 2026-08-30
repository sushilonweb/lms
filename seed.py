import sqlite3
from werkzeug.security import generate_password_hash

DATABASE = "scholar_lms.db"

def init_and_seed():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()

    with open("schema.sql", "r") as f:
        cursor.executescript(f.read())

    # 1. System Default Settings
    settings = [
        ('school_name', 'Kathmandu Model Higher Secondary School', 'Institution Name'),
        ('library_name', 'Central Academic Library', 'Library Department Title'),
        ('fine_per_day_student', '5.0', 'Daily late fee for students (NPR)'),
        ('fine_per_day_teacher', '2.0', 'Daily late fee for teachers (NPR)'),
        ('max_fine_limit', '500.0', 'Maximum ceiling fine per book (NPR)'),
        ('grace_period_days', '2', 'Grace period before fines start accruing'),
        ('loan_duration_student', '14', 'Standard student borrow period in days'),
        ('loan_duration_teacher', '30', 'Standard teacher borrow period in days'),
        ('max_books_student', '3', 'Max concurrent books for students'),
        ('max_books_teacher', '7', 'Max concurrent books for teachers'),
        ('max_renewal_count', '2', 'Max renewals allowed per loan')
    ]
    cursor.executemany("INSERT OR REPLACE INTO system_settings (key, value, description) VALUES (?, ?, ?)", settings)

    # 2. Users (Admin, Librarian, Teachers, Students)
    default_pw = generate_password_hash("Password123")
    users = [
        ('admin', default_pw, 'ADMIN', 'Principal Office', 'admin@school.edu', '9841000001'),
        ('librarian', default_pw, 'LIBRARIAN', 'Chief Librarian', 'library@school.edu', '9841000002'),
        ('teacher_science', default_pw, 'TEACHER', 'Dr. Ramesh Adhikari', 'ramesh.a@school.edu', '9841000003'),
        ('student_aarav', default_pw, 'STUDENT', 'Aarav Sharma', 'aarav.10a@school.edu', '9841000004'),
        ('student_sneha', default_pw, 'STUDENT', 'Sneha Shrestha', 'sneha.10a@school.edu', '9841000005')
    ]
    cursor.executemany("INSERT OR IGNORE INTO users (username, password_hash, role, full_name, email, phone) VALUES (?, ?, ?, ?, ?, ?)", users)

    # 3. Associate Extension Profiles
    cursor.execute("INSERT OR IGNORE INTO teachers (user_id, teacher_id, department, designation) VALUES (3, 'TCH-801', 'Science & Technology', 'Senior Lecturer')")
    cursor.execute("INSERT OR IGNORE INTO students (user_id, student_id, class_grade, section, roll_no) VALUES (4, 'STU-1001', 'Grade 10', 'A', '01')")
    cursor.execute("INSERT OR IGNORE INTO students (user_id, student_id, class_grade, section, roll_no) VALUES (5, 'STU-1002', 'Grade 10', 'A', '02')")

    # 4. Taxonomies
    cursor.executemany("INSERT OR IGNORE INTO categories (id, name, description) VALUES (?, ?, ?)", [
        (1, 'Computer Science', 'Programming, Algorithms, AI & Hardware'),
        (2, 'Mathematics', 'Pure Math, Calculus, Statistics & Geometry'),
        (3, 'Natural Sciences', 'Physics, Chemistry, Biology'),
        (4, 'Literature & Fiction', 'Novels, Classic Prose & Poetry'),
        (5, 'Social Studies & History', 'World History, Geography & Civics')
    ])
    cursor.executemany("INSERT OR IGNORE INTO authors (id, name, country) VALUES (?, ?, ?)", [
        (1, 'Brian W. Kernighan & Dennis M. Ritchie', 'USA'),
        (2, 'Eric Matthes', 'USA'),
        (3, 'Harper Lee', 'USA'),
        (4, 'Dr. Baburam Bhattarai', 'Nepal')
    ])
    cursor.executemany("INSERT OR IGNORE INTO publishers (id, name, contact_email) VALUES (?, ?, ?)", [
        (1, 'Prentice Hall', 'contact@pearson.com'),
        (2, 'No Starch Press', 'info@nostarch.com'),
        (3, 'J. B. Lippincott & Co.', 'support@lippincott.com'),
        (4, 'Heritage Publishers Nepal', 'heritage@mos.com.np')
    ])

    # 5. Core Books & Physical Copies
    cursor.executemany("INSERT OR IGNORE INTO books (id, isbn, title, author_id, publisher_id, category_id, shelf_rack, edition, price) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, '978-0131103627', 'The C Programming Language', 1, 1, 1, 'Rack CS-01', '2nd Edition', 850.0),
        (2, '978-1593279288', 'Python Crash Course', 2, 2, 1, 'Rack CS-02', '3rd Edition', 1200.0),
        (3, '978-0446310789', 'To Kill a Mockingbird', 3, 3, 4, 'Rack LIT-04', 'Special Edition', 600.0)
    ])
    
    # Add 3 physical items for each title with individual barcodes
    copies = [
        (1, '978-0131103627-001', 1, 'AVAILABLE'),
        (1, '978-0131103627-002', 2, 'AVAILABLE'),
        (2, '978-1593279288-001', 1, 'AVAILABLE'),
        (2, '978-1593279288-002', 2, 'AVAILABLE'),
        (3, '978-0446310789-001', 1, 'AVAILABLE')
    ]
    cursor.executemany("INSERT OR IGNORE INTO book_copies (book_id, barcode, copy_number, status) VALUES (?, ?, ?, ?)", copies)

    conn.commit()
    conn.close()
    print("✓ scholar_lms.db initialized with production schema, audit logs, and seed records.")

if __name__ == "__main__":
    init_and_seed()
