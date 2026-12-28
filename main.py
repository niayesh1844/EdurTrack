from flask import Flask, request, redirect, url_for, session, render_template_string, send_file, jsonify
import sqlite3
import qrcode
import secrets
import io
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "attendance.db"

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD_HASH = generate_password_hash("EduTrack123")


# ---------------- DATABASE ----------------

def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def now_time():
    try:
        return datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT DEFAULT '',
            class_name TEXT DEFAULT '',
            student_code TEXT DEFAULT '',
            token TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        )
    """)

    columns = [
        row["name"] for row in
        cur.execute("PRAGMA table_info(students)").fetchall()
    ]

    needed_columns = {
        "name": "TEXT DEFAULT ''",
        "class_name": "TEXT DEFAULT ''",
        "student_code": "TEXT DEFAULT ''",
        "token": "TEXT DEFAULT ''",
        "created_at": "TEXT DEFAULT ''"
    }

    for column, definition in needed_columns.items():
        if column not in columns:
            cur.execute(
                f"ALTER TABLE students ADD COLUMN {column} {definition}"
            )

    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            class_name TEXT DEFAULT '',
            device_id TEXT DEFAULT '',
            event_time TEXT NOT NULL
        )
    """)

    old_students = cur.execute(
        "SELECT id, token FROM students"
    ).fetchall()

    for student in old_students:
        if not student["token"]:
            cur.execute(
                "UPDATE students SET token=? WHERE id=?",
                (secrets.token_urlsafe(24), student["id"])
            )

    db.commit()
    db.close()


init_db()


# ---------------- DESIGN ----------------

STYLE = """
<style>
* { box-sizing: border-box; }
body {
    margin: 0;
    background: #101a2d;
    color: #f5f0df;
    font-family: Tahoma, Arial, sans-serif;
    direction: rtl;
}
header {
    background: #172641;
    padding: 22px;
    text-align: center;
    border-bottom: 3px solid #c9a65b;
}
header h1 { color: #e4c477; margin: 0; }
header p { margin-bottom: 0; }
nav {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 9px;
    padding: 15px;
    background: #142039;
}
a, button {
    display: inline-block;
    background: #c9a65b;
    color: #142039;
    padding: 10px 14px;
    border: 0;
    border-radius: 7px;
    text-decoration: none;
    cursor: pointer;
    font-weight: bold;
    font-size: 14px;
}
a:hover, button:hover { background: #e4c477; }
main { max-width: 1000px; margin: 25px auto; padding: 15px; }
.card {
    background: #1b2b48;
    border: 1px solid #52617a;
    border-radius: 12px;
    padding: 20px;
    margin-bottom: 18px;
}
h2, h3 { color: #e4c477; }
input, select {
    width: 100%;
    padding: 12px;
    margin: 8px 0 15px;
    border-radius: 6px;
    border: 1px solid #aeb8c8;
    font-size: 15px;
}
label { display: block; margin-top: 10px; }
table { width: 100%; border-collapse: collapse; }
th, td {
    border: 1px solid #52617a;
    padding: 9px;
    text-align: center;
}
th { color: #e4c477; }
.notice {
    background: #263c5e;
    padding: 12px;
    border-radius: 7px;
    margin: 12px 0;
}
.actions { display: flex; flex-wrap: wrap; gap: 7px; }
.qr { width: 220px; background: white; padding: 10px; }
.small { font-size: 13px; color: #d5d9e2; }
@media(max-width:600px) {
    main { padding: 8px; }
    table { font-size: 11px; }
    th, td { padding: 5px; }
}
</style>
"""


def page(title, content):
    return render_template_string("""
    <!doctype html>
    <html lang="fa">
    <head>
        <meta charset="utf-8">
        <meta name="google-site-verification" content="BOgvQmtuiPooT_7XrOWuXlBSn56kcLrv4I06TwpnYJU" />
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{{ title }} | EduTrack</title>
        """ + STYLE + """
    </head>
    <body>
        <header>
            <h1>EduTrack</h1>
            <p>سامانه هوشمند مدیریت مدرسه</p>
        </header>
        <nav>
            <a href="/">خانه</a>
            <a href="/register">ثبت دانش‌آموز</a>
            <a href="/students">دانش‌آموزان</a>
            <a href="/scanner">اسکنر QR</a>
            <a href="/attendance">گزارش‌ها</a>
            <a href="/logout">خروج</a>
        </nav>
        <main>{{ content|safe }}</main>
    </body>
    </html>
    """, title=title, content=content)


# ---------------- LOGIN ----------------

def login_required(function):
    @wraps(function)
    def wrapper(*args,** kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return function(*args,** kwargs)
    return wrapper

@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if username == ADMIN_USERNAME and check_password_hash(
            ADMIN_PASSWORD_HASH, password
        ):
            session["logged_in"] = True
            return redirect(url_for("home"))

        message = "نام کاربری یا رمز عبور اشتباه است."

    content = f"""
    <div class="card">
        <h2>ورود مدیر</h2>
        <div class="notice">{message}</div>
        <form method="post">
            <label>نام کاربری</label>
            <input name="username" required>
            <label>رمز عبور</label>
            <input name="password" type="password" required>
            <button type="submit">ورود</button>
        </form>
    </div>
    """
    return page("ورود", content)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------- HOME ----------------

@app.route("/")
@login_required
def home():
    db = get_db()
    students_count = db.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    today = now_time()[:10]
    events_count = db.execute(
        "SELECT COUNT(*) FROM attendance_events WHERE event_time LIKE ?",
        (today + "%",)
    ).fetchone()[0]
    db.close()

    content = f"""
    <div class="card">
        <h2>به EduTrack خوش آمدید</h2>
        <p>سامانه مدیریت دانش‌آموزان و حضور و غیاب مدرسه</p>
    </div>
    <div class="card">
        <h3>وضعیت سامانه</h3>
        <p>تعداد دانش‌آموزان: {students_count}</p>
        <p>رویدادهای ثبت‌شده امروز: {events_count}</p>
    </div>
    <div class="card">
        <h3>دسترسی سریع</h3>
        <div class="actions">
            <a href="/register">ثبت دانش‌آموز</a>
            <a href="/students">مدیریت دانش‌آموزان</a>
            <a href="/scanner">اسکن QR</a>
            <a href="/attendance">گزارش‌ها</a>
        </div>
    </div>
    """
    return page("خانه", content)


# ---------------- REGISTER ----------------

@app.route("/register", methods=["GET", "POST"])
@login_required
def register():
    message = ""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        class_name = request.form.get("class_name", "").strip()
        student_code = request.form.get("student_code", "").strip()
        if name:
            db = get_db()
            db.execute("""
                INSERT INTO students
                (name, class_name, student_code, token, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                name, class_name, student_code,
                secrets.token_urlsafe(24), now_time()
            ))
            db.commit()
            db.close()
            return redirect(url_for("students"))

        message = "نام دانش‌آموز را وارد کنید."

    content = f"""
    <div class="card">
        <h2>ثبت دانش‌آموز جدید</h2>
        <div class="notice">{message}</div>
        <form method="post">
            <label>نام و نام خانوادگی</label>
            <input name="name" required>
            <label>کلاس</label>
            <input name="class_name" placeholder="مثلاً دهم کامپیوتر">
            <label>شماره دانش‌آموزی</label>
            <input name="student_code">
            <button type="submit">ثبت دانش‌آموز</button>
        </form>
    </div>
    """
    return page("ثبت دانش‌آموز", content)


# ---------------- STUDENTS ----------------

@app.route("/students")
@login_required
def students():
    search = request.args.get("q", "").strip()

    db = get_db()
    rows = db.execute("""
        SELECT * FROM students
        WHERE name LIKE ? OR class_name LIKE ? OR student_code LIKE ?
        ORDER BY id DESC
    """, (
        f"%{search}%", f"%{search}%", f"%{search}%"
    )).fetchall()
    db.close()

    table_rows = ""

    for student in rows:
        table_rows += f"""
        <tr>
            <td>{student['id']}</td>
            <td>{student['name'] or ''}</td>
            <td>{student['class_name'] or ''}</td>
            <td>{student['student_code'] or ''}</td>
            <td>
                <div class="actions">
                    <a href="/qr/{student['id']}">کارت QR</a>
                    <a href="/edit/{student['id']}">ویرایش</a>
                    <a href="/delete/{student['id']}"
                       onclick="return confirm('حذف شود؟')">حذف</a>
                </div>
            </td>
        </tr>
        """

    content = f"""
    <div class="card">
        <h2>مدیریت دانش‌آموزان</h2>
        <form method="get">
            <label>جست‌وجو</label>
            <input name="q" value="{search}" placeholder="نام، کلاس یا شماره">
            <button type="submit">جست‌وجو</button>
        </form>
        <p>تعداد نتایج: {len(rows)}</p>
        <table>
            <tr>
                <th>شناسه</th><th>نام</th><th>کلاس</th>
                <th>شماره دانش‌آموزی</th><th>عملیات</th>
            </tr>
            {table_rows}
        </table>
    </div>
    """
    return page("دانش‌آموزان", content)


# ---------------- EDIT ----------------

@app.route("/edit/<int:student_id>", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    db = get_db()
    student = db.execute(
        "SELECT * FROM students WHERE id=?",
        (student_id,)
    ).fetchone()

    if student is None:
        db.close()
        return "دانش‌آموز پیدا نشد.", 404

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        class_name = request.form.get("class_name", "").strip()
        student_code = request.form.get("student_code", "").strip()

        if name:
            db.execute("""
                UPDATE students
                SET name=?, class_name=?, student_code=?
                WHERE id=?
            """, (name, class_name, student_code, student_id))
            db.commit()
            db.close()
            return redirect(url_for("students"))

    content = f"""
    <div class="card">
        <h2>ویرایش دانش‌آموز</h2>
        <form method="post">
            <label>نام</label>
            <input name="name" value="{student['name'] or ''}" required>
            <label>کلاس</label>
            <input name="class_name" value="{student['class_name'] or ''}">
            <label>شماره دانش‌آموزی</label>
            <input name="student_code" value="{student['student_code'] or ''}">
            <button type="submit">ذخیره تغییرات</button>
        </form>
    </div>
    """
    db.close()
    return page("ویرایش", content)


# ---------------- DELETE ----------------

@app.route("/delete/<int:student_id>")
@login_required
def delete_student(student_id):
    db = get_db()
    db.execute("DELETE FROM students WHERE id=?", (student_id,))
    db.commit()
    db.close()
    return redirect(url_for("students"))


# ---------------- QR CARD ----------------

@app.route("/qr/<int:student_id>")
@login_required
def student_qr(student_id):
    db = get_db()
    student = db.execute(
        "SELECT * FROM students WHERE id=?",
        (student_id,)
    ).fetchone()
    db.close()

    if student is None:
        return "دانش‌آموز پیدا نشد.", 404

    content = f"""
    <div class="card" style="text-align:center">
        <h2>کارت شناسایی QR</h2>
        <h3>{student['name'] or ''}</h3>
        <p>کلاس: {student['class_name'] or 'ثبت نشده'}</p>
        <img class="qr" src="/qr-image/{student_id}">
        <p class="small">این QR مخصوص همین دانش‌آموز است.</p>
        <button onclick="window.print()">چاپ کارت</button>
    </div>
    """
    return page("کارت QR", content)


@app.route("/qr-image/<int:student_id>")
@login_required
def qr_image(student_id):
    db = get_db()
    student = db.execute(
        "SELECT token FROM students WHERE id=?",
        (student_id,)
    ).fetchone()
    db.close()

    if student is None:
        return "یافت نشد.", 404

    image = qrcode.make(student["token"])
    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)

    return send_file(output, mimetype="image/png")


# ---------------- SCANNER ----------------

@app.route("/scanner")
@login_required
def scanner():
    content = """
    <div class="card">
        <h2>اسکنر QR آزمایشی</h2>

        <label>نوع رویداد</label>
        <select id="event_type">
            <option value="ورود به مدرسه">ورود به مدرسه</option>
            <option value="خروج از مدرسه">خروج از مدرسه</option>
            <option value="حضور در کلاس">حضور در کلاس</option>
        </select>

        <label>نام کلاس</label>
        <input id="class_name" placeholder="مثلاً دهم کامپیوتر">

        <label>شناسه دستگاه</label>
        <input id="device_id" value="اسکنر آزمایشی ۱">

        <div id="reader" style="width:100%;max-width:500px"></div>
        <div class="notice" id="result">برای شروع، دوربین را فعال کنید.</div>

        <button onclick="startScanner()">شروع دوربین</button>
        <button onclick="stopScanner()">توقف دوربین</button>
    </div>

    <script src="https://unpkg.com/html5-qrcode"></script>
    <script>
    let scanner = null;
    let busy = false;

    async function sendToken(token) {
        if (busy) return;
        busy = true;

        const result = document.getElementById("result");
        result.innerText = "در حال ثبت حضور...";

        try {
            const response = await fetch("/api/scan", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    token: token,
                    event_type: document.getElementById("event_type").value,
                    class_name: document.getElementById("class_name").value,
                    device_id: document.getElementById("device_id").value
                })
            });

            const data = await response.json();
            result.innerText = data.message;
        } catch (error) {
            result.innerText = "خطا در ارتباط با سامانه.";
        }

        setTimeout(() => { busy = false; }, 2500);
    }
    function startScanner() {
        if (!window.Html5Qrcode) {
            document.getElementById("result").innerText =
                "کتابخانه اسکن بارگذاری نشد. اینترنت را بررسی کنید.";
            return;
        }

        if (scanner) return;

        scanner = new Html5Qrcode("reader");

        scanner.start(
            {facingMode: "environment"},
{fps: 10, qrbox: {width: 230, height: 230}},
            (decodedText) => sendToken(decodedText),
              () => {}
        ).catch(() => {
            document.getElementById("result").innerText =
                "دوربین فعال نشد. اجازه دسترسی دوربین را بررسی کنید.";
            scanner = null;
        });
    }

    function stopScanner() {
        if (scanner) {
            scanner.stop().then(() => {
                scanner.clear();
                scanner = null;
                document.getElementById("result").innerText =
                    "دوربین متوقف شد.";
            }).catch(() => {});
        }
    }
    </script>
    """
    return page("اسکنر QR", content)


# ---------------- SAVE SCAN ----------------

@app.route("/api/scan", methods=["POST"])
@login_required
def api_scan():
    data = request.get_json(silent=True) or {}

    token = str(data.get("token", "")).strip()
    event_type = str(data.get("event_type", "")).strip()
    class_name = str(data.get("class_name", "")).strip()
    device_id = str(data.get("device_id", "")).strip()

    allowed_events = [
        "ورود به مدرسه",
        "خروج از مدرسه",
        "حضور در کلاس"
    ]

    if not token or event_type not in allowed_events:
        return jsonify({"message": "اطلاعات اسکن معتبر نیست."}), 400

    if event_type == "حضور در کلاس" and not class_name:
        return jsonify({"message": "نام کلاس را وارد کنید."}), 400

    db = get_db()

    student = db.execute(
        "SELECT * FROM students WHERE token=?",
        (token,)
    ).fetchone()

    if student is None:
        db.close()
        return jsonify({"message": "QR در سامانه ثبت نشده است."}), 404

    last = db.execute("""
        SELECT event_time FROM attendance_events
        WHERE student_id=? AND event_type=? AND class_name=?
        ORDER BY id DESC LIMIT 1
    """, (student["id"], event_type, class_name)).fetchone()

    if last:
        try:
            last_time = datetime.strptime(
                last["event_time"], "%Y-%m-%d %H:%M:%S"
            )
            current_time = datetime.strptime(
                now_time(), "%Y-%m-%d %H:%M:%S"
            )
            if (current_time - last_time).total_seconds() < 60:
                db.close()
                return jsonify({
                    "message": "این رویداد همین چند لحظه قبل ثبت شده است."
                })
        except ValueError:
            pass

    db.execute("""
        INSERT INTO attendance_events
        (student_id, event_type, class_name, device_id, event_time)
        VALUES (?, ?, ?, ?, ?)
    """, (
        student["id"],
        event_type,
        class_name,
        device_id,
        now_time()
    ))

    db.commit()
    db.close()

    return jsonify({
        "message": "حضور " + str(student["name"]) + " ثبت شد."
    })


# ---------------- ATTENDANCE REPORT ----------------

@app.route("/attendance")
@login_required
def attendance():
    date_filter = request.args.get("date", "").strip()
    event_filter = request.args.get("event_type", "").strip()

    query = """
        SELECT attendance_events.*, students.name, students.student_code
        FROM attendance_events
        LEFT JOIN students ON students.id=attendance_events.student_id
        WHERE 1=1
    """

    params = []

    if date_filter:
        query += " AND attendance_events.event_time LIKE ?"
        params.append(date_filter + "%")

    if event_filter:
        query += " AND attendance_events.event_type=?"
        params.append(event_filter)

    query += " ORDER BY attendance_events.id DESC"

    db = get_db()
    rows = db.execute(query, params).fetchall()
    db.close()

    table_rows = ""
    for row in rows:
        table_rows += f"""
        <tr>
            <td>{row['name'] or 'نامشخص'}</td>
            <td>{row['student_code'] or ''}</td>
            <td>{row['event_type']}</td>
            <td>{row['class_name'] or '-'}</td>
            <td>{row['device_id'] or '-'}</td>
            <td>{row['event_time']}</td>
        </tr>
        """

    content = f"""
    <div class="card">
        <h2>گزارش حضور و غیاب</h2>
        <form method="get">
            <label>تاریخ (مثلاً 2026-12-28)</label>
            <input name="date" value="{date_filter}" placeholder="سال-ماه-روز">

            <label>نوع رویداد</label>
            <select name="event_type">
                <option value="">همه رویدادها</option>
                <option value="ورود به مدرسه">ورود به مدرسه</option>
                <option value="خروج از مدرسه">خروج از مدرسه</option>
                <option value="حضور در کلاس">حضور در کلاس</option>
            </select>

            <button type="submit">نمایش گزارش</button>
        </form>

        <p>تعداد رویدادها: {len(rows)}</p>
        <a href="/export">دریافت خروجی اکسل</a>

        <br><br>

        <table>
            <tr>
                <th>نام</th>
                <th>شماره دانش‌آموزی</th>
                <th>نوع رویداد</th>
                <th>کلاس</th>
                <th>دستگاه</th>
                <th>زمان</th>
            </tr>
            {table_rows}
        </table>
    </div>
    """

    return page("گزارش حضور و غیاب", content)


# ---------------- EXCEL EXPORT ----------------

@app.route("/export")
@login_required
def export_excel():
    try:
        from openpyxl import Workbook
    except ImportError:
        return (
            "کتابخانه اکسل نصب نیست. در ترمینال بنویس: "
            "python -m pip install openpyxl",
            500
        )

    db = get_db()
    rows = db.execute("""
        SELECT students.name, students.class_name,
               students.student_code, attendance_events.event_type,
               attendance_events.device_id, attendance_events.event_time
        FROM attendance_events
        LEFT JOIN students ON students.id=attendance_events.student_id
        ORDER BY attendance_events.id DESC
    """).fetchall()
    db.close()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "گزارش حضور و غیاب"

    sheet.append([
        "نام دانش‌آموز",
        "کلاس",
        "شماره دانش‌آموزی",
        "نوع رویداد",
        "دستگاه",
        "زمان"
    ])

    for row in rows:
        sheet.append([
            row["name"],
            row["class_name"],
            row["student_code"],
            row["event_type"],
            row["device_id"],
            row["event_time"]
        ])

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="EduTrack_Attendance.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# ---------------- HEALTH CHECK ----------------

@app.route("/healthz")
def health():
    return "EduTrack is running."


if __name__ == "__main__":
    app.run(
        debug=True,
        host="0.0.0.0",
        port=5000
    )
    
