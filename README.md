# School Library Management System

A Flask-based library management application for a school or academic institution. It helps manage books, circulation, students, staff, fines, lost books, and basic library reporting from a single dashboard.

## Features

- Book catalog and inventory management
- Student and staff login system
- Book issue and return workflow
- Fine calculation for overdue books
- Lost book tracking
- Fine payment and receipt generation
- Library dashboard with summary statistics
- Barcode and print support
- SQLite database storage

## Tech Stack

- Python 3
- Flask
- SQLite
- Tailwind CSS
- Alpine.js
- HTML templates

## Project Structure

- app.py — main Flask application
- schema.sql — database schema
- seed.py — seed data script
- config.py — configuration file placeholder
- database.py — database helper placeholder
- scholar_lms.db — SQLite database
- static/ — static assets
- templates/ — HTML pages

## Requirements

Install Python dependencies with:

pip install flask werkzeug

If you are using a virtual environment, activate it before installing the packages.

## Run the Project

1. Open a terminal in the project folder.
2. Start the Flask app:

python app.py

3. Open the browser and visit:

http://127.0.0.1:5000/

## Default Login

The app creates default users during initialization.

- Admin username: admin
- Admin password: Password123
- Librarian username: librarian
- Librarian password: Password123

## Database Notes

The project uses SQLite and creates the database automatically when the app starts. The initial database setup includes default school settings and sample users.

## Environment Variables

The app supports these optional environment variables:

- FLASK_SECRET_KEY
- SMTP_EMAIL
- SMTP_PASSWORD

## Important Notes

- The app uses the SQLite database file named scholar_lms.db in the project root.
- If the database is deleted or corrupted, the app will recreate it on startup through the initialization logic.
- School name and other settings are stored in the system_settings table.

## License

This project is for educational and local institutional use.

## Support

For changes or customization, update the templates and app logic in app.py and the files inside templates/.
