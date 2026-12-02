from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3
import os
import random

from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "study_planner_secret_key_2026"

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "studyplanner.db")


# ---------------- MOTIVATIONAL QUOTES ----------------

QUOTES = [
    "Success is the sum of small efforts repeated day in and day out.",
    "The secret of getting ahead is getting started.",
    "Your future is created by what you do today, not tomorrow.",
    "Don't watch the clock; do what it does. Keep going.",
    "Small progress is still progress.",
    "Focus on the step in front of you, not the whole staircase.",
    "Great things are done by a series of small things brought together.",
    "Discipline is choosing what you want most over what you want now.",
    "Believe you can and you're halfway there.",
    "A little progress each day adds up to big results.",
    "The expert in anything was once a beginner.",
    "You don't have to be perfect. You just have to begin.",
    "Study now, shine later.",
    "Consistency turns effort into achievement.",
    "Make today count."
]


# ---------------- DATABASE ----------------

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():

    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            task TEXT NOT NULL,
            due_date TEXT,
            completed INTEGER DEFAULT 0
        )
    """)

    # Add new columns to existing databases if they are missing.

    columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
    ]

    if "study_hours" not in columns:
        conn.execute(
            "ALTER TABLE tasks ADD COLUMN study_hours REAL DEFAULT 1"
        )

    if "time_spent_seconds" not in columns:
        conn.execute(
            "ALTER TABLE tasks ADD COLUMN time_spent_seconds INTEGER DEFAULT 0"
        )

    conn.commit()
    conn.close()


# ---------------- HOME ----------------

@app.route("/")
def home():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# ---------------- REGISTER ----------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not password or not confirm_password:
            flash("Please fill in all fields.")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Password must be at least 6 characters.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db()

        try:
            conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hashed_password)
            )

            conn.commit()

        except sqlite3.IntegrityError:
            conn.close()
            flash("Username already exists.")
            return redirect(url_for("register"))

        conn.close()

        flash("Account created successfully.")
        return redirect(url_for("login"))

    return render_template("register.html")


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["id"]
            session["username"] = user["username"]

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.")

    return render_template("login.html")


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    # Automatic sorting:
    # 1. Pending tasks first.
    # 2. Earliest due date first.
    # 3. Completed tasks last.

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE user_id = ?
        ORDER BY
            completed ASC,
            CASE WHEN due_date IS NULL OR due_date = ''
                THEN 1 ELSE 0 END ASC,
            due_date ASC,
            subject COLLATE NOCASE ASC,
            id DESC
    """, (session["user_id"],)).fetchall()

    conn.close()

    total_tasks = len(tasks)

    completed_count = sum(
        task["completed"] for task in tasks
    )

    pending_count = total_tasks - completed_count

    progress = (
        int((completed_count / total_tasks) * 100)
        if total_tasks else 0
    )

    total_study_seconds = sum(
        task["time_spent_seconds"] or 0
        for task in tasks
    )

    quote = random.choice(QUOTES)

    return render_template(
        "dashboard.html",
        tasks=tasks,
        username=session["username"],
        total_tasks=total_tasks,
        completed_count=completed_count,
        pending_count=pending_count,
        progress=progress,
        total_study_seconds=total_study_seconds,
        quote=quote
    )


# ---------------- ADD TASK ----------------

@app.route("/add_task", methods=["POST"])
def add_task():

    if "user_id" not in session:
        return redirect(url_for("login"))

    subject = request.form.get("subject", "").strip()
    task = request.form.get("task", "").strip()
    due_date = request.form.get("due_date", "").strip()

    try:
        study_hours = float(request.form.get("study_hours", "1"))

        if study_hours <= 0 or study_hours > 24:
            raise ValueError

    except ValueError:
        flash("Study hours must be greater than 0 and no more than 24.")
        return redirect(url_for("dashboard"))

    if not subject or not task:
        flash("Please enter subject and task.")
        return redirect(url_for("dashboard"))

    conn = get_db()

    conn.execute("""
        INSERT INTO tasks
        (user_id, subject, task, due_date, study_hours)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"],
        subject,
        task,
        due_date,
        study_hours
    ))

    conn.commit()
    conn.close()

    flash("Task added successfully.")

    return redirect(url_for("dashboard"))


# ---------------- COMPLETE TASK ----------------

@app.route("/complete/<int:task_id>", methods=["POST"])
def complete_task(task_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    conn.execute("""
        UPDATE tasks
        SET completed = 1
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Task completed.")

    return redirect(url_for("dashboard"))


# ---------------- DELETE TASK ----------------

@app.route("/delete/<int:task_id>", methods=["POST"])
def delete_task(task_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    conn.execute("""
        DELETE FROM tasks
        WHERE id = ? AND user_id = ?
    """, (task_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Task deleted.")

    return redirect(url_for("dashboard"))


# ---------------- SAVE STOPWATCH TIME ----------------

@app.route("/timer/<int:task_id>", methods=["POST"])
def save_timer(task_id):

    if "user_id" not in session:
        return jsonify({"success": False}), 401

    data = request.get_json(silent=True) or {}

    try:
        seconds = int(data.get("seconds", 0))

        if seconds < 0 or seconds > 60:
            return jsonify({"success": False}), 400

    except (ValueError, TypeError):
        return jsonify({"success": False}), 400

    conn = get_db()

    result = conn.execute("""
        UPDATE tasks
        SET time_spent_seconds = time_spent_seconds + ?
        WHERE id = ? AND user_id = ?
    """, (
        seconds,
        task_id,
        session["user_id"]
    ))

    conn.commit()
    conn.close()

    if result.rowcount == 0:
        return jsonify({"success": False}), 404

    return jsonify({"success": True})


# ---------------- RESET STOPWATCH ----------------

@app.route("/timer/reset/<int:task_id>", methods=["POST"])
def reset_timer(task_id):

    if "user_id" not in session:
        return jsonify({"success": False}), 401

    conn = get_db()

    conn.execute("""
        UPDATE tasks
        SET time_spent_seconds = 0
        WHERE id = ? AND user_id = ?
    """, (
        task_id,
        session["user_id"]
    ))

    conn.commit()
    conn.close()

    return jsonify({"success": True})


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ---------------- RUN ----------------

if __name__ == "__main__":

    init_db()

    app.run(debug=True)