import os
import smtplib
from email.mime.text import MIMEText
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, instance_relative_config=True, static_folder='static')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(app.instance_path, 'app.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')

# Ensure instance folder exists (for SQLite)
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)


class Applicant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    course = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending | approved | rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


with app.app_context():
    db.create_all()


# ---------- Helpers ----------

def env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


# ---------- Notifications (Email + SMS) ----------

def send_email(to_email: str, subject: str, body: str):
    """
    Robust SMTP sender:
    - Supports TLS (587) or SSL (465) based on .env
    - Falls back to console printing on any error (never crashes the request)
    - Gmail note: use an APP PASSWORD (not your normal password)
    """
    server = os.getenv('MAIL_SERVER')
    username = os.getenv('MAIL_USERNAME')
    password = os.getenv('MAIL_PASSWORD')
    mail_from = os.getenv('MAIL_FROM', '').strip() or (username or 'no-reply@example.com')
    port = int(os.getenv('MAIL_PORT', '587'))
    use_tls = env_bool('MAIL_USE_TLS', True)
    use_ssl = env_bool('MAIL_USE_SSL', False)

    # If not configured, print to console for demo and return
    if not server or not username or not password:
        print("[EMAIL/DEV] To:", to_email, "| Subject:", subject, "\n", body)
        return

    # Build the message
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'] = subject
    msg['From'] = mail_from
    msg['To'] = to_email

    try:
        if use_ssl:
            # Typical SSL port = 465
            with smtplib.SMTP_SSL(server, port, timeout=20) as smtp:
                smtp.login(username, password)
                smtp.send_message(msg)
        else:
            # Typical TLS port = 587
            with smtplib.SMTP(server, port, timeout=20) as smtp:
                if use_tls:
                    smtp.starttls()
                smtp.login(username, password)
                smtp.send_message(msg)
        print("[EMAIL/SENT] To:", to_email, "| Subject:", subject)
    except smtplib.SMTPAuthenticationError as e:
        # Authentication failed (most common with Gmail if not using App Password)
        print("[EMAIL/AUTH-ERROR]", repr(e))
        print("[EMAIL/TIP] If using Gmail: enable 2FA and use an App Password; "
              "MAIL_USERNAME must be your full gmail; MAIL_FROM should match or be a valid send-as.")
        print("[EMAIL/FALLBACK] To:", to_email, "| Subject:", subject, "\n", body)
    except Exception as e:
        print("[EMAIL/ERROR]", repr(e))
        print("[EMAIL/FALLBACK] To:", to_email, "| Subject:", subject, "\n", body)


def send_sms(to_phone: str, body: str):
    """
    Twilio SMS sender with safe fallback to console when not configured or on error.
    """
    sid = os.getenv('TWILIO_ACCOUNT_SID')
    token = os.getenv('TWILIO_AUTH_TOKEN')
    from_phone = os.getenv('TWILIO_FROM')

    if not sid or not token or not from_phone:
        print("[SMS/DEV] To:", to_phone, "\n", body)
        return

    try:
        from twilio.rest import Client
        client = Client(sid, token)
        client.messages.create(body=body, from_=from_phone, to=to_phone)
        print("[SMS/SENT] To:", to_phone)
    except Exception as e:
        print("[SMS/ERROR]", repr(e))
        print("[SMS/FALLBACK] To:", to_phone, "\n", body)


# ---------- Simple Admin Auth ----------
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin123')


# ---------- Routes ----------

@app.get('/')
def index():
    return render_template('index.html')


@app.post('/apply')
def apply():
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    course = request.form.get('course', '').strip()

    if not all([name, email, phone, course]):
        flash('Please fill in all fields.', 'error')
        return redirect(url_for('index'))

    a = Applicant(name=name, email=email, phone=phone, course=course)
    db.session.add(a)
    db.session.commit()

    # Acknowledgement notifications
    subject = 'Application Received — Student Admission Portal'
    body = (
        f"Hi {name},\n\nWe have received your application for {course}. "
        f"Our admissions team will review it shortly.\n\n— Admissions Office"
    )
    send_email(email, subject, body)
    send_sms(phone, f"Hi {name}, your application for {course} was received. We'll update you soon.")

    return redirect(url_for('success'))


@app.get('/success')
def success():
    return render_template('success.html')


# ----- Admin -----
@app.get('/admin/login')
def admin_login():
    return render_template('admin_login.html')


@app.post('/admin/login')
def admin_login_post():
    pwd = request.form.get('password', '')
    if pwd == ADMIN_PASSWORD:
        session['admin'] = True
        flash('Welcome, Admin!', 'ok')
        return redirect(url_for('admin_panel'))
    flash('Invalid password', 'error')
    return redirect(url_for('admin_login'))


@app.get('/admin/logout')
def admin_logout():
    session.pop('admin', None)
    flash('Logged out.', 'ok')
    return redirect(url_for('admin_login'))


@app.get('/admin')
def admin_panel():
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    status = request.args.get('status')
    q = Applicant.query.order_by(Applicant.created_at.desc())
    if status in {'pending', 'approved', 'rejected'}:
        q = q.filter_by(status=status)
    return render_template('admin.html', applicants=q.all(), current_status=status)


@app.post('/admin/<int:app_id>/status')
def update_status(app_id):
    if not session.get('admin'):
        return jsonify({'ok': False, 'error': 'unauthorized'}), 401

    action = request.form.get('action')  # approve/reject
    a = Applicant.query.get_or_404(app_id)
    if action not in {'approve', 'reject'}:
        return jsonify({'ok': False, 'error': 'bad action'}), 400

    a.status = 'approved' if action == 'approve' else 'rejected'
    db.session.commit()

    # Decision notifications
    if a.status == 'approved':
        subject = 'Congratulations! Your Admission is Approved'
        text = (
            f"Hi {a.name},\n\nGreat news! Your application for {a.course} has been approved.\n\n— Admissions Office"
        )
    else:
        subject = 'Update on Your Application'
        text = (
            f"Hi {a.name},\n\nThanks for applying to {a.course}. "
            f"We regret to inform you that the application was not approved at this time.\n\n— Admissions Office"
        )
    send_email(a.email, subject, text)
    send_sms(a.phone, text)

    return jsonify({'ok': True, 'status': a.status})


if __name__ == '__main__':
    app.run(
        debug=env_bool('FLASK_DEBUG', True),
        host='0.0.0.0',
        port=int(os.getenv('PORT', '5000'))
    )
