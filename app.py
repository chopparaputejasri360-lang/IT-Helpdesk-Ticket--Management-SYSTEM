import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from flask_mail import Mail, Message
from sqlalchemy import func, or_
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
mail = Mail()

PRIORITIES = {"Critical": 4, "High": 12, "Medium": 24, "Low": 72}
STATUSES = ["Open", "In Progress", "Waiting", "Resolved", "Closed"]
CATEGORIES = ["Hardware", "Software", "Network", "Access", "Other"]


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-this-secret"),
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "DATABASE_URL", "sqlite:///" + os.path.join(app.instance_path, "helpdesk.db")
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        WTF_CSRF_TIME_LIMIT=3600,
        MAIL_SERVER=os.getenv("MAIL_SERVER", ""),
        MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
        MAIL_USE_TLS=os.getenv("MAIL_USE_TLS", "true").lower() == "true",
        MAIL_USERNAME=os.getenv("MAIL_USERNAME", ""),
        MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", ""),
        MAIL_DEFAULT_SENDER=os.getenv("MAIL_DEFAULT_SENDER", "helpdesk@example.local"),
        MAIL_SUPPRESS_SEND=os.getenv("MAIL_SUPPRESS_SEND", "true").lower() == "true",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message_category = "warning"
    csrf.init_app(app)
    mail.init_app(app)

    if not app.debug and not app.testing:
        handler = RotatingFileHandler(os.path.join(app.instance_path, "helpdesk.log"),
                                      maxBytes=1_000_000, backupCount=3)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_globals():
        return {"now": datetime.utcnow(), "STATUSES": STATUSES, "PRIORITIES": list(PRIORITIES)}

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role != "admin":
                abort(403)
            return fn(*args, **kwargs)
        return wrapped

    def record_activity(ticket, action):
        db.session.add(ActivityLog(ticket_id=ticket.id, user_id=current_user.id, action=action))

    def send_notice(subject, recipients, body):
        recipients = [x for x in recipients if x]
        if not recipients or not app.config.get("MAIL_SERVER"):
            app.logger.info("Email notification skipped: mail is not configured.")
            return
        try:
            mail.send(Message(subject=subject, recipients=recipients, body=body))
        except Exception:
            app.logger.exception("Email notification failed")

    def ticket_visible(ticket_id):
        ticket = db.session.get(Ticket, ticket_id)
        if not ticket:
            abort(404)
        if current_user.role != "admin" and ticket.created_by != current_user.id:
            abort(403)
        return ticket

    @app.route("/")
    def home():
        return redirect(url_for("dashboard" if current_user.is_authenticated else "login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not name or not email or len(password) < 10:
                flash("Enter all details. Password must be at least 10 characters.", "danger")
            elif User.query.filter_by(email=email).first():
                flash("An account with this email already exists.", "danger")
            else:
                user = User(name=name, email=email, role="user")
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                app.logger.info("New user registered: %s", email)
                flash("Account created. Please sign in.", "success")
                return redirect(url_for("login"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            user = User.query.filter_by(email=email).first()
            if user and user.check_password(request.form.get("password", "")):
                login_user(user)
                app.logger.info("User logged in: %s", user.email)
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "danger")
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        logout_user()
        flash("You have been signed out.", "info")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        base = Ticket.query if current_user.role == "admin" else Ticket.query.filter_by(created_by=current_user.id)
        tickets = base.order_by(Ticket.created_at.desc()).all()
        total = len(tickets)
        counts = {status: sum(t.status == status for t in tickets) for status in STATUSES}
        overdue = sum(t.due_at < datetime.utcnow() and t.status not in ["Resolved", "Closed"] for t in tickets)
        category_counts = {}
        priority_counts = {}
        for t in tickets:
            category_counts[t.category] = category_counts.get(t.category, 0) + 1
            priority_counts[t.priority] = priority_counts.get(t.priority, 0) + 1
        return render_template("dashboard.html", tickets=tickets, total=total, counts=counts,
                               overdue=overdue, category_counts=category_counts,
                               priority_counts=priority_counts)

    @app.route("/tickets")
    @login_required
    def ticket_list():
        query = Ticket.query if current_user.role == "admin" else Ticket.query.filter_by(created_by=current_user.id)
        status = request.args.get("status", "")
        priority = request.args.get("priority", "")
        category = request.args.get("category", "")
        term = request.args.get("q", "").strip()
        if status in STATUSES:
            query = query.filter_by(status=status)
        if priority in PRIORITIES:
            query = query.filter_by(priority=priority)
        if category in CATEGORIES:
            query = query.filter_by(category=category)
        if term:
            query = query.filter(or_(Ticket.title.ilike(f"%{term}%"),
                                     Ticket.description.ilike(f"%{term}%")))
        tickets = query.order_by(Ticket.created_at.desc()).all()
        return render_template("tickets.html", tickets=tickets, status=status, priority=priority,
                               category=category, q=term, categories=CATEGORIES)

    @app.route("/tickets/new", methods=["GET", "POST"])
    @login_required
    def new_ticket():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            category = request.form.get("category", "")
            priority = request.form.get("priority", "Medium")
            if not title or len(title) > 160 or not description or category not in CATEGORIES or priority not in PRIORITIES:
                flash("Please enter valid ticket details.", "danger")
            else:
                created = datetime.utcnow()
                ticket = Ticket(title=title, description=description, category=category,
                                priority=priority, created_by=current_user.id,
                                due_at=created + timedelta(hours=PRIORITIES[priority]))
                db.session.add(ticket)
                db.session.flush()
                record_activity(ticket, "Ticket created")
                db.session.commit()
                app.logger.info("Ticket %s created by user %s", ticket.id, current_user.id)
                send_notice(f"New helpdesk ticket #{ticket.id}", [current_user.email],
                            f"Your ticket '{ticket.title}' was created. Priority: {ticket.priority}.")
                flash(f"Ticket #{ticket.id} created successfully.", "success")
                return redirect(url_for("ticket_detail", ticket_id=ticket.id))
        return render_template("ticket_form.html", categories=CATEGORIES)

    @app.route("/tickets/<int:ticket_id>")
    @login_required
    def ticket_detail(ticket_id):
        ticket = ticket_visible(ticket_id)
        admins = User.query.filter_by(role="admin").order_by(User.name).all()
        return render_template("ticket_detail.html", ticket=ticket, admins=admins)

    @app.route("/tickets/<int:ticket_id>/update", methods=["POST"])
    @admin_required
    def update_ticket(ticket_id):
        ticket = db.session.get(Ticket, ticket_id) or abort(404)
        old_status, old_priority, old_assignee = ticket.status, ticket.priority, ticket.assigned_to
        status = request.form.get("status", "")
        priority = request.form.get("priority", "")
        assignee = request.form.get("assigned_to") or None
        if status not in STATUSES or priority not in PRIORITIES:
            abort(400)
        if assignee:
            assigned_user = db.session.get(User, int(assignee))
            if not assigned_user or assigned_user.role != "admin":
                abort(400)
        ticket.status, ticket.priority = status, priority
        ticket.assigned_to = int(assignee) if assignee else None
        ticket.due_at = ticket.created_at + timedelta(hours=PRIORITIES[priority])
        if old_status != status:
            record_activity(ticket, f"Status changed from {old_status} to {status}")
        if old_priority != priority:
            record_activity(ticket, f"Priority changed from {old_priority} to {priority}")
        if old_assignee != ticket.assigned_to:
            record_activity(ticket, "Ticket assignment updated")
        db.session.commit()
        app.logger.info("Ticket %s updated by admin %s", ticket.id, current_user.id)
        send_notice(f"Helpdesk ticket #{ticket.id} updated", [ticket.creator.email],
                    f"Ticket '{ticket.title}' status: {ticket.status}; priority: {ticket.priority}.")
        flash("Ticket updated successfully.", "success")
        return redirect(url_for("ticket_detail", ticket_id=ticket.id))

    @app.route("/admin/users")
    @admin_required
    def admin_users():
        return render_template("users.html", users=User.query.order_by(User.created_at.desc()).all())

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("error.html", code=403, message="You do not have permission to access this page."), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", code=404, message="The requested page was not found."), 404

    with app.app_context():
        db.create_all()
        if not User.query.filter_by(email="admin@helpdesk.local").first():
            admin = User(name="Demo Admin", email="admin@helpdesk.local", role="admin")
            admin.set_password(os.getenv("DEMO_ADMIN_PASSWORD", "ChangeMe@12345"))
            db.session.add(admin)
            db.session.commit()

    return app


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    priority = db.Column(db.String(20), nullable=False, default="Medium")
    status = db.Column(db.String(30), nullable=False, default="Open")
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    assigned_to = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    due_at = db.Column(db.DateTime, nullable=False)
    creator = db.relationship("User", foreign_keys=[created_by])
    assignee = db.relationship("User", foreign_keys=[assigned_to])


class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("ticket.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    ticket = db.relationship("Ticket", backref="activity_logs")
    user = db.relationship("User")


if __name__ == "__main__":
    application = create_app()
    application.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
