from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    send_from_directory,
    session,
    jsonify
)

import os
import shutil
import requests
import sqlite3

from functools import wraps

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename

from pypdf import PdfReader
from docx import Document


# =========================================================
# APP
# =========================================================

app = Flask(__name__)

app.secret_key = "studydesk-secret-key-change-later"


# =========================================================
# FOLDERS
# =========================================================

BASE_STUDY_FOLDER = "study_files"

os.makedirs(
    BASE_STUDY_FOLDER,
    exist_ok=True
)


# =========================================================
# DATABASE
# =========================================================

DATABASE = "database.db"


def get_db():

    conn = sqlite3.connect(DATABASE)

    conn.row_factory = sqlite3.Row

    return conn


def init_database():

    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            task TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS timeline_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            description TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT DEFAULT 'My Rough Work',
            content TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()

    conn.close()


init_database()


# =========================================================
# USER STUDY FOLDER
# =========================================================

def get_user_study_folder():

    user_id = session["user_id"]

    folder = os.path.join(
        BASE_STUDY_FOLDER,
        str(user_id)
    )

    os.makedirs(
        folder,
        exist_ok=True
    )

    return folder


# =========================================================
# LOGIN REQUIRED
# =========================================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:

            return redirect(
                url_for("login")
            )

        return function(*args, **kwargs)

    return wrapper


# =========================================================
# REGISTER
# =========================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        if not name or not email or not password:

            return render_template(
                "register.html",
                error="Please fill in all fields."
            )

        # =================================================
        # PASSWORD HASHING
        # =================================================

        hashed_password = generate_password_hash(password)

        try:

            conn = get_db()

            cursor = conn.execute(
                """
                INSERT INTO users
                (name, email, password)
                VALUES (?, ?, ?)
                """,
                (
                    name,
                    email,
                    hashed_password
                )
            )

            user_id = cursor.lastrowid

            conn.commit()

            conn.close()

            # Create user's study folder

            os.makedirs(
                os.path.join(
                    BASE_STUDY_FOLDER,
                    str(user_id)
                ),
                exist_ok=True
            )

            return redirect(
                url_for("login")
            )

        except sqlite3.IntegrityError:

            return render_template(
                "register.html",
                error="An account with this email already exists."
            )

    return render_template(
        "register.html"
    )


# =========================================================
# LOGIN
# =========================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        conn = get_db()

        user = conn.execute(
            """
            SELECT *
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(
            user["password"],
            password
        ):

            session.clear()

            session["user_id"] = user["id"]

            session["user_name"] = user["name"]

            os.makedirs(
                os.path.join(
                    BASE_STUDY_FOLDER,
                    str(user["id"])
                ),
                exist_ok=True
            )

            return redirect(
                url_for("home")
            )

        return render_template(
            "login.html",
            error="Invalid email or password."
        )

    return render_template(
        "login.html"
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("login")
    )


# =========================================================
# HOME
# =========================================================

@app.route("/")
@login_required
def home():

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name")
    )


# =========================================================
# STUDY
# =========================================================

@app.route("/study")
@login_required
def study():

    study_folder = get_user_study_folder()

    folders = [

        folder

        for folder in os.listdir(
            study_folder
        )

        if os.path.isdir(
            os.path.join(
                study_folder,
                folder
            )
        )

    ]

    return render_template(
        "study.html",
        folders=folders
    )


# =========================================================
# CREATE STUDY FOLDER
# =========================================================

@app.route(
    "/study/create",
    methods=["POST"]
)
@login_required
def create_study_folder():

    folder_name = request.form.get(
        "folder_name",
        ""
    ).strip()

    if folder_name:

        folder_name = secure_filename(
            folder_name
        )

        if folder_name:

            user_study_folder = get_user_study_folder()

            folder_path = os.path.join(
                user_study_folder,
                folder_name
            )

            os.makedirs(
                folder_path,
                exist_ok=True
            )

    return redirect(
        url_for("study")
    )


# =========================================================
# OPEN STUDY FOLDER
# =========================================================

@app.route(
    "/study/folder/<folder>"
)
@login_required
def open_study_folder(folder):

    folder = secure_filename(folder)

    user_study_folder = get_user_study_folder()

    folder_path = os.path.join(
        user_study_folder,
        folder
    )

    if not os.path.isdir(folder_path):

        return "Folder not found", 404

    files = [

        file

        for file in os.listdir(
            folder_path
        )

        if os.path.isfile(
            os.path.join(
                folder_path,
                file
            )
        )

    ]

    return render_template(
        "study_folder.html",
        folder=folder,
        files=files
    )


# =========================================================
# UPLOAD FILE INSIDE STUDY FOLDER
# =========================================================

@app.route(
    "/study/folder/<folder>/upload",
    methods=["POST"]
)
@login_required
def upload_study_file(folder):

    folder = secure_filename(folder)

    user_study_folder = get_user_study_folder()

    folder_path = os.path.join(
        user_study_folder,
        folder
    )

    if not os.path.isdir(folder_path):

        return "Folder not found", 404

    file = request.files.get("file")

    if file and file.filename:

        filename = secure_filename(
            file.filename
        )

        if filename:

            file.save(
                os.path.join(
                    folder_path,
                    filename
                )
            )

    return redirect(
        url_for(
            "open_study_folder",
            folder=folder
        )
    )


# =========================================================
# PDF VIEWER
# =========================================================

@app.route(
    "/study/folder/<folder>/view/<filename>"
)
@login_required
def pdf_viewer(
    folder,
    filename
):

    folder = secure_filename(folder)

    filename = secure_filename(filename)

    user_study_folder = get_user_study_folder()

    file_path = os.path.join(
        user_study_folder,
        folder,
        filename
    )

    if not os.path.exists(file_path):

        return "File not found", 404

    if not filename.lower().endswith(".pdf"):

        return "This file is not a PDF", 400

    return render_template(
        "pdf_viewer.html",
        folder=folder,
        filename=filename
    )


# =========================================================
# SERVE PDF
# =========================================================

@app.route(
    "/study/folder/<folder>/pdf/<filename>"
)
@login_required
def serve_study_pdf(
    folder,
    filename
):

    folder = secure_filename(folder)

    filename = secure_filename(filename)

    user_study_folder = get_user_study_folder()

    folder_path = os.path.join(
        user_study_folder,
        folder
    )

    file_path = os.path.join(
        folder_path,
        filename
    )

    if not os.path.exists(file_path):

        return "File not found", 404

    return send_from_directory(
        folder_path,
        filename,
        mimetype="application/pdf",
        as_attachment=False
    )


# =========================================================
# OPEN STUDY FILE
# =========================================================

@app.route(
    "/study/folder/<folder>/file/<filename>"
)
@login_required
def open_study_file(
    folder,
    filename
):

    folder = secure_filename(folder)

    filename = secure_filename(filename)

    user_study_folder = get_user_study_folder()

    file_path = os.path.join(
        user_study_folder,
        folder,
        filename
    )

    if not os.path.exists(file_path):

        return "File not found", 404

    # =====================================================
    # PDF
    # =====================================================

    if filename.lower().endswith(".pdf"):

        return redirect(
            url_for(
                "pdf_viewer",
                folder=folder,
                filename=filename
            )
        )

    # =====================================================
    # DOCX
    # =====================================================

    if filename.lower().endswith(".docx"):

        try:

            document = Document(
                file_path
            )

            paragraphs = []

            for paragraph in document.paragraphs:

                text = paragraph.text.strip()

                if text:

                    paragraphs.append(
                        text
                    )

            return render_template(
                "docx_viewer.html",
                folder=folder,
                filename=filename,
                paragraphs=paragraphs
            )

        except Exception as error:

            print(
                "DOCX ERROR:",
                error
            )

            return (
                f"DOCX ERROR: {error}",
                500
            )

    # =====================================================
    # TEXT FILE
    # =====================================================

    if filename.lower().endswith(".txt"):

        try:

            with open(
                file_path,
                "r",
                encoding="utf-8"
            ) as file:

                content = file.read()

            return render_template(
                "text_viewer.html",
                filename=filename,
                content=content
            )

        except Exception as error:

            return (
                f"TEXT ERROR: {error}",
                500
            )

    # =====================================================
    # OTHER FILES
    # =====================================================

    return send_from_directory(
        os.path.join(
            user_study_folder,
            folder
        ),
        filename,
        as_attachment=False
    )


# =========================================================
# DELETE STUDY FILE
# =========================================================

@app.route(
    "/study/folder/<folder>/file/<filename>/delete",
    methods=["POST"]
)
@login_required
def delete_study_file(
    folder,
    filename
):

    folder = secure_filename(folder)

    filename = secure_filename(filename)

    user_study_folder = get_user_study_folder()

    file_path = os.path.join(
        user_study_folder,
        folder,
        filename
    )

    if os.path.exists(file_path):

        os.remove(file_path)

    return redirect(
        url_for(
            "open_study_folder",
            folder=folder
        )
    )


# =========================================================
# DELETE STUDY FOLDER
# =========================================================

@app.route(
    "/study/folder/<folder>/delete",
    methods=["POST"]
)
@login_required
def delete_study_folder(folder):

    folder = secure_filename(folder)

    user_study_folder = get_user_study_folder()

    folder_path = os.path.join(
        user_study_folder,
        folder
    )

    if os.path.isdir(folder_path):

        shutil.rmtree(
            folder_path
        )

    return redirect(
        url_for("study")
    )


# =========================================================
# TASKS
# =========================================================

@app.route("/tasks")
@login_required
def tasks():

    conn = get_db()

    tasks_data = conn.execute(
        """
        SELECT id, task, completed
        FROM tasks
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    tasks_list = [

        {
            "id": task["id"],
            "task": task["task"],
            "completed": bool(
                task["completed"]
            )
        }

        for task in tasks_data

    ]

    return render_template(
        "tasks.html",
        tasks=tasks_list
    )


# =========================================================
# ADD TASK
# =========================================================

@app.route(
    "/tasks/add",
    methods=["POST"]
)
@login_required
def add_task():

    task_text = request.form.get(
        "task",
        ""
    ).strip()

    if task_text:

        conn = get_db()

        conn.execute(
            """
            INSERT INTO tasks
            (user_id, task, completed)
            VALUES (?, ?, ?)
            """,
            (
                session["user_id"],
                task_text,
                0
            )
        )

        conn.commit()

        conn.close()

    return redirect(
        url_for("tasks")
    )


# =========================================================
# COMPLETE TASK
# =========================================================

@app.route(
    "/tasks/complete/<int:task_id>",
    methods=["POST"]
)
@login_required
def complete_task(task_id):

    conn = get_db()

    task = conn.execute(
        """
        SELECT *
        FROM tasks
        WHERE id = ?
        AND user_id = ?
        """,
        (
            task_id,
            session["user_id"]
        )
    ).fetchone()

    if task:

        new_status = (
            0
            if task["completed"]
            else 1
        )

        conn.execute(
            """
            UPDATE tasks
            SET completed = ?
            WHERE id = ?
            AND user_id = ?
            """,
            (
                new_status,
                task_id,
                session["user_id"]
            )
        )

        conn.commit()

    conn.close()

    return redirect(
        url_for("tasks")
    )


# =========================================================
# DELETE TASK
# =========================================================

@app.route(
    "/tasks/delete/<int:task_id>",
    methods=["POST"]
)
@login_required
def delete_task(task_id):

    conn = get_db()

    conn.execute(
        """
        DELETE FROM tasks
        WHERE id = ?
        AND user_id = ?
        """,
        (
            task_id,
            session["user_id"]
        )
    )

    conn.commit()

    conn.close()

    return redirect(
        url_for("tasks")
    )


# =========================================================
# TIMELINE
# =========================================================

@app.route("/timeline")
@login_required
def timeline():

    conn = get_db()

    events_data = conn.execute(
        """
        SELECT id, title, date, description
        FROM timeline_events
        WHERE user_id = ?
        ORDER BY date ASC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    events = [

        {
            "id": event["id"],
            "title": event["title"],
            "date": event["date"],
            "description": event["description"]
        }

        for event in events_data

    ]

    return render_template(
        "timeline.html",
        events=events
    )


# =========================================================
# ADD TIMELINE
# =========================================================

@app.route(
    "/timeline/add",
    methods=["POST"]
)
@login_required
def add_timeline_event():

    title = request.form.get(
        "title",
        ""
    ).strip()

    date = request.form.get(
        "date",
        ""
    ).strip()

    description = request.form.get(
        "description",
        ""
    ).strip()

    if title and date:

        conn = get_db()

        conn.execute(
            """
            INSERT INTO timeline_events
            (user_id, title, date, description)
            VALUES (?, ?, ?, ?)
            """,
            (
                session["user_id"],
                title,
                date,
                description
            )
        )

        conn.commit()

        conn.close()

    return redirect(
        url_for("timeline")
    )


# =========================================================
# DELETE TIMELINE
# =========================================================

@app.route(
    "/timeline/delete/<int:event_id>",
    methods=["POST"]
)
@login_required
def delete_timeline_event(event_id):

    conn = get_db()

    conn.execute(
        """
        DELETE FROM timeline_events
        WHERE id = ?
        AND user_id = ?
        """,
        (
            event_id,
            session["user_id"]
        )
    )

    conn.commit()

    conn.close()

    return redirect(
        url_for("timeline")
    )


# =========================================================
# CALCULATOR
# =========================================================

@app.route("/calculator")
@login_required
def calculator():

    return render_template(
        "calculator.html"
    )


# =========================================================
# NOTEPAD
# =========================================================

@app.route("/notepad")
@login_required
def notepad():

    conn = get_db()

    notes = conn.execute(
        """
        SELECT id,
               title,
               content,
               created_at,
               updated_at
        FROM notes
        WHERE user_id = ?
        ORDER BY updated_at DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template(
        "notepad.html",
        notes=notes,
        active_note=None
    )


# =========================================================
# VIEW NOTE
# =========================================================

@app.route(
    "/notepad/view/<int:note_id>"
)
@login_required
def view_note(note_id):

    conn = get_db()

    note = conn.execute(
        """
        SELECT id,
               title,
               content,
               created_at,
               updated_at
        FROM notes
        WHERE id = ?
        AND user_id = ?
        """,
        (
            note_id,
            session["user_id"]
        )
    ).fetchone()

    notes = conn.execute(
        """
        SELECT id,
               title,
               content,
               created_at,
               updated_at
        FROM notes
        WHERE user_id = ?
        ORDER BY updated_at DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    if not note:

        return "Note not found", 404

    return render_template(
        "notepad.html",
        notes=notes,
        active_note=note
    )


# =========================================================
# CREATE NOTE
# =========================================================

@app.route(
    "/notepad/create",
    methods=["POST"]
)
@login_required
def create_note():

    data = request.get_json(
        silent=True
    ) or {}

    title = str(
        data.get(
            "title",
            "My Rough Work"
        )
    ).strip()

    content = data.get(
        "content",
        ""
    )

    if not title:

        title = "My Rough Work"

    conn = get_db()

    cursor = conn.execute(
        """
        INSERT INTO notes
        (
            user_id,
            title,
            content
        )
        VALUES (?, ?, ?)
        """,
        (
            session["user_id"],
            title,
            content
        )
    )

    note_id = cursor.lastrowid

    conn.commit()

    conn.close()

    return jsonify({
        "success": True,
        "id": note_id,
        "redirect": url_for(
            "view_note",
            note_id=note_id
        )
    })


# =========================================================
# SAVE NOTE
# =========================================================

@app.route(
    "/notepad/save/<int:note_id>",
    methods=["POST"]
)
@login_required
def save_note(note_id):

    data = request.get_json(
        silent=True
    ) or {}

    title = str(
        data.get(
            "title",
            "My Rough Work"
        )
    ).strip()

    content = data.get(
        "content",
        ""
    )

    if not title:

        title = "My Rough Work"

    conn = get_db()

    note = conn.execute(
        """
        SELECT id
        FROM notes
        WHERE id = ?
        AND user_id = ?
        """,
        (
            note_id,
            session["user_id"]
        )
    ).fetchone()

    if not note:

        conn.close()

        return jsonify({
            "success": False,
            "error": "Note not found."
        }), 404

    conn.execute(
        """
        UPDATE notes
        SET title = ?,
            content = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        AND user_id = ?
        """,
        (
            title,
            content,
            note_id,
            session["user_id"]
        )
    )

    conn.commit()

    conn.close()

    return jsonify({
        "success": True,
        "message": "Note saved successfully.",
        "id": note_id,
        "redirect": url_for(
            "view_note",
            note_id=note_id
        )
    })


# =========================================================
# DELETE NOTE
# =========================================================

@app.route(
    "/notepad/delete/<int:note_id>",
    methods=["POST"]
)
@login_required
def delete_note(note_id):

    conn = get_db()

    conn.execute(
        """
        DELETE FROM notes
        WHERE id = ?
        AND user_id = ?
        """,
        (
            note_id,
            session["user_id"]
        )
    )

    conn.commit()

    conn.close()

    return jsonify({
        "success": True,
        "message": "Note deleted successfully."
    })


# =========================================================
# AI CHAT
# =========================================================

@app.route("/chat")
@login_required
def chat():

    study_folder = get_user_study_folder()

    files = []

    for folder in os.listdir(
        study_folder
    ):

        folder_path = os.path.join(
            study_folder,
            folder
        )

        if not os.path.isdir(
            folder_path
        ):

            continue

        for filename in os.listdir(
            folder_path
        ):

            if filename.lower().endswith(
                ".pdf"
            ):

                files.append({

                    "name":
                        f"{folder} / {filename}",

                    "path":
                        f"{folder}/{filename}"

                })

    return render_template(
        "chat.html",
        files=files
    )


# =========================================================
# AI ASK
# =========================================================

@app.route(
    "/ask",
    methods=["POST"]
)
@login_required
def ask():

    uploaded_file = request.files.get("file")

    data = request.get_json(
        silent=True
    ) or {}

    user_message = (
        data.get("message", "").strip()
        if not uploaded_file
        else request.form.get("message", "").strip()
    )

    if not user_message:

        return jsonify({
            "reply": "Please enter a question."
        }), 400

    pdf_text = ""

    # Directly uploaded document
    if uploaded_file and uploaded_file.filename:

        filename = uploaded_file.filename.lower()

        try:

            if filename.endswith(".pdf"):

                reader = PdfReader(
                    uploaded_file.stream
                )

                for page in reader.pages:

                    text = page.extract_text()

                    if text:
                        pdf_text += text + "\n"

            elif filename.endswith(".docx"):

                document = Document(
                    uploaded_file.stream
                )

                for paragraph in document.paragraphs:

                    if paragraph.text.strip():
                        pdf_text += (
                            paragraph.text +
                            "\n"
                        )

            elif filename.endswith(".txt"):

                pdf_text = uploaded_file.read().decode(
                    "utf-8",
                    errors="ignore"
                )

            else:

                return jsonify({
                    "reply":
                        "Please upload a PDF, DOCX, or TXT file."
                }), 400

        except Exception as error:

            print(
                "DOCUMENT ERROR:",
                error
            )

            return jsonify({
                "reply":
                    "Unable to read this document."
            }), 400

    # Existing StudyDesk file selection, kept for compatibility
    else:

        selected_file = (
            data.get("file", "").strip()
        )

        if selected_file:

            parts = selected_file.split(
                "/",
                1
            )

            if len(parts) == 2:

                folder = secure_filename(
                    parts[0]
                )

                filename = secure_filename(
                    parts[1]
                )

                study_folder = get_user_study_folder()

                file_path = os.path.join(
                    study_folder,
                    folder,
                    filename
                )

                if os.path.exists(file_path):

                    try:

                        if filename.lower().endswith(".pdf"):

                            reader = PdfReader(
                                file_path
                            )

                            for page in reader.pages:

                                text = page.extract_text()

                                if text:
                                    pdf_text += (
                                        text +
                                        "\n"
                                    )

                        elif filename.lower().endswith(".docx"):

                            document = Document(
                                file_path
                            )

                            for paragraph in document.paragraphs:

                                if paragraph.text.strip():
                                    pdf_text += (
                                        paragraph.text +
                                        "\n"
                                    )

                        elif filename.lower().endswith(".txt"):

                            with open(
                                file_path,
                                "r",
                                encoding="utf-8",
                                errors="ignore"
                            ) as file:

                                pdf_text = file.read()

                    except Exception as error:

                        print(
                            "DOCUMENT ERROR:",
                            error
                        )

    if not pdf_text.strip():

        prompt = user_message

    else:

        prompt = f"""
You are StudyDesk AI.

Use the uploaded study document below
to answer the student's question.

DOCUMENT:

{pdf_text}

STUDENT QUESTION:

{user_message}

Give a clear, simple and useful answer
suitable for a student.
"""

    try:

        response = requests.post(
            "http://localhost:11434/api/generate",

            json={
                "model": "llama3.2",
                "prompt": prompt,
                "stream": False
            },

            timeout=120
        )

        response.raise_for_status()

        ai_data = response.json()

        return jsonify({
            "reply":
                ai_data.get(
                    "response",
                    "No response from AI."
                )
        })

    except Exception as error:

        print(
            "OLLAMA ERROR:",
            error
        )

        return jsonify({
            "reply":
                "Sorry, I couldn't connect "
                "to the AI right now. "
                "Make sure Ollama is running."
        }), 500


# =========================================================
# GENERATE STUDY NOTES
# =========================================================


# =========================================================
# AI QUIZ
# =========================================================

@app.route(
    "/generate-quiz",
    methods=["POST"]
)
@login_required
def generate_quiz():

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        return jsonify({
            "quiz": "Please select a PDF, DOCX, or TXT file first."
        }), 400

    filename = uploaded_file.filename.lower()

    try:

        document_text = ""

        if filename.endswith(".pdf"):

            reader = PdfReader(uploaded_file.stream)

            for page in reader.pages:
                text = page.extract_text()
                if text:
                    document_text += text + "\n"

        elif filename.endswith(".docx"):

            document = Document(uploaded_file.stream)

            for paragraph in document.paragraphs:
                if paragraph.text.strip():
                    document_text += paragraph.text + "\n"

            for table in document.tables:
                for row in table.rows:
                    row_text = " | ".join(
                        cell.text.strip()
                        for cell in row.cells
                    )
                    if row_text.strip():
                        document_text += row_text + "\n"

        elif filename.endswith(".txt"):

            document_text = uploaded_file.read().decode(
                "utf-8",
                errors="ignore"
            )

        else:

            return jsonify({
                "quiz": "Please select a PDF, DOCX, or TXT file."
            }), 400

        if not document_text.strip():
            return jsonify({
                "quiz": "Unable to read this document."
            }), 400

        prompt = f"""
You are StudyDesk AI.

Create a 5-question multiple-choice quiz from this study material.

For every question provide:
- Question
- Four options: A, B, C, D
- Correct answer
- One short explanation

Keep the questions student-friendly and based only on the document.

DOCUMENT:

{document_text}
"""

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "llama3.2",
                "prompt": prompt,
                "stream": False
            },
            timeout=120
        )

        response.raise_for_status()

        data = response.json()

        return jsonify({
            "quiz": data.get(
                "response",
                "No quiz generated."
            )
        })

    except Exception as error:

        print("QUIZ ERROR:", error)

        return jsonify({
            "quiz":
                "Unable to generate quiz. "
                "Make sure Ollama is running."
        }), 500


# =========================================================
# AI FLASHCARDS
# =========================================================

@app.route(
    "/generate-flashcards",
    methods=["POST"]
)
@login_required
def generate_flashcards():

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        return jsonify({
            "flashcards":
                "Please select a PDF, DOCX, or TXT file first."
        }), 400

    filename = uploaded_file.filename.lower()

    try:

        document_text = ""

        if filename.endswith(".pdf"):

            reader = PdfReader(uploaded_file.stream)

            for page in reader.pages:
                text = page.extract_text()
                if text:
                    document_text += text + "\n"

        elif filename.endswith(".docx"):

            document = Document(uploaded_file.stream)

            for paragraph in document.paragraphs:
                if paragraph.text.strip():
                    document_text += paragraph.text + "\n"

            for table in document.tables:
                for row in table.rows:
                    row_text = " | ".join(
                        cell.text.strip()
                        for cell in row.cells
                    )
                    if row_text.strip():
                        document_text += row_text + "\n"

        elif filename.endswith(".txt"):

            document_text = uploaded_file.read().decode(
                "utf-8",
                errors="ignore"
            )

        else:

            return jsonify({
                "flashcards":
                    "Please select a PDF, DOCX, or TXT file."
            }), 400

        if not document_text.strip():
            return jsonify({
                "flashcards":
                    "Unable to read this document."
            }), 400

        prompt = f"""
You are StudyDesk AI.

Create 8 useful study flashcards from this material.

Format every card exactly like:

CARD 1
QUESTION: ...
ANSWER: ...

CARD 2
QUESTION: ...
ANSWER: ...

Keep answers short and easy to revise.
Use only information from the document.

DOCUMENT:

{document_text}
"""

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "llama3.2",
                "prompt": prompt,
                "stream": False
            },
            timeout=120
        )

        response.raise_for_status()

        data = response.json()

        return jsonify({
            "flashcards": data.get(
                "response",
                "No flashcards generated."
            )
        })

    except Exception as error:

        print("FLASHCARD ERROR:", error)

        return jsonify({
            "flashcards":
                "Unable to generate flashcards. "
                "Make sure Ollama is running."
        }), 500


@app.route(
    "/generate-notes",
    methods=["POST"]
)
@login_required
def generate_notes():

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:

        return jsonify({
            "notes": "Please select a PDF, DOCX, or TXT file first."
        }), 400

    filename = uploaded_file.filename.lower()

    try:

        document_text = ""

        # PDF
        if filename.endswith(".pdf"):

            reader = PdfReader(
                uploaded_file.stream
            )

            for page in reader.pages:

                text = page.extract_text()

                if text:
                    document_text += (
                        text +
                        "\n"
                    )

        # DOCX
        elif filename.endswith(".docx"):

            document = Document(
                uploaded_file.stream
            )

            for paragraph in document.paragraphs:

                if paragraph.text.strip():

                    document_text += (
                        paragraph.text +
                        "\n"
                    )

            # Also read simple table content.
            for table in document.tables:

                for row in table.rows:

                    row_text = " | ".join(
                        cell.text.strip()
                        for cell in row.cells
                    )

                    if row_text.strip():

                        document_text += (
                            row_text +
                            "\n"
                        )

        # TXT
        elif filename.endswith(".txt"):

            document_text = (
                uploaded_file
                .read()
                .decode(
                    "utf-8",
                    errors="ignore"
                )
            )

        else:

            return jsonify({
                "notes":
                    "Please select a PDF, DOCX, or TXT file."
            }), 400

        if not document_text.strip():

            return jsonify({
                "notes":
                    "Unable to read this document."
            }), 400

        prompt = f"""
You are StudyDesk AI.

Create clear, simple, student-friendly study notes
from the document below.

Include:

1. Main topics
2. Important definitions
3. Key concepts
4. Important points
5. Formulas, if present
6. Short revision points

Use clear headings and bullet points.
Keep the language easy to understand.
Do not invent information that is not present
in the document.

DOCUMENT:

{document_text}
"""

        response = requests.post(

            "http://localhost:11434/api/generate",

            json={
                "model": "llama3.2",
                "prompt": prompt,
                "stream": False
            },

            timeout=120

        )

        response.raise_for_status()

        ai_data = response.json()

        return jsonify({

            "notes":
                ai_data.get(
                    "response",
                    "No notes generated."
                )

        })

    except Exception as error:

        print(
            "NOTES ERROR:",
            error
        )

        return jsonify({

            "notes":
                "Unable to generate notes. "
                "Make sure Ollama is running."

        }), 500


# =========================================================
# START
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=False
    )
