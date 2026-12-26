from flask import Flask, request, redirect, url_for, send_from_directory
import sqlite3
import qrcode
import secrets
import os
from datetime import datetime
from pathlib import Path

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "attendance.db"
QR_DIR = BASE_DIR / "static" / "qr"
QR_DIR.mkdir(parents=True, exist_ok=True)

def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db

def setup():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                token TEXT UNIQUE NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                UNIQUE(student_id, date)
            )
        """)

setup()

STYLE = """
<style>
* { box-sizing: border-box; }
body {
    margin: 0;
    background: #F4F1E8;
    color: #142B49;
    font-family: Arial, sans-serif;
}
header {
    background: #142B49;
    color: white;
    padding: 25px;
    text-align: center;
}
header p { color: #D8C79E; }
nav {
    background: white;
    padding: 18px;
    text-align: center;
}
nav a {
    color: #142B49;
    text-decoration: none;
    margin: 10px;
    font-weight: bold;
}
main {
    max-width: 900px;
    margin: 35px auto;
    padding: 15px;
}
.card {
    background: white;
    padding: 24px;
    border-radius: 15px;
    margin-bottom: 20px;
    border: 1px solid #E5DCC9;
}
.btn {
    display: inline-block;
    background: #142B49;
    color: white;
    padding: 12px 20px;
    border-radius: 8px;
    text-decoration: none;
    border: none;
    cursor: pointer;
    margin: 5px;
}
.btn:hover { background: #C6A15B; color: #142B49; }
input {
    padding: 12px;
    width: 100%;
    margin: 10px 0;
    border: 1px solid #ccc;
    border-radius: 7px;
}
table { width: 100%; border-collapse: collapse; }
td, th { padding: 12px; border-bottom: 1px solid #ddd; }
img { max-width: 230px; }
</style>
"""

def page(title, content):
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{title}</title>
        {STYLE}
    </head>
    <body>
        <header>
            <h1>EduTrack</h1>
            <p>Smart School Management System</p>
        </header>
        <nav>
            <a href="/">Home</a>
            <a href="/students">Students</a>
            <a href="/attendance">Reports</a>
        </nav>
        <main>{content}</main>
    </body>
    </html>
    """

@app.route("/")
def home():
    content = """
    <div class="card" style="text-align:center">
        <h2>Welcome to QR Attendance</h2>
        <p>Manage student attendance easily and quickly.</p>
    </div>
    <div class="card">
        <h3>Students</h3>
        <p>Register and view students.</p>
        <a class="btn" href="/students">View Students</a>
        <a class="btn" href="/register">Register Student</a>
    </div>
    <div class="card">
        <h3>Attendance Reports</h3>
        <p>View recorded attendance.</p>
        <a class="btn" href="/attendance">View Reports</a>
    </div>
    """
    return page("Home", content)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            token = secrets.token_urlsafe(16)
            with connect() as db:
                db.execute(
                    "INSERT INTO students (name, token) VALUES (?, ?)",
                    (name, token)
                )
            return redirect(url_for("students"))
    content = """
    <div class="card">
        <h2>Register Student</h2>
        <form method="POST">
            <label>Student Name</label>
            <input name="name" required placeholder="Enter student name">
            <button class="btn" type="submit">Register</button>
        </form>
    </div>
    """
    return page("Register Student", content)

@app.route("/students")
def students():
    with connect() as db:
        rows = db.execute("SELECT * FROM students ORDER BY id").fetchall()

    content = """
    <div class="card">
        <h2>Registered Students</h2>
        <a class="btn" href="/register">Add Student</a>
    """
    if not rows:
        content += "<p>No students registered yet.</p>"
    else:
        for student in rows:
            content += f"""
            <div class="card">
                <h3>{student['name']}</h3>
                <a class="btn" href="/qr/{student['id']}">Create QR</a>
            </div>
            """
    content += "</div>"
    return page("Students", content)

@app.route("/qr/<int:student_id>")
def make_qr(student_id):
    with connect() as db:
        student = db.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
        ).fetchone()

    if not student:
        return page("Not Found", "<div class='card'>Student not found.</div>"), 404

    scan_url = request.host_url.rstrip("/") + url_for(
        "scan", token=student["token"]
    )

    filename = f"student_{student_id}.png"
    image_path = QR_DIR / filename

    image = qrcode.make(scan_url)
    image.save(image_path)

    content = f"""
    <div class="card" style="text-align:center">
        <h2>QR Code for {student['name']}</h2>
        <img src="/static/qr/{filename}" alt="Student QR Code">
        <p>Scan this code to record attendance.</p>
        <a class="btn" href="/students">Back to Students</a>
    </div>
    """
    return page("Student QR", content)

@app.route("/scan/<token>")
def scan(token):
    with connect() as db:
        student = db.execute(
            "SELECT * FROM students WHERE token = ?", (token,)
        ).fetchone()

        if not student:
            return page("Invalid QR", "<div class='card'>Invalid QR code.</div>"), 404

        today = datetime.now().strftime("%Y-%m-%d")
        now = datetime.now().strftime("%H:%M:%S")

        existing = db.execute(
            "SELECT id FROM attendance WHERE student_id = ? AND date = ?",
            (student["id"], today)
        ).fetchone()

        if existing:
            message = "Attendance has already been recorded today."
        else:
            db.execute(
                "INSERT INTO attendance (student_id, date, time) VALUES (?, ?, ?)",
                (student["id"], today, now)
            )
            message = "Attendance recorded successfully!"

    content = f"""
    <div class="card" style="text-align:center">
        <h2>{message}</h2>
        <p>Student: {student['name']}</p>
        <p>Date: {today}</p>
        <p>Time: {now}</p>
    </div>
    """
    return page("Attendance", content)

@app.route("/attendance")
def attendance():
    with connect() as db:
        rows = db.execute("""
            SELECT students.name, attendance.date, attendance.time
            FROM attendance
            JOIN students ON students.id = attendance.student_id
            ORDER BY attendance.id DESC
        """).fetchall()

    content = """
    <div class="card">
        <h2>Attendance Reports</h2>
        <table>
            <tr><th>Student</th><th>Date</th><th>Time</th></tr>
    """
    for row in rows:
        content += f"""
        <tr>
            <td>{row['name']}</td>
            <td>{row['date']}</td>
            <td>{row['time']}</td>
        </tr>
        """
    if not rows:
        content += "<tr><td colspan='3'>No attendance records yet.</td></tr>"
    content += "</table></div>"
    return page("Attendance Reports", content)

    if name == "__main__":
     app.run(debug=True, host="0.0.0.0", port=5000)