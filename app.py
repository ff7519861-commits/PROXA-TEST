import math
import os
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import click
from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import and_, func, inspect, or_, text
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

database_uri = os.environ.get("DATABASE_URL", "sqlite:///proxa.db")
if database_uri.startswith("postgres://"):
    database_uri = "postgresql+psycopg://" + database_uri[len("postgres://"):]
elif database_uri.startswith("postgresql://"):
    database_uri = "postgresql+psycopg://" + database_uri[len("postgresql://"):]

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=database_uri,
    PROXA_TEST_MODE=os.environ.get("PROXA_TEST_MODE", "").strip().lower() == "true",
    IDENTITY_VERIFICATION_ENABLED=(
        os.environ.get("IDENTITY_VERIFICATION_ENABLED", "true").strip().lower() == "true"
    ),
    SESSION_COOKIE_SECURE=(
        os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower() == "true"
    ),
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    PRIVATE_IDENTITY_DIR=os.environ.get(
        "PRIVATE_IDENTITY_DIR",
        os.path.join(app.instance_path, "private_identity_documents"),
    ),
)
os.makedirs(app.config["PRIVATE_IDENTITY_DIR"], exist_ok=True)

db = SQLAlchemy(app)
CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Connecte-toi pour accéder à cette page."
LOCAL_TIMEZONE = ZoneInfo("America/Port-au-Prince")
RATE_TYPES = {
    "quote": "Sur devis",
    "fixed": "par prestation",
    "hour": "par heure",
    "day": "par jour",
}
CATEGORIES = (
    {"slug": "bricolage", "name": "Bricolage & réparation", "icon": "🔧",
     "terms": ("plombier", "électricien", "menuisier", "maçon", "soudeur", "réparateur", "mécanicien")},
    {"slug": "renovation", "name": "Maison & rénovation", "icon": "🏠",
     "terms": ("peintre", "maçon", "menuisier", "carreleur", "rénovation", "construction", "couvreur")},
    {"slug": "informatique", "name": "Informatique & technologie", "icon": "💻",
     "terms": ("informaticien", "informatique", "ordinateur", "développeur", "technologie", "web")},
    {"slug": "transport", "name": "Transport & livraison", "icon": "🚗",
     "terms": ("chauffeur", "transport", "livraison", "taxi", "déménagement")},
    {"slug": "sante", "name": "Santé & bien-être", "icon": "💚",
     "terms": ("santé", "infirmier", "médecin", "bien-être", "massage", "coiffeur", "coiffeuse")},
    {"slug": "education", "name": "Éducation & formation", "icon": "🎓",
     "terms": ("professeur", "enseignant", "formation", "cours", "tuteur", "éducation")},
    {"slug": "cuisine", "name": "Cuisine & traiteur", "icon": "🍲",
     "terms": ("cuisinier", "traiteur", "cuisine", "pâtissier", "pâtissière", "gâteau")},
    {"slug": "nettoyage", "name": "Nettoyage & entretien", "icon": "🧹",
     "terms": ("nettoyage", "ménage", "entretien", "nettoyeur", "nettoyeuse")},
    {"slug": "photo", "name": "Photo & vidéo", "icon": "📷",
     "terms": ("photographe", "vidéo", "vidéaste", "photo")},
    {"slug": "design", "name": "Design & création", "icon": "🎨",
     "terms": ("design", "graphiste", "création", "créateur", "couturier", "couturière")},
    {"slug": "conseil", "name": "Conseil & services pro", "icon": "💼",
     "terms": ("conseil", "consultant", "comptable", "avocat", "juridique")},
    {"slug": "autres", "name": "Autres services", "icon": "•••",
     "terms": ()},
)

JOB_CATALOG = (
    {"name": "Plombier", "category": "bricolage", "subcategory": "plomberie",
     "services": ("Réparation de fuites", "Installation sanitaire", "Débouchage"), "aliases": ("plombier sanitaire", "technicien plomberie")},
    {"name": "Technicien en plomberie", "category": "bricolage", "subcategory": "plomberie",
     "services": ("Dépannage plomberie", "Pose de tuyaux", "Chauffe-eau"), "aliases": ("plombier", "réparation sanitaires")},
    {"name": "Électricien", "category": "bricolage", "subcategory": "electricite",
     "services": ("Installation électrique", "Dépannage électrique", "Câblage"), "aliases": ("technicien électrique", "électricité")},
    {"name": "Installateur de panneaux solaires", "category": "bricolage", "subcategory": "electricite",
     "services": ("Pose de panneaux solaires", "Onduleurs", "Maintenance solaire"), "aliases": ("solaire", "panneaux photovoltaïques")},
    {"name": "Menuisier", "category": "bricolage", "subcategory": "menuiserie",
     "services": ("Fabrication de meubles", "Portes", "Fenêtres"), "aliases": ("ébéniste", "menuiserie")},
    {"name": "Maçon", "category": "renovation", "subcategory": "maconnerie",
     "services": ("Construction", "Murs", "Réparation de bâtiment"), "aliases": ("maçonnerie", "constructeur")},
    {"name": "Peintre en bâtiment", "category": "renovation", "subcategory": "peinture",
     "services": ("Peinture intérieure", "Peinture extérieure", "Enduit"), "aliases": ("peintre", "ravalement")},
    {"name": "Carreleur", "category": "renovation", "subcategory": "carrelage",
     "services": ("Pose de carrelage", "Faïence", "Rénovation sol"), "aliases": ("poseur de carreaux", "carrelage")},
    {"name": "Mécanicien automobile", "category": "transport", "subcategory": "mecanique",
     "services": ("Réparation moteur", "Freinage", "Diagnostic automobile"), "aliases": ("garage", "réparation voiture", "mécanique")},
    {"name": "Technicien en informatique", "category": "informatique", "subcategory": "support-technique",
     "services": ("Réparation ordinateur", "Installation logiciel", "Support informatique"), "aliases": ("informaticien", "réparation PC")},
    {"name": "Développeur web", "category": "informatique", "subcategory": "developpement-web",
     "services": ("Création de sites web", "Maintenance web", "Application web"), "aliases": ("développeur logiciel", "programmation")},
    {"name": "Technicien réparation téléphones", "category": "informatique", "subcategory": "reparation-ordinateurs",
     "services": ("Réparation smartphone", "Écran cassé", "Diagnostic téléphone"), "aliases": ("réparateur de téléphones", "réparation téléphone", "technicien smartphone")},
    {"name": "Coiffeur / Coiffeuse", "category": "sante", "subcategory": "coiffure",
     "services": ("Coupe", "Tresses", "Coiffure événementielle"), "aliases": ("barbier", "coiffure", "salon de coiffure")},
    {"name": "Esthéticienne", "category": "sante", "subcategory": "beaute",
     "services": ("Soin du visage", "Épilation", "Maquillage"), "aliases": ("esthétique", "cosmétique")},
    {"name": "Couturier / Couturière", "category": "design", "subcategory": "couture",
     "services": ("Confection", "Retouches", "Uniformes"), "aliases": ("couture", "tailleur")},
    {"name": "Cuisinier / Traiteur", "category": "cuisine", "subcategory": "traiteur",
     "services": ("Traiteur", "Repas événementiel", "Service à domicile"), "aliases": ("cuistot", "traiteur")},
    {"name": "Pâtissier / Pâtissière", "category": "cuisine", "subcategory": "patisserie",
     "services": ("Gâteaux", "Pâtisserie", "Douceurs sur commande"), "aliases": ("boulanger", "boulangerie")},
    {"name": "Vendeur / Commerçant", "category": "conseil", "subcategory": "commerce",
     "services": ("Vente", "Conseil client", "Livraison locale"), "aliases": ("commerce", "vente")},
    {"name": "Chauffeur", "category": "transport", "subcategory": "chauffeur",
     "services": ("Transport personnel", "Mise à disposition", "Course"), "aliases": ("taxi", "conducteur")},
    {"name": "Livreur", "category": "transport", "subcategory": "livraison",
     "services": ("Livraison colis", "Livraison repas", "Courses"), "aliases": ("transport livraison", "coursier")},
    {"name": "Agent de nettoyage", "category": "nettoyage", "subcategory": "menage",
     "services": ("Ménage", "Nettoyage résidentiel", "Nettoyage professionnel"), "aliases": ("nettoyeur", "femme de ménage")},
    {"name": "Jardinier", "category": "bricolage", "subcategory": "jardinage",
     "services": ("Entretien jardin", "Taille", "Arrosage"), "aliases": ("paysagiste", "entretien espace vert")},
    {"name": "Professeur / Enseignant", "category": "education", "subcategory": "cours-particuliers",
     "services": ("Cours particuliers", "Préparation examens", "Tutorat"), "aliases": ("tuteur", "formation")},
    {"name": "Photographe", "category": "photo", "subcategory": "photographe",
     "services": ("Photo événementielle", "Portrait", "Photo produit"), "aliases": ("vidéaste", "audiovisuel")},
    {"name": "Community manager", "category": "conseil", "subcategory": "communication",
     "services": ("Gestion réseaux sociaux", "Communication", "Contenu digital"), "aliases": ("marketing", "community management")},
    {"name": "Comptable", "category": "conseil", "subcategory": "comptabilite",
     "services": ("Tenue comptable", "Facturation", "Conseil financier"), "aliases": ("comptabilité", "gestion")},
    {"name": "Frigoriste", "category": "bricolage", "subcategory": "electricite",
     "services": ("Réparation climatiseur", "Installation climatiseur", "Maintenance froid"), "aliases": ("climatisation", "réparation AC", "technicien climatiseur")},
    {"name": "Femme de ménage", "category": "nettoyage", "subcategory": "menage",
     "services": ("Ménage à domicile", "Entretien maison", "Repassage"), "aliases": ("agent ménager", "ménage")},
)

SUBCATEGORIES = {
    "bricolage": ("Plomberie", "Électricité", "Menuiserie", "Soudure", "Mécanique", "Jardinage"),
    "renovation": ("Peinture", "Maçonnerie", "Carrelage", "Couvreur", "Construction"),
    "informatique": ("Réparation ordinateur", "Développement web", "Réseaux", "Support technique"),
    "transport": ("Taxi", "Livraison", "Déménagement", "Chauffeur", "Mécanique"),
    "sante": ("Massage", "Coiffure", "Beauté", "Infirmier", "Bien-être"),
    "education": ("Cours particuliers", "Langues", "Tuteur", "Formation professionnelle"),
    "cuisine": ("Cuisinier", "Traiteur", "Pâtisserie", "Service à domicile"),
    "nettoyage": ("Ménage", "Entretien", "Nettoyage professionnel"),
    "photo": ("Photographe", "Vidéaste", "Montage"),
    "design": ("Graphisme", "Couture", "Création artistique"),
    "conseil": ("Comptabilité", "Conseil juridique", "Consultance"),
    "autres": (),
}


def now():
    return datetime.now(timezone.utc)


def add_notification(recipient_id, kind, title, body=None, url=None):
    if recipient_id:
        db.session.add(Notification(
            recipient_id=recipient_id,
            kind=kind,
            title=title,
            body=body,
            url=url,
        ))


# ---------- Base de données avec saisie libre ----------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="client")  # client | worker | admin
    created_at = db.Column(db.DateTime, default=now)
    phone = db.Column(db.String(30))
    city = db.Column(db.String(80))
    photo = db.Column(db.String(255))
    share_location_allowed = db.Column(db.Boolean, nullable=False, default=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    profile = db.relationship("WorkerProfile", backref="user", uselist=False)

    @property
    def is_active(self):
        return self.active


class WorkerProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    
    # ➔ LIBERTÉ TOTALE : Le métier et le prix sont saisis librement par l'utilisateur
    trade_name = db.Column(db.String(100))  # Ex: "Plombier", "Vendeur de gâteaux", etc.
    category_slug = db.Column(db.String(40))
    subcategory_slug = db.Column(db.String(80))
    rate = db.Column(db.String(50))         # Ex: "1,500 HTG", "Sur devis", ou vide
    rate_type = db.Column(db.String(10), nullable=False, default="quote")

    country = db.Column(db.String(60), default="Haïti")
    city = db.Column(db.String(80))         # Ex: Pétion-Ville, Delmas...
    service_area = db.Column(db.String(200))
    bio = db.Column(db.Text)
    phone = db.Column(db.String(30))
    whatsapp = db.Column(db.String(30))
    photo = db.Column(db.String(200))
    available = db.Column(db.Boolean, default=True)
    visible = db.Column(db.Boolean, nullable=False, default=True)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    skills = db.Column(db.String(500))
    experience_years = db.Column(db.String(30))
    experience = db.Column(db.String(1000))
    specialization = db.Column(db.String(200))
    portfolio_urls = db.Column(db.Text)
    certifications = db.Column(db.Text)
    accepts_emergency = db.Column(db.Boolean, nullable=False, default=False)
    availability_status = db.Column(db.String(20), nullable=False, default="available")
    verification_status = db.Column(db.String(20), nullable=False, default="none")
    identity_status = db.Column(db.String(20), nullable=False, default="none")


class ServiceCategory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(40), nullable=False, unique=True)
    name = db.Column(db.String(100), nullable=False)
    icon = db.Column(db.String(20), nullable=False, default="•")
    enabled = db.Column(db.Boolean, nullable=False, default=True)


class IdentityVerification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    worker_id = db.Column(db.Integer, db.ForeignKey("worker_profile.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    provider = db.Column(db.String(80), nullable=False)
    provider_reference = db.Column(db.String(255), unique=True)
    rejection_reason = db.Column(db.String(500))
    document_type = db.Column(db.String(20))
    document_filename = db.Column(db.String(255))
    document_storage_name = db.Column(db.String(255))
    document_mime = db.Column(db.String(100))
    document_size = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=now)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now)
    worker = db.relationship("WorkerProfile")



class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    worker_id = db.Column(db.Integer, db.ForeignKey("worker_profile.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("booking.id"))
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    visible = db.Column(db.Boolean, nullable=False, default=True)
    client = db.relationship("User", foreign_keys=[client_id])
    worker = db.relationship("WorkerProfile", foreign_keys=[worker_id])


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    read_at = db.Column(db.DateTime)
    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey("worker_profile.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    worker = db.relationship("WorkerProfile")
    __table_args__ = (db.UniqueConstraint("client_id", "worker_id"),)


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey("worker_profile.id"), nullable=False)
    requested_for = db.Column(db.DateTime, nullable=False)
    details = db.Column(db.Text)
    status = db.Column(db.String(12), nullable=False, default="requested")
    created_at = db.Column(db.DateTime, default=now)
    client = db.relationship("User", foreign_keys=[client_id])
    worker = db.relationship("WorkerProfile", foreign_keys=[worker_id])


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    kind = db.Column(db.String(30), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    body = db.Column(db.String(500))
    url = db.Column(db.String(255))
    read_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    status = db.Column(db.String(12), nullable=False, default="open")


class ProfileReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey("worker_profile.id"), nullable=False)
    reason = db.Column(db.String(30), nullable=False)
    details = db.Column(db.String(1000))
    status = db.Column(db.String(12), nullable=False, default="open")
    created_at = db.Column(db.DateTime, default=now)
    reporter = db.relationship("User")
    worker = db.relationship("WorkerProfile")


def init_db():
    db.create_all()
    inspector = inspect(db.engine)
    user_columns = {column["name"] for column in inspector.get_columns("user")}
    user_migrations = {
        "phone": "ALTER TABLE user ADD COLUMN phone VARCHAR(30)",
        "city": "ALTER TABLE user ADD COLUMN city VARCHAR(80)",
        "photo": "ALTER TABLE user ADD COLUMN photo VARCHAR(255)",
        "share_location_allowed": "ALTER TABLE user ADD COLUMN share_location_allowed BOOLEAN NOT NULL DEFAULT 0",
        "active": "ALTER TABLE user ADD COLUMN active BOOLEAN NOT NULL DEFAULT 1",
    }
    for column, statement in user_migrations.items():
        if column not in user_columns:
            db.session.execute(text(statement))
    profile_columns = {column["name"] for column in inspector.get_columns("worker_profile")}
    if "rate_type" not in profile_columns:
        db.session.execute(text(
            "ALTER TABLE worker_profile ADD COLUMN rate_type VARCHAR(10) NOT NULL DEFAULT 'quote'"
        ))
        db.session.execute(text(
            "UPDATE worker_profile SET rate_type = 'custom' WHERE rate IS NOT NULL AND TRIM(rate) != ''"
        ))
    if "service_area" not in profile_columns:
        db.session.execute(text("ALTER TABLE worker_profile ADD COLUMN service_area VARCHAR(200)"))
    if "visible" not in profile_columns:
        db.session.execute(text(
            "ALTER TABLE worker_profile ADD COLUMN visible BOOLEAN NOT NULL DEFAULT TRUE"
        ))
    if "latitude" not in profile_columns:
        db.session.execute(text("ALTER TABLE worker_profile ADD COLUMN latitude FLOAT"))
    if "longitude" not in profile_columns:
        db.session.execute(text("ALTER TABLE worker_profile ADD COLUMN longitude FLOAT"))
    profile_migrations = {
        "category_slug": "ALTER TABLE worker_profile ADD COLUMN category_slug VARCHAR(40)",
        "subcategory_slug": "ALTER TABLE worker_profile ADD COLUMN subcategory_slug VARCHAR(80)",
        "skills": "ALTER TABLE worker_profile ADD COLUMN skills VARCHAR(500)",
        "experience_years": "ALTER TABLE worker_profile ADD COLUMN experience_years VARCHAR(30)",
        "experience": "ALTER TABLE worker_profile ADD COLUMN experience VARCHAR(1000)",
        "specialization": "ALTER TABLE worker_profile ADD COLUMN specialization VARCHAR(200)",
        "portfolio_urls": "ALTER TABLE worker_profile ADD COLUMN portfolio_urls TEXT",
        "certifications": "ALTER TABLE worker_profile ADD COLUMN certifications TEXT",
        "accepts_emergency": "ALTER TABLE worker_profile ADD COLUMN accepts_emergency BOOLEAN NOT NULL DEFAULT 0",
        "availability_status": "ALTER TABLE worker_profile ADD COLUMN availability_status VARCHAR(20) NOT NULL DEFAULT 'available'",
        "verification_status": "ALTER TABLE worker_profile ADD COLUMN verification_status VARCHAR(20) NOT NULL DEFAULT 'none'",
        "identity_status": "ALTER TABLE worker_profile ADD COLUMN identity_status VARCHAR(20) NOT NULL DEFAULT 'none'",
    }
    for column, statement in profile_migrations.items():
        if column not in profile_columns:
            db.session.execute(text(statement))
    identity_columns = {
        column["name"] for column in inspector.get_columns("identity_verification")
    }
    if "rejection_reason" not in identity_columns:
        db.session.execute(text(
            "ALTER TABLE identity_verification ADD COLUMN rejection_reason VARCHAR(500)"
        ))
    identity_migrations = {
        "document_type": "ALTER TABLE identity_verification ADD COLUMN document_type VARCHAR(20)",
        "document_filename": "ALTER TABLE identity_verification ADD COLUMN document_filename VARCHAR(255)",
        "document_storage_name": "ALTER TABLE identity_verification ADD COLUMN document_storage_name VARCHAR(255)",
        "document_mime": "ALTER TABLE identity_verification ADD COLUMN document_mime VARCHAR(100)",
        "document_size": "ALTER TABLE identity_verification ADD COLUMN document_size INTEGER",
    }
    for column, statement in identity_migrations.items():
        if column not in identity_columns:
            db.session.execute(text(statement))
    review_columns = {column["name"] for column in inspector.get_columns("review")}
    if "booking_id" not in review_columns:
        db.session.execute(text("ALTER TABLE review ADD COLUMN booking_id INTEGER"))
    if "visible" not in review_columns:
        db.session.execute(text("ALTER TABLE review ADD COLUMN visible BOOLEAN NOT NULL DEFAULT 1"))
    message_columns = {column["name"] for column in inspector.get_columns("message")}
    if "read_at" not in message_columns:
        db.session.execute(text("ALTER TABLE message ADD COLUMN read_at DATETIME"))
    db.session.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_review_booking_id ON review (booking_id)"
    ))
    if ServiceCategory.query.count() == 0:
        db.session.add_all([
            ServiceCategory(
                slug=category["slug"],
                name=category["name"],
                icon=category["icon"],
            )
            for category in CATEGORIES
        ])
    db.session.commit()


with app.app_context():
    init_db()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def rate_label(profile):
    if profile.rate_type == "quote":
        return "Sur devis"
    if profile.rate_type == "custom":
        return profile.rate or "Tarif à préciser"
    return f"{profile.rate} HTG {RATE_TYPES.get(profile.rate_type, '')}"


def get_categories():
    built_in = {category["slug"]: category for category in CATEGORIES}
    return [
        {
            "slug": category.slug,
            "name": category.name,
            "icon": category.icon,
            "terms": built_in.get(category.slug, {}).get("terms", ()),
        }
        for category in ServiceCategory.query.filter_by(enabled=True).order_by(ServiceCategory.name).all()
    ]


def get_subcategories(category_slug):
    names = SUBCATEGORIES.get(category_slug, ())
    return [
        {"slug": name.casefold().replace(" ", "-").replace("'", "-"), "name": name}
        for name in names
    ]


def normalize_search_text(value):
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(
        character for character in normalized
        if not unicodedata.combining(character)
    ).casefold().strip()


def find_job_catalog_match(value):
    normalized = normalize_search_text(value)
    if not normalized:
        return None
    for item in JOB_CATALOG:
        searchable = (
            normalize_search_text(item["name"]),
            *(normalize_search_text(alias) for alias in item["aliases"]),
            *(normalize_search_text(service) for service in item["services"]),
        )
        if normalized in searchable:
            return item
    for item in JOB_CATALOG:
        searchable = " ".join((
            normalize_search_text(item["name"]),
            " ".join(normalize_search_text(alias) for alias in item["aliases"]),
            " ".join(normalize_search_text(service) for service in item["services"]),
        ))
        if normalized in searchable or searchable in normalized:
            return item
    return None


def profile_is_complete(profile):
    return bool(
        profile
        and profile.trade_name
        and profile.trade_name.strip()
        and profile.trade_name.strip().lower() != "mon métier"
        and profile.city
        and profile.city.strip()
        and (profile.phone or profile.whatsapp)
        and profile.rate_type in (*RATE_TYPES, "custom")
        and (profile.rate_type == "quote" or profile.rate)
    )


def public_profiles_query():
    return WorkerProfile.query.filter(
        WorkerProfile.visible.is_(True),
        WorkerProfile.trade_name.isnot(None),
        WorkerProfile.trade_name != "",
        func.lower(WorkerProfile.trade_name) != "mon métier",
        WorkerProfile.city.isnot(None),
        WorkerProfile.city != "",
        or_(
            and_(WorkerProfile.phone.isnot(None), WorkerProfile.phone != ""),
            and_(WorkerProfile.whatsapp.isnot(None), WorkerProfile.whatsapp != ""),
        ),
        or_(
            WorkerProfile.rate_type == "quote",
            and_(
                WorkerProfile.rate_type.in_(("fixed", "hour", "day", "custom")),
                WorkerProfile.rate.isnot(None),
                WorkerProfile.rate != "",
            ),
        ),
    )


def review_summary():
    rows = db.session.query(
        Review.worker_id,
        func.avg(Review.rating),
        func.count(Review.id),
    ).filter(Review.booking_id.isnot(None), Review.visible.is_(True)).group_by(Review.worker_id).all()
    return {
        worker_id: {"average": round(average, 1), "count": count}
        for worker_id, average, count in rows
    }


def top_rated_profiles(limit=3):
    review_totals = db.session.query(
        Review.worker_id.label("worker_id"),
        func.avg(Review.rating).label("average_rating"),
        func.count(Review.id).label("review_count"),
    ).filter(Review.booking_id.isnot(None), Review.visible.is_(True)).group_by(Review.worker_id).subquery()
    return (
        public_profiles_query()
        .join(User)
        .join(review_totals, review_totals.c.worker_id == WorkerProfile.id)
        .add_columns(review_totals.c.average_rating, review_totals.c.review_count)
        .order_by(
            review_totals.c.average_rating.desc(),
            review_totals.c.review_count.desc(),
            User.name.asc(),
        )
    )


def top_rated_profiles_by_category(limit=3):
    rankings = {}
    for category in get_categories():
        category_filter = WorkerProfile.category_slug == category["slug"]
        if category["terms"]:
            legacy_terms = or_(*[
                field.ilike(f"%{term}%")
                for term in category["terms"]
                for field in (
                    WorkerProfile.trade_name,
                    WorkerProfile.bio,
                    User.name,
                )
            ])
            category_filter = or_(
                category_filter,
                and_(WorkerProfile.category_slug.is_(None), legacy_terms),
            )
        ranked_profiles = (
            top_rated_profiles()
            .filter(category_filter)
            .limit(limit)
            .all()
        )
        if ranked_profiles:
            rankings[category["slug"]] = ranked_profiles
    return rankings


def popular_profiles_query():
        favorite_totals = db.session.query(
            Favorite.worker_id.label("worker_id"),
            func.count(Favorite.id).label("favorite_count"),
        ).group_by(Favorite.worker_id).subquery()
        booking_totals = db.session.query(
            Booking.worker_id.label("worker_id"),
            func.count(Booking.id).label("booking_count"),
        ).filter(
            Booking.status.in_(("requested", "accepted", "completed"))
        ).group_by(Booking.worker_id).subquery()
        interaction_count = (
            func.coalesce(favorite_totals.c.favorite_count, 0)
            + func.coalesce(booking_totals.c.booking_count, 0)
        )
        query = (
            public_profiles_query()
            .join(User)
            .outerjoin(favorite_totals, favorite_totals.c.worker_id == WorkerProfile.id)
            .outerjoin(booking_totals, booking_totals.c.worker_id == WorkerProfile.id)
            .add_columns(interaction_count.label("interaction_count"))
        )
        return query, interaction_count


def recommended_profiles(user, limit=12):
        favorite_profiles = (
            WorkerProfile.query.join(Favorite, Favorite.worker_id == WorkerProfile.id)
            .filter(Favorite.client_id == user.id)
            .all()
        )
        if not favorite_profiles:
            return [], False

        categories = {profile.category_slug for profile in favorite_profiles if profile.category_slug}
        trades = {profile.trade_name for profile in favorite_profiles if profile.trade_name}
        cities = {profile.city for profile in favorite_profiles if profile.city}
        matching = []
        if categories:
            matching.append(WorkerProfile.category_slug.in_(categories))
        if trades:
            matching.append(WorkerProfile.trade_name.in_(trades))
        if cities:
            matching.append(WorkerProfile.city.in_(cities))
        if not matching:
            return [], False

        profiles = (
            public_profiles_query()
            .join(User)
            .filter(User.id != user.id, or_(*matching))
            .order_by(User.created_at.desc(), User.name.asc())
            .limit(limit)
            .all()
        )
        return profiles, bool(profiles)


def actionable_activity_count(user):
    if not user.is_authenticated:
        return 0
    if user.role == "worker":
        if not user.profile:
            return 0
        worker_activity = Booking.query.filter(
            Booking.worker_id == user.profile.id,
            Booking.status.in_(("requested", "accepted")),
        ).count()
        completed_without_review = and_(
            Booking.status == "completed",
            ~Review.query.filter(Review.booking_id == Booking.id).exists(),
        )
        client_activity = Booking.query.filter(
            Booking.client_id == user.id,
            or_(Booking.status == "accepted", completed_without_review),
        ).count()
        return worker_activity + client_activity
    if user.role == "client":
        completed_without_review = and_(
            Booking.status == "completed",
            ~Review.query.filter(Review.booking_id == Booking.id).exists(),
        )
        return Booking.query.filter(
            Booking.client_id == user.id,
            or_(Booking.status == "accepted", completed_without_review),
        ).count()
    return 0


@app.context_processor
def inject_navigation_activity():
    unread_messages_count = 0
    unread_message_url = None
    if current_user.is_authenticated:
        unread_messages_count = Message.query.filter_by(
            recipient_id=current_user.id,
            read_at=None,
        ).count()
        if unread_messages_count:
            latest_unread_message = Message.query.join(
                User, User.id == Message.sender_id
            ).filter(
                Message.recipient_id == current_user.id,
                Message.read_at.is_(None),
                User.role.in_(("client", "worker")),
            ).order_by(
                Message.created_at.desc(),
                Message.id.desc(),
            ).first()
            if latest_unread_message:
                unread_message_url = url_for(
                    "conversation",
                    user_id=latest_unread_message.sender_id,
                )
    unread_notifications_count = 0
    if current_user.is_authenticated:
        unread_notifications_count = Notification.query.filter_by(
            recipient_id=current_user.id,
            read_at=None,
        ).count()
    return {
        "activity_count": actionable_activity_count(current_user),
        "unread_messages_count": unread_messages_count,
        "unread_message_url": unread_message_url,
        "unread_notifications_count": unread_notifications_count,
        "current_year": datetime.now().year,
    }


def visible_profile_or_404(profile_id):
    profile = public_profiles_query().filter_by(id=profile_id).first()
    if profile is None:
        abort(404)
    return profile


def local_datetime(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(LOCAL_TIMEZONE)


def safe_local_url(value):
    target = value or ""
    parsed = urlparse(target)
    if target.startswith("/") and not target.startswith("//") and "\\" not in target and not parsed.netloc:
        return target
    return None


def distance_km(latitude, longitude, profile):
    if profile.latitude is None or profile.longitude is None:
        return None
    latitude_1, latitude_2 = math.radians(latitude), math.radians(profile.latitude)
    latitude_delta = latitude_2 - latitude_1
    longitude_delta = math.radians(profile.longitude - longitude)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_1) * math.cos(latitude_2)
        * math.sin(longitude_delta / 2) ** 2
    )
    return 6371 * 2 * math.atan2(math.sqrt(haversine), math.sqrt(1 - haversine))


app.add_template_filter(local_datetime, "local_datetime")
app.jinja_env.globals["rate_label"] = rate_label
app.jinja_env.globals["format_datetime"] = lambda value: local_datetime(value).strftime("%d/%m/%Y à %H:%M")


def whatsapp_url(profile):
    number = "".join(character for character in (profile.whatsapp or "") if character.isdigit())
    return f"https://wa.me/{number}" if number else None


app.jinja_env.globals["whatsapp_url"] = whatsapp_url


def normalize_haitian_phone(value):
    digits = "".join(character for character in (value or "") if character.isdigit())
    if not digits:
        return ""
    if digits.startswith("509") and len(digits) == 11:
        return f"+509 {digits[3:5]} {digits[5:7]} {digits[7:9]} {digits[9:11]}"
    if len(digits) == 8:
        return f"+509 {digits[:2]} {digits[2:4]} {digits[4:6]} {digits[6:]}"
    return (value or "").strip()


# ---------- Routes ----------

@app.route("/")
def index():
    query = request.args.get("q", "").strip()[:100]
    metier = request.args.get("metier", "").strip()[:100]
    ville = request.args.get("ville", "").strip()[:80]
    categorie = request.args.get("categorie", "").strip()
    urgence = request.args.get("urgence") == "1"
    sort = request.args.get("sort", "")
    feed = request.args.get("feed", "for-you")
    if feed not in ("for-you", "nearby", "popular", "new", "explore"):
        abort(400)
    if query or metier or ville or categorie or urgence or sort:
        return redirect(url_for("professionals", **{
            key: value for key, value in request.args.items() if value
        }))
    latitude = request.args.get("lat")
    longitude = request.args.get("lon")
    if (latitude is None) != (longitude is None):
        abort(400)
    user_location = None
    if latitude is not None:
        try:
            latitude, longitude = float(latitude), float(longitude)
        except ValueError:
            abort(400)
        if (
            not math.isfinite(latitude) or not math.isfinite(longitude)
            or not -90 <= latitude <= 90 or not -180 <= longitude <= 180
        ):
            abort(400)
        if (
            current_user.is_authenticated
            and current_user.role in ("client", "worker")
            and not current_user.share_location_allowed
        ):
            abort(403)
        user_location = (round(latitude, 3), round(longitude, 3))
    categories = get_categories()
    ratings = review_summary()
    distances = {}
    feed_note = ""
    feed_is_personalized = False
    base_profiles = public_profiles_query().join(User)
    if feed == "popular":
        popular_query, interaction_count = popular_profiles_query()
        popular_rows = popular_query.filter(interaction_count > 0).order_by(
            interaction_count.desc(), User.created_at.desc(), User.name.asc()
        ).limit(12).all()
        professionnels = [profile for profile, _ in popular_rows]
        if not professionnels:
            feed_note = "Les classements apparaîtront lorsque de vraies interactions seront enregistrées."
    elif feed == "new":
        professionnels = base_profiles.order_by(
            User.created_at.desc(), User.name.asc()
        ).limit(12).all()
    elif feed == "nearby" and user_location:
        all_profiles = base_profiles.all()
        distances = {
            profile.id: distance_km(*user_location, profile)
            for profile in all_profiles
            if profile.latitude is not None and profile.longitude is not None
        }
        professionnels = sorted(
            all_profiles,
            key=lambda profile: (
                distances.get(profile.id) is None,
                distances.get(profile.id, math.inf),
                profile.user.name.casefold(),
            ),
        )[:12]
    elif feed == "for-you" and current_user.is_authenticated and current_user.role in ("client", "worker"):
        professionnels, feed_is_personalized = recommended_profiles(current_user)
        if not feed_is_personalized:
            professionnels = base_profiles.order_by(
                User.created_at.desc(), User.name.asc()
            ).limit(12).all()
            feed_note = "Ajoute des professionnels à tes favoris pour personnaliser cette sélection."
    else:
        professionnels = base_profiles.order_by(
            User.created_at.desc(), User.name.asc()
        ).limit(12).all()
        if feed == "nearby":
            feed_note = "Autorise ta position ou saisis une ville pour découvrir les professionnels proches."

    favorites = set()
    if current_user.is_authenticated and current_user.role in ("client", "worker"):
        favorites = {
            worker_id for (worker_id,) in db.session.query(Favorite.worker_id).filter_by(
                client_id=current_user.id
            ).all()
        }
    return render_template(
        "index.html",
        travailleurs=professionnels,
        query=query,
        metier=metier,
        ville=ville,
        categorie=categorie,
        categories=categories,
        ratings=ratings,
        favorites=favorites,
        distances=distances,
        sort="",
        feed=feed,
        feed_note=feed_note,
        feed_is_personalized=feed_is_personalized,
        user_location=user_location,
        profils_mieux_notes=[],
        professionnels_accueil=professionnels,
        is_home=True,
        urgence=False,
        location_allowed=(
            not current_user.is_authenticated
            or current_user.role not in ("client", "worker")
            or current_user.share_location_allowed
        ),
    )


@app.route("/inscription", methods=["GET", "POST"])
@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    role = request.values.get("role", "client")
    if role not in ("client", "worker"):
        role = "client"
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        errors = []
        if not name:
            errors.append("Indique ton nom.")
        elif len(name) > 100:
            errors.append("Le nom ne doit pas dépasser 100 caractères.")
        if "@" not in email or "." not in email.split("@")[-1]:
            errors.append("Cette adresse e-mail n'est pas valide.")
        elif len(email) > 255:
            errors.append("L'adresse e-mail ne doit pas dépasser 255 caractères.")
        if len(password) < 8:
            errors.append("Le mot de passe doit contenir au moins 8 caractères.")
        if app.config["PROXA_TEST_MODE"] and request.form.get("test_consent") != "on":
            errors.append("Confirme que tu as compris les conditions de la version d’essai.")
        if not errors and User.query.filter_by(email=email).first():
            errors.append("Un compte existe déjà avec cette adresse e-mail.")
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            user = User(email=email, name=name, role=role,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            # Keep account and starter profile in the same transaction.
            if role == "worker":
                db.session.flush()
                db.session.add(WorkerProfile(user_id=user.id, country="Haïti"))
            db.session.commit()

            login_user(user)
            return redirect(url_for("profile_photo_setup"))
    return render_template(
        "register.html",
        role=role,
        show_account_step=request.method == "POST",
    )


@app.route("/professionnels")
def professionals():
    query = request.args.get("q", "").strip()[:100]
    metier = request.args.get("metier", "").strip()[:100]
    ville = request.args.get("ville", "").strip()[:80]
    categorie = request.args.get("categorie", "").strip()
    sous_categorie = request.args.get("sous_categorie", "").strip()
    worker_id = request.args.get("worker", type=int)
    retour = safe_local_url(request.args.get("retour"))
    radius = request.args.get("rayon", "", type=str)
    if radius not in ("", "1", "5", "10", "20"):
        abort(400)
    urgence = request.args.get("urgence") == "1"
    disponibles = request.args.get("disponible") == "1"
    sort = request.args.get("sort", "")
    page = max(1, request.args.get("page", 1, type=int) or 1)
    if sort not in ("", "notes", "proche", "popular", "new"):
        abort(400)
    latitude = request.args.get("lat")
    longitude = request.args.get("lon")
    if (latitude is None) != (longitude is None):
        abort(400)
    user_location = None
    if latitude is not None:
        try:
            latitude, longitude = float(latitude), float(longitude)
        except ValueError:
            abort(400)
        if (
            not math.isfinite(latitude) or not math.isfinite(longitude)
            or not -90 <= latitude <= 90 or not -180 <= longitude <= 180
        ):
            abort(400)
        if (
            current_user.is_authenticated
            and current_user.role in ("client", "worker")
            and not current_user.share_location_allowed
        ):
            abort(403)
        user_location = (round(latitude, 3), round(longitude, 3))

    profiles = public_profiles_query().join(User)
    if query:
        term = f"%{query}%"
        search_fields = [
            WorkerProfile.trade_name.ilike(term),
            User.name.ilike(term),
            WorkerProfile.city.ilike(term),
            WorkerProfile.service_area.ilike(term),
            WorkerProfile.bio.ilike(term),
            WorkerProfile.specialization.ilike(term),
            WorkerProfile.skills.ilike(term),
        ]
        job_match = find_job_catalog_match(query)
        if job_match:
            for related in (*job_match["aliases"], *job_match["services"], job_match["name"]):
                related_term = f"%{related}%"
                search_fields.extend((
                    WorkerProfile.trade_name.ilike(related_term),
                    WorkerProfile.specialization.ilike(related_term),
                    WorkerProfile.skills.ilike(related_term),
                    WorkerProfile.bio.ilike(related_term),
                ))
        profiles = profiles.filter(or_(*search_fields))
    if metier:
        profiles = profiles.filter(WorkerProfile.trade_name.ilike(f"%{metier}%"))
    if ville:
        profiles = profiles.filter(or_(
            WorkerProfile.city.ilike(f"%{ville}%"),
            WorkerProfile.service_area.ilike(f"%{ville}%"),
        ))
    categories = get_categories()
    category = next((item for item in categories if item["slug"] == categorie), None)
    if category:
        if category["slug"] == "autres":
            known_terms = [
                field.ilike(f"%{term}%")
                for item in CATEGORIES if item["slug"] != "autres"
                for term in item["terms"]
                for field in (WorkerProfile.trade_name, WorkerProfile.bio)
            ]
            profiles = profiles.filter(or_(
                WorkerProfile.category_slug == category["slug"],
                and_(
                    WorkerProfile.category_slug.is_(None),
                    ~or_(*known_terms),
                ),
            ))
        elif category["terms"]:
            legacy_matches = or_(*[
                field.ilike(f"%{term}%")
                for term in category["terms"]
                for field in (WorkerProfile.trade_name, User.name, WorkerProfile.bio)
            ])
            profiles = profiles.filter(or_(
                WorkerProfile.category_slug == category["slug"],
                and_(WorkerProfile.category_slug.is_(None), legacy_matches),
            ))
        else:
            profiles = profiles.filter(WorkerProfile.category_slug == category["slug"])
    if sous_categorie:
        profiles = profiles.filter(
            or_(
                WorkerProfile.subcategory_slug == sous_categorie,
                and_(
                    WorkerProfile.subcategory_slug.is_(None),
                    WorkerProfile.specialization.ilike(f"%{sous_categorie.replace('-', ' ')}%"),
                ),
            )
        )
    if urgence:
        profiles = profiles.filter(
            WorkerProfile.accepts_emergency.is_(True),
            WorkerProfile.available.is_(True),
        )
    if disponibles:
        profiles = profiles.filter(WorkerProfile.available.is_(True))
    ratings = review_summary()
    distances = {}
    per_page = 12
    if sort == "notes":
        rating_average = db.session.query(func.avg(Review.rating)).filter(
            Review.worker_id == WorkerProfile.id,
            Review.booking_id.isnot(None),
            Review.visible.is_(True),
        ).correlate(WorkerProfile).scalar_subquery()
        rating_count = db.session.query(func.count(Review.id)).filter(
            Review.worker_id == WorkerProfile.id,
            Review.booking_id.isnot(None),
            Review.visible.is_(True),
        ).correlate(WorkerProfile).scalar_subquery()
        profiles = profiles.order_by(
            rating_average.desc(), rating_count.desc(), User.name.asc()
        )
    elif sort == "popular":
        favorite_count = db.session.query(func.count(Favorite.id)).filter(
            Favorite.worker_id == WorkerProfile.id
        ).correlate(WorkerProfile).scalar_subquery()
        booking_count = db.session.query(func.count(Booking.id)).filter(
            Booking.worker_id == WorkerProfile.id,
            Booking.status.in_(("requested", "accepted", "completed")),
        ).correlate(WorkerProfile).scalar_subquery()
        interaction_count = favorite_count + booking_count
        profiles = profiles.order_by(
            interaction_count.desc(), User.created_at.desc(), User.name.asc()
        )
    elif sort == "new":
        profiles = profiles.order_by(User.created_at.desc(), User.name.asc())
    elif sort == "proche":
        all_profiles = profiles.order_by(User.name.asc()).all()
        if user_location:
            distances = {
                profile.id: distance_km(*user_location, profile)
                for profile in all_profiles
                if profile.latitude is not None and profile.longitude is not None
            }
            all_profiles.sort(key=lambda profile: (
                distances.get(profile.id) is None,
                distances.get(profile.id, math.inf),
                profile.user.name.casefold(),
            ))
        elif ville:
            city = ville.casefold()
            all_profiles.sort(key=lambda profile: (
                city not in (profile.city or "").casefold()
                and city not in (profile.service_area or "").casefold(),
                profile.user.name.casefold(),
            ))
            flash("Aucune position GPS n’a été partagée : résultats classés selon la ville.", "info")
        else:
            flash("Saisis une ville ou utilise ta position GPS pour trier par proximité.", "info")
        total = len(all_profiles)
        pages = max(1, math.ceil(total / per_page))
        page = min(page, pages)
        start = (page - 1) * per_page
        profiles = all_profiles[start:start + per_page]
        pagination = SimpleNamespace(
            page=page,
            pages=pages,
            total=total,
            has_prev=page > 1,
            prev_num=page - 1,
            has_next=page < pages,
            next_num=page + 1,
        )
    else:
        profiles = profiles.order_by(User.name.asc())
    if sort != "proche":
        pagination = profiles.paginate(page=page, per_page=per_page, error_out=False)
        profiles = pagination.items
    favorites = set()
    if current_user.is_authenticated and current_user.role in ("client", "worker"):
        favorites = {
            worker_id for (worker_id,) in db.session.query(Favorite.worker_id).filter_by(
                client_id=current_user.id
            ).all()
        }
    map_profiles = public_profiles_query().join(User).filter(
        WorkerProfile.latitude.isnot(None),
        WorkerProfile.longitude.isnot(None),
    )
    if query:
        term = f"%{query}%"
        map_search_fields = [
            WorkerProfile.trade_name.ilike(term),
            WorkerProfile.specialization.ilike(term),
            WorkerProfile.city.ilike(term),
            WorkerProfile.service_area.ilike(term),
            WorkerProfile.bio.ilike(term),
            WorkerProfile.skills.ilike(term),
            User.name.ilike(term),
        ]
        job_match = find_job_catalog_match(query)
        if job_match:
            for related in (*job_match["aliases"], *job_match["services"], job_match["name"]):
                related_term = f"%{related}%"
                map_search_fields.extend((
                    WorkerProfile.trade_name.ilike(related_term),
                    WorkerProfile.specialization.ilike(related_term),
                    WorkerProfile.skills.ilike(related_term),
                    WorkerProfile.bio.ilike(related_term),
                ))
        map_profiles = map_profiles.filter(or_(*map_search_fields))
    if metier:
        map_profiles = map_profiles.filter(WorkerProfile.trade_name.ilike(f"%{metier}%"))
    if ville:
        map_profiles = map_profiles.filter(or_(
            WorkerProfile.city.ilike(f"%{ville}%"),
            WorkerProfile.service_area.ilike(f"%{ville}%"),
        ))
    if category:
        map_profiles = map_profiles.filter(WorkerProfile.category_slug == category["slug"])
    if sous_categorie:
        map_profiles = map_profiles.filter(
            or_(
                WorkerProfile.subcategory_slug == sous_categorie,
                and_(
                    WorkerProfile.subcategory_slug.is_(None),
                    WorkerProfile.specialization.ilike(f"%{sous_categorie.replace('-', ' ')}%"),
                ),
            )
        )
    if urgence:
        map_profiles = map_profiles.filter(
            WorkerProfile.accepts_emergency.is_(True),
            WorkerProfile.available.is_(True),
        )
    if disponibles:
        map_profiles = map_profiles.filter(WorkerProfile.available.is_(True))

    map_markers = []
    for profile in map_profiles.order_by(User.name.asc()).all():
        distance = distance_km(*user_location, profile) if user_location else None
        if radius and distance is not None and distance > float(radius):
            continue
        rating = ratings.get(profile.id)
        whatsapp = whatsapp_url(profile)
        contact_url = (
            url_for("conversation", user_id=profile.user_id)
            if current_user.is_authenticated
            and current_user.role in ("client", "worker")
            and current_user.id != profile.user_id
            else (whatsapp or (f"tel:{profile.phone}" if profile.phone else None))
        )
        map_markers.append({
            "id": profile.id,
            "name": profile.user.name,
            "initial": profile.user.name[:1].upper(),
            "photo": profile.photo,
            "trade": profile.trade_name,
            "specialization": profile.specialization,
            "bio": (profile.bio or "")[:180],
            "rate": rate_label(profile),
            "city": profile.city,
            "country": profile.country,
            "latitude": round(profile.latitude, 3),
            "longitude": round(profile.longitude, 3),
            "distance": round(distance, 1) if distance is not None else None,
            "available": bool(profile.available and profile.availability_status == "available"),
            "identity_verified": profile.identity_status == "verified",
            "rating": rating["average"] if rating else None,
            "review_count": rating["count"] if rating else 0,
            "profile_url": url_for("profil_travailleur", id=profile.id),
            "contact_url": contact_url,
            "contact_label": "Contacter" if contact_url else None,
        })
    highlighted_marker = next(
        (marker for marker in map_markers if marker["id"] == worker_id),
        None,
    )
    map_center = (
        [highlighted_marker["latitude"], highlighted_marker["longitude"]]
        if highlighted_marker
        else ([user_location[0], user_location[1]] if user_location else [18.5944, -72.3074])
    )
    return render_template(
        "professionals.html",
        travailleurs=profiles,
        query=query,
        metier=metier,
        ville=ville,
        categorie=categorie if category else "",
        categories=categories,
        sous_categorie=sous_categorie,
        subcategories=get_subcategories(categorie),
        urgence=urgence,
        disponibles=disponibles,
        sort=sort,
        ratings=ratings,
        favorites=favorites,
        distances=distances,
        user_location=user_location,
        pagination=pagination,
        map_markers=map_markers,
        map_center=map_center,
        highlighted_id=worker_id,
        radius=radius,
        previous_url=retour,
        location_allowed=(
            not current_user.is_authenticated
            or current_user.role not in ("client", "worker")
            or current_user.share_location_allowed
        ),
    )


@app.route("/a-propos")
def about():
    return render_template("about.html")


@app.route("/categories")
def categories_page():
    return render_template(
        "categories.html",
        categories=get_categories(),
        rankings_by_category=top_rated_profiles_by_category(),
    )


@app.route("/api/recherche-suggestions")
def search_suggestions():
    term = request.args.get("q", "").strip()[:60]
    if len(term) < 2:
        return {"items": []}

    like = f"%{term}%"
    suggestions = []
    names = db.session.query(User.name).join(
        WorkerProfile, WorkerProfile.user_id == User.id
    ).filter(
        WorkerProfile.visible.is_(True),
        User.name.ilike(like),
    ).distinct().limit(5).all()
    for (name,) in names:
        suggestions.append({"label": name, "type": "Nom"})

    trades = db.session.query(WorkerProfile.trade_name).filter(
        WorkerProfile.visible.is_(True),
        WorkerProfile.trade_name.ilike(like),
    ).distinct().limit(8).all()
    for (trade,) in trades:
        if trade:
            suggestions.append({"label": trade, "type": "Métier"})

    specialties = db.session.query(WorkerProfile.specialization).filter(
        WorkerProfile.visible.is_(True),
        WorkerProfile.specialization.isnot(None),
        WorkerProfile.specialization.ilike(like),
    ).distinct().limit(5).all()
    for (specialty,) in specialties:
        if specialty:
            suggestions.append({"label": specialty, "type": "Spécialité"})

    normalized_term = normalize_search_text(term)
    for job in JOB_CATALOG:
        searchable = " ".join((
            normalize_search_text(job["name"]),
            " ".join(normalize_search_text(alias) for alias in job["aliases"]),
            " ".join(normalize_search_text(service) for service in job["services"]),
        ))
        if normalized_term in searchable:
            suggestions.append({"label": job["name"], "type": "Métier"})
            for service in job["services"]:
                if normalized_term in normalize_search_text(service):
                    suggestions.append({"label": service, "type": "Service"})

    for category in get_categories():
        if term.casefold() in category["name"].casefold():
            suggestions.append({"label": category["name"], "type": "Catégorie"})

    unique = []
    seen = set()
    for item in suggestions:
        key = item["label"].casefold()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return {"items": unique[:12]}


@app.route("/api/metiers")
def job_catalog_api():
    term = normalize_search_text(request.args.get("q", "").strip())
    items = []
    for item in JOB_CATALOG:
        searchable = " ".join((
            normalize_search_text(item["name"]),
            " ".join(normalize_search_text(alias) for alias in item["aliases"]),
            " ".join(normalize_search_text(service) for service in item["services"]),
        ))
        if term and term not in searchable:
            continue
        items.append({
            "name": item["name"],
            "category": item["category"],
            "subcategory": item["subcategory"],
            "services": list(item["services"]),
            "aliases": list(item["aliases"]),
        })
    return {"items": items[:30]}


@app.route("/api/metiers/<job_name>")
def job_catalog_detail(job_name):
    match = find_job_catalog_match(job_name)
    if not match:
        abort(404)
    return {
        "name": match["name"],
        "category": match["category"],
        "subcategory": match["subcategory"],
        "services": list(match["services"]),
    }


@app.route("/api/sous-categories/<category_slug>")
def subcategories_api(category_slug):
    return {
        "items": get_subcategories(category_slug),
    }


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        subject = request.form.get("subject", "").strip()
        body = request.form.get("body", "").strip()
        errors = []
        if not name or len(name) > 100:
            errors.append("Indique un nom de 1 à 100 caractères.")
        if "@" not in email or "." not in email.split("@")[-1] or len(email) > 255:
            errors.append("Indique une adresse e-mail valide.")
        if not subject or len(subject) > 150:
            errors.append("Indique un sujet de 1 à 150 caractères.")
        if not body or len(body) > 5000:
            errors.append("Le message doit contenir de 1 à 5 000 caractères.")
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            contact_message = ContactMessage(
                name=name,
                email=email,
                subject=subject,
                body=body,
            )
            db.session.add(contact_message)
            for administrator in User.query.filter_by(role="admin").all():
                add_notification(
                    administrator.id,
                    "contact",
                    f"Nouveau message : {subject}",
                    f"{name} ({email}) — {body[:350]}",
                    url_for("notifications"),
                )
            db.session.commit()
            flash("Ton message a été transmis à l’équipe Proxa.", "success")
            return redirect(url_for("contact"))
    return render_template("contact.html")


@app.route("/connexion", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            login_user(user, remember=True)
            return redirect(
                safe_local_url(request.form.get("next"))
                or url_for("dashboard")
            )
        flash("Adresse e-mail ou mot de passe incorrect.", "error")
    return render_template(
        "login.html",
        show_login_form=request.method == "POST" or request.args.get("form") == "1",
    )


@app.route("/profil/photo", methods=["GET", "POST"])
@login_required
def profile_photo_setup():
    profile = current_user.profile if current_user.role == "worker" else None
    current_photo = (
        profile.photo if profile and profile.photo
        else current_user.photo
    )
    photo_directory = os.path.join(
        app.static_folder, "uploads", "profile-photos"
    )

    def remove_stored_photo(photo_url):
        if not photo_url:
            return
        parsed = urlparse(photo_url)
        prefix = "/static/uploads/profile-photos/"
        if parsed.scheme or parsed.netloc or not parsed.path.startswith(prefix):
            return
        filename = parsed.path[len(prefix):]
        if filename and filename == os.path.basename(filename):
            filepath = os.path.join(photo_directory, filename)
            if os.path.isfile(filepath):
                os.remove(filepath)

    if request.method == "POST":
        action = request.form.get("action", "save")
        next_url = safe_local_url(request.form.get("next")) or url_for("dashboard")
        if action in ("skip", "continue"):
            return redirect(next_url)
        if action == "delete":
            old_photos = {current_user.photo, profile.photo if profile else None}
            current_user.photo = None
            if profile:
                profile.photo = None
            db.session.commit()
            for old_photo in old_photos:
                remove_stored_photo(old_photo)
            flash("Ta photo de profil a été supprimée.", "success")
            return redirect(url_for("profile_photo_setup"))
        if action != "save":
            abort(400)

        uploaded_photo = (
            request.files.get("photo_gallery")
            or request.files.get("photo_camera")
        )
        if not uploaded_photo or not uploaded_photo.filename:
            if current_photo:
                return redirect(next_url)
            flash("Choisis une photo ou sélectionne « Plus tard ».", "error")
            return render_template(
                "profile_photo.html",
                current_photo=current_photo,
                next_url=next_url,
            )

        image_data = uploaded_photo.read(5 * 1024 * 1024 + 1)
        if len(image_data) > 5 * 1024 * 1024:
            flash("La photo ne doit pas dépasser 5 Mo.", "error")
        else:
            image_extension = None
            if image_data.startswith(b"\xff\xd8\xff"):
                image_extension = "jpg"
            elif image_data.startswith(b"\x89PNG\r\n\x1a\n"):
                image_extension = "png"
            elif (
                len(image_data) >= 12
                and image_data[:4] == b"RIFF"
                and image_data[8:12] == b"WEBP"
            ):
                image_extension = "webp"
            if image_extension is None:
                flash("Format non pris en charge. Utilise une image JPG, PNG ou WebP.", "error")
            else:
                os.makedirs(photo_directory, exist_ok=True)
                filename = f"{secrets.token_hex(16)}.{image_extension}"
                with open(os.path.join(photo_directory, filename), "xb") as image_file:
                    image_file.write(image_data)
                image_url = f"/static/uploads/profile-photos/{filename}"
                old_photos = {current_user.photo, profile.photo if profile else None}
                current_user.photo = image_url
                if profile:
                    profile.photo = image_url
                db.session.commit()
                for old_photo in old_photos:
                    if old_photo != image_url:
                        remove_stored_photo(old_photo)
                flash("Ta photo de profil a été enregistrée.", "success")
                return redirect(next_url)

    return render_template(
        "profile_photo.html",
        current_photo=current_photo,
        next_url=safe_local_url(request.form.get("next")) or url_for("dashboard"),
    )


@app.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.role == "client":
        return redirect(url_for("client_dashboard"))
    if current_user.role == "worker":
        return redirect(url_for("worker_dashboard"))
    profile = current_user.profile
    profile_complete = profile_is_complete(profile)
    bookings = []
    favorites = []
    reviews_to_write = []
    if current_user.role == "worker":
        bookings = Booking.query.filter_by(worker_id=profile.id).order_by(
            Booking.requested_for.asc()
        ).all() if profile else []
    elif current_user.role == "client":
        bookings = Booking.query.filter_by(client_id=current_user.id).order_by(
            Booking.requested_for.desc()
        ).all()
        favorites = Favorite.query.join(WorkerProfile).filter(
            Favorite.client_id == current_user.id,
            WorkerProfile.visible.is_(True),
        ).order_by(Favorite.created_at.desc()).all()
        reviews_to_write = [
            booking for booking in bookings
            if booking.status == "completed"
            and Review.query.filter_by(booking_id=booking.id).first() is None
        ]
    return render_template(
        "dashboard.html",
        profile=profile,
        profile_complete=profile_complete,
        bookings=bookings,
        favorites=favorites,
        reviews_to_write=reviews_to_write,
        ratings=review_summary(),
    )


def require_role(role):
    if current_user.role != role and not (
        role == "client" and current_user.role == "worker"
    ):
        abort(403)


@app.route("/client/tableau-de-bord")
@app.route("/client/dashboard")
@login_required
def client_dashboard():
    require_role("client")
    bookings = Booking.query.filter_by(client_id=current_user.id).order_by(
        Booking.requested_for.desc()
    ).limit(5).all()
    favorites_count = Favorite.query.filter_by(client_id=current_user.id).count()
    unread_count = Notification.query.filter_by(
        recipient_id=current_user.id, read_at=None
    ).count()
    message_count = Message.query.filter_by(
        recipient_id=current_user.id, read_at=None
    ).count()
    return render_template(
        "client_dashboard.html",
        bookings=bookings,
        favorites_count=favorites_count,
        unread_count=unread_count,
        message_count=message_count,
    )


@app.route("/client/rendez-vous")
@login_required
def client_appointments():
    require_role("client")
    bookings = Booking.query.filter_by(client_id=current_user.id).order_by(
        Booking.requested_for.desc()
    ).all()
    reviews_to_write = [
        booking for booking in bookings
        if booking.status == "completed"
        and Review.query.filter_by(booking_id=booking.id).first() is None
    ]
    return render_template(
        "client_appointments.html",
        bookings=bookings,
        reviews_to_write=reviews_to_write,
    )


@app.route("/client/favoris")
@login_required
def client_favorites():
    require_role("client")
    favorites = Favorite.query.join(WorkerProfile).filter(
        Favorite.client_id == current_user.id,
        WorkerProfile.visible.is_(True),
    ).order_by(Favorite.created_at.desc()).all()
    return render_template("client_favorites.html", favorites=favorites)


@app.route("/client/profil", methods=["GET", "POST"])
@login_required
def client_profile():
    require_role("client")
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        city = request.form.get("city", "").strip()
        errors = []
        if not name or len(name) > 100:
            errors.append("Le nom doit contenir de 1 à 100 caractères.")
        if len(phone) > 30:
            errors.append("Le téléphone ne doit pas dépasser 30 caractères.")
        if len(city) > 80:
            errors.append("La ville ne doit pas dépasser 80 caractères.")
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            current_user.name = name
            current_user.phone = phone
            current_user.city = city
            db.session.commit()
            flash("Ton profil client a été mis à jour.", "success")
            return redirect(url_for("client_profile"))
    return render_template("client_profile.html")


@app.route("/client/devenir-professionnel", methods=["POST"])
@login_required
def become_professional():
    if current_user.role == "worker":
        return redirect(url_for("worker_dashboard"))
    if current_user.role != "client":
        abort(403)

    if not current_user.profile:
        db.session.add(WorkerProfile(user_id=current_user.id, country="Haïti"))
    current_user.role = "worker"
    db.session.commit()
    flash("Ton espace professionnel est activé. Tu gardes aussi ton espace client.", "success")
    return redirect(url_for("worker_dashboard"))


@app.route("/client/confidentialite", methods=["GET", "POST"])
@app.route("/client/parametres", methods=["GET", "POST"])
@login_required
def client_privacy():
    require_role("client")
    if request.method == "POST":
        current_user.share_location_allowed = request.form.get("share_location_allowed") == "on"
        db.session.commit()
        flash("Tes paramètres de confidentialité ont été enregistrés.", "success")
        return redirect(url_for("client_privacy"))
    return render_template("client_privacy.html")


@app.route("/travailleur/tableau-de-bord")
@app.route("/travailleur/dashboard")
@login_required
def worker_dashboard():
    require_role("worker")
    profile = current_user.profile
    bookings = Booking.query.filter_by(worker_id=profile.id).order_by(
        Booking.requested_for.asc()
    ).limit(5).all() if profile else []
    profile_complete = profile_is_complete(profile)
    profile_public = bool(profile and profile.visible and profile_complete)
    return render_template(
        "worker_dashboard.html",
        profile=profile,
        profile_complete=profile_complete,
        profile_public=profile_public,
        bookings=bookings,
    )


@app.route("/travailleur/demandes")
@login_required
def worker_requests():
    require_role("worker")
    profile = current_user.profile
    bookings = Booking.query.filter_by(worker_id=profile.id).order_by(
        Booking.requested_for.asc()
    ).all() if profile else []
    return render_template("worker_requests.html", bookings=bookings)


@app.route("/travailleur/clients")
@login_required
def worker_clients():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    bookings = Booking.query.filter_by(worker_id=profile.id).order_by(
        Booking.created_at.desc()
    ).all()
    clients = {}
    for booking in bookings:
        clients.setdefault(booking.client_id, {
            "client": booking.client,
            "booking_count": 0,
            "last_booking": booking,
        })
        clients[booking.client_id]["booking_count"] += 1
    return render_template(
        "worker_clients.html",
        clients=list(clients.values()),
    )


@app.route("/travailleur/profil", methods=["GET", "POST"])
@login_required
def worker_profile_page():
    require_role("worker")
    return edit_profile()


@app.route("/travailleur/services", methods=["GET", "POST"])
@login_required
def worker_services():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        fields = {
            "trade_name": (100, "Métier"),
            "category_slug": (40, "Catégorie"),
            "subcategory_slug": (80, "Sous-catégorie"),
            "city": (80, "Ville"),
            "service_area": (200, "Zone desservie"),
            "bio": (2000, "Description"),
            "phone": (30, "Téléphone"),
            "whatsapp": (30, "WhatsApp"),
        }
        values = {field: request.form.get(field, "").strip() for field in fields}
        values["phone"] = normalize_haitian_phone(values["phone"])
        values["whatsapp"] = normalize_haitian_phone(values["whatsapp"])
        job_match = find_job_catalog_match(values["trade_name"])
        if not values["category_slug"] and job_match:
            values["category_slug"] = job_match["category"]
            values["subcategory_slug"] = job_match["subcategory"]
        elif not values["category_slug"]:
            values["category_slug"] = "autres"
        errors = [
            f"{label} : maximum {limit} caractères."
            for field, (limit, label) in fields.items()
            if len(values[field]) > limit
        ]
        if not values["trade_name"] or not values["city"] or not values["category_slug"]:
            errors.append("Le métier, la catégorie et la ville sont obligatoires.")
        elif not ServiceCategory.query.filter_by(
            slug=values["category_slug"], enabled=True
        ).first():
            errors.append("Choisis une catégorie disponible.")
        valid_subcategories = {
            item["slug"] for item in get_subcategories(values["category_slug"])
        }
        if values["subcategory_slug"] and values["subcategory_slug"] not in valid_subcategories:
            errors.append("Choisis une sous-catégorie disponible.")
        if not values["phone"] and not values["whatsapp"]:
            errors.append("Indique au moins un moyen de contact.")
        rate_type = request.form.get("rate_type", "")
        if rate_type not in (*RATE_TYPES, "custom"):
            errors.append("Choisis un mode de tarif valide.")
        rate = request.form.get("rate", "").strip()
        if rate_type in ("fixed", "hour", "day"):
            try:
                amount = Decimal(rate.replace(",", "."))
                if not amount.is_finite() or amount <= 0 or amount > Decimal("10000000"):
                    raise InvalidOperation
                rate = format(amount.normalize(), "f")
            except InvalidOperation:
                errors.append("Indique un tarif positif valide en HTG.")
        elif rate_type == "custom" and not rate:
            errors.append("Indique ton tarif personnalisé.")
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            for field, value in values.items():
                setattr(profile, field, value)
            profile.rate_type = rate_type
            profile.rate = "" if rate_type == "quote" else rate
            db.session.commit()
            flash("Tes services ont été mis à jour.", "success")
            return redirect(url_for("worker_services"))
    return render_template(
        "worker_services.html",
        profile=profile,
        categories=get_categories(),
        subcategories=get_subcategories(profile.category_slug),
    )


@app.route("/travailleur/tarifs", methods=["GET", "POST"])
@login_required
def worker_rates():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        rate_type = request.form.get("rate_type", "").strip()
        rate = request.form.get("rate", "").strip()
        errors = []
        if rate_type not in (*RATE_TYPES, "custom"):
            errors.append("Choisis un mode de tarification valide.")
        if rate_type in ("fixed", "hour", "day"):
            try:
                amount = Decimal(rate.replace(",", "."))
                if not amount.is_finite() or amount <= 0 or amount > Decimal("10000000"):
                    raise InvalidOperation
                rate = format(amount.normalize(), "f")
            except InvalidOperation:
                errors.append("Indique un montant positif valide en HTG.")
        elif rate_type in ("quote", "custom"):
            if rate_type == "quote":
                rate = ""
            elif not rate:
                errors.append("Indique ton tarif personnalisé.")
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            profile.rate_type = rate_type
            profile.rate = rate
            db.session.commit()
            flash("Tes tarifs ont été enregistrés.", "success")
            return redirect(url_for("worker_rates"))
    return render_template("worker_rates.html", profile=profile)


@app.route("/travailleur/portfolio", methods=["GET", "POST"])
@login_required
def worker_portfolio():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        skills = request.form.get("skills", "").strip()
        specialization = request.form.get("specialization", "").strip()
        experience = request.form.get("experience", "").strip()
        certifications = request.form.get("certifications", "").strip()
        urls = request.form.get("portfolio_urls", "").strip()
        errors = []
        for value, maximum, label in (
            (skills, 500, "Compétences"),
            (specialization, 200, "Spécialisation"),
            (experience, 1000, "Expérience"),
            (certifications, 2000, "Certifications"),
            (urls, 2000, "Portfolio"),
        ):
            if len(value) > maximum:
                errors.append(f"{label} : maximum {maximum} caractères.")
        for value in urls.splitlines():
            if value.strip():
                parsed = urlparse(value.strip())
                if parsed.scheme not in ("http", "https") or not parsed.netloc:
                    errors.append("Chaque lien du portfolio doit être une URL http(s) valide.")
                    break
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            profile.skills = skills
            profile.specialization = specialization
            profile.experience = experience
            profile.certifications = certifications
            profile.portfolio_urls = urls
            db.session.commit()
            flash("Ton portfolio a été enregistré.", "success")
            return redirect(url_for("worker_portfolio"))
    return render_template("worker_portfolio.html", profile=profile)


@app.route("/travailleur/disponibilites", methods=["GET", "POST"])
@login_required
def worker_availability():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        status = request.form.get("availability_status", "")
        if status not in ("available", "busy", "unavailable"):
            abort(400)
        profile.availability_status = status
        profile.available = status == "available"
        profile.accepts_emergency = request.form.get("accepts_emergency") == "on"
        db.session.commit()
        flash("Tes disponibilités ont été mises à jour.", "success")
        return redirect(url_for("worker_availability"))
    return render_template("worker_availability.html", profile=profile)


@app.route("/travailleur/parametres", methods=["GET", "POST"])
@login_required
def worker_settings():
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        status = request.form.get("availability_status", "")
        if status not in ("available", "busy", "unavailable"):
            abort(400)
        profile.availability_status = status
        profile.available = status == "available"
        profile.accepts_emergency = request.form.get("accepts_emergency") == "on"
        db.session.commit()
        flash("Tes paramètres professionnels ont été enregistrés.", "success")
        return redirect(url_for("worker_settings"))
    return render_template("worker_availability.html", profile=profile)


@app.route("/travailleur/verification", methods=["GET", "POST"])
@login_required
def worker_verification():
    if not app.config["IDENTITY_VERIFICATION_ENABLED"]:
        abort(404)
    require_role("worker")
    profile = current_user.profile
    if not profile:
        abort(404)
    if request.method == "POST":
        latest = IdentityVerification.query.filter_by(worker_id=profile.id).order_by(
            IdentityVerification.created_at.desc()
        ).first()
        if profile.identity_status == "verified":
            flash("Ton identité est déjà vérifiée.", "info")
        elif latest and latest.status == "pending":
            flash("Ta demande de vérification est déjà en cours.", "info")
        else:
            document_type = request.form.get("document_type", "").strip()
            document = request.files.get("identity_document")
            if document_type not in ("cin", "passport", "other"):
                flash("Choisis le type de document d’identité.", "error")
                return redirect(url_for("worker_verification"))
            if document is None or not document.filename:
                flash("Ajoute une copie privée de ton document d’identité.", "error")
                return redirect(url_for("worker_verification"))

            original_name = secure_filename(document.filename)
            extension = os.path.splitext(original_name)[1].lower()
            allowed_extensions = {".jpg", ".jpeg", ".png", ".pdf"}
            allowed_mimes = {"image/jpeg", "image/png", "application/pdf"}
            if extension not in allowed_extensions or document.mimetype not in allowed_mimes:
                flash("Le document doit être un fichier JPG, PNG ou PDF.", "error")
                return redirect(url_for("worker_verification"))
            document.stream.seek(0, os.SEEK_END)
            document_size = document.stream.tell()
            document.stream.seek(0)
            if document_size > 5 * 1024 * 1024:
                flash("Le document ne doit pas dépasser 5 Mo.", "error")
                return redirect(url_for("worker_verification"))

            private_name = f"{secrets.token_hex(20)}{extension}"
            private_path = os.path.join(app.config["PRIVATE_IDENTITY_DIR"], private_name)
            document.save(private_path)
            verification = IdentityVerification(
                worker_id=profile.id,
                provider="manual",
                provider_reference=secrets.token_hex(16),
                document_type=document_type,
                document_filename=original_name,
                document_storage_name=private_name,
                document_mime=document.mimetype,
                document_size=document_size,
            )
            db.session.add(verification)
            profile.identity_status = "pending"
            db.session.commit()
            flash("Ta demande de vérification a été envoyée pour examen réel.", "success")
        return redirect(url_for("worker_verification"))
    latest = IdentityVerification.query.filter_by(worker_id=profile.id).order_by(
        IdentityVerification.created_at.desc()
    ).first()
    return render_template("worker_verification.html", profile=profile, identity_verification=latest)


@app.route('/profil/<int:id>')
def profil_travailleur(id):
    profile = visible_profile_or_404(id)
    categories = get_categories()
    category = next(
        (item for item in categories if item["slug"] == profile.category_slug),
        None,
    )
    subcategory = next(
        (
            item for item in get_subcategories(profile.category_slug)
            if item["slug"] == profile.subcategory_slug
        ),
        None,
    )
    whatsapp_number = "".join(
        character for character in (profile.whatsapp or "") if character.isdigit()
    )
    whatsapp_message = quote(
        f"Bonjour {profile.user.name}, je vous contacte depuis Proxa au sujet de vos services."
    )
    vertical_mode = request.args.get("discover") == "1"
    discovery_return = safe_local_url(request.args.get("retour")) or url_for("professionals")
    discovery_navigation = {"previous": None, "next": None, "position": None, "total": 0}
    if vertical_mode:
        raw_ids = request.args.get("ids", "")
        discovery_ids = []
        for raw_id in raw_ids.split(","):
            try:
                discovery_ids.append(int(raw_id))
            except (TypeError, ValueError):
                continue
        discovery_ids = list(dict.fromkeys(discovery_ids))
        if id not in discovery_ids:
            discovery_ids.insert(0, id)
        current_index = discovery_ids.index(id)
        profiles_by_id = {
            item.id: item
            for item in public_profiles_query().filter(
                WorkerProfile.id.in_(discovery_ids)
            ).all()
        }
        discovery_navigation["position"] = current_index + 1
        discovery_navigation["total"] = len(discovery_ids)
        if current_index > 0:
            previous_id = discovery_ids[current_index - 1]
            if previous_id in profiles_by_id:
                discovery_navigation["previous"] = {
                    "url": url_for(
                        "profil_travailleur",
                        id=previous_id,
                        discover=1,
                        ids=",".join(str(item_id) for item_id in discovery_ids),
                        retour=discovery_return,
                    )
                }
        if current_index + 1 < len(discovery_ids):
            next_id = discovery_ids[current_index + 1]
            if next_id in profiles_by_id:
                discovery_navigation["next"] = {
                    "url": url_for(
                        "profil_travailleur",
                        id=next_id,
                        discover=1,
                        ids=",".join(str(item_id) for item_id in discovery_ids),
                        retour=discovery_return,
                    )
                }
    reviews_query = Review.query.filter(
        Review.worker_id == profile.id,
        Review.booking_id.isnot(None),
        Review.visible.is_(True),
    ).order_by(Review.created_at.desc())
    review_booking = None
    if current_user.is_authenticated and current_user.role in ("client", "worker"):
        review_booking = Booking.query.outerjoin(
            Review, Review.booking_id == Booking.id
        ).filter(
            Booking.client_id == current_user.id,
            Booking.worker_id == profile.id,
            Booking.status == "completed",
            Review.id.is_(None),
        ).order_by(Booking.requested_for.desc()).first()
    return render_template(
        "profil.html",
        travailleur=profile,
        category_name=category["name"] if category else None,
        subcategory_name=subcategory["name"] if subcategory else profile.specialization,
        whatsapp_link=(
            f"https://wa.me/{whatsapp_number}?text={whatsapp_message}"
            if whatsapp_number else None
        ),
        rate_label=rate_label(profile),
        rating=review_summary().get(profile.id),
        reviews=(
            reviews_query.limit(5).all()
            if vertical_mode else reviews_query.all()
        ),
        is_favorite=(
            current_user.is_authenticated
            and current_user.role in ("client", "worker")
            and Favorite.query.filter_by(client_id=current_user.id, worker_id=profile.id).first()
            is not None
        ),
        min_booking_datetime=datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%dT%H:%M"),
        vertical_mode=vertical_mode,
        discovery_return=discovery_return,
        discovery_navigation=discovery_navigation,
        review_booking_id=review_booking.id if review_booking else None,
    )


@app.route("/edit-profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    # S'assure que seul un travailleur peut modifier son profil professionnel
    if current_user.role != "worker":
        flash("Accès réservé aux professionnels.", "error")
        return redirect(url_for("dashboard"))
    
    # Récupère le profil du travailleur connecté (ou en crée un si inexistant)
    profile = current_user.profile
    if not profile:
        profile = WorkerProfile(user_id=current_user.id, country="Haïti")
        db.session.add(profile)
        db.session.commit()

    if request.method == "POST":
        rate_type = request.form.get("rate_type", "").strip()
        values = {
            "trade_name": request.form.get("trade_name", "").strip(),
            "category_slug": request.form.get("category_slug", "").strip(),
            "subcategory_slug": request.form.get("subcategory_slug", "").strip(),
            "rate": request.form.get("rate", "").strip(),
            "city": request.form.get("city", "").strip(),
            "service_area": request.form.get("service_area", "").strip(),
            "bio": request.form.get("bio", "").strip(),
            "phone": normalize_haitian_phone(request.form.get("phone", "").strip()),
            "whatsapp": normalize_haitian_phone(request.form.get("whatsapp", "").strip()),
            "photo": request.form.get("photo", "").strip(),
            "skills": request.form.get("skills", "").strip(),
            "experience_years": request.form.get("experience_years", "").strip(),
            "experience": request.form.get("experience", "").strip(),
            "specialization": request.form.get("specialization", "").strip(),
            "portfolio_urls": request.form.get("portfolio_urls", "").strip(),
            "certifications": request.form.get("certifications", "").strip(),
        }
        share_location = request.form.get("share_location") == "on"
        latitude = longitude = None
        errors = []
        if share_location:
            raw_latitude = request.form.get("latitude", "").strip()
            raw_longitude = request.form.get("longitude", "").strip()
            if (
                not raw_latitude and not raw_longitude
                and profile.latitude is not None and profile.longitude is not None
            ):
                latitude, longitude = profile.latitude, profile.longitude
            elif not raw_latitude or not raw_longitude:
                errors = ["Utilise le bouton GPS pour enregistrer ta position."]
            else:
                try:
                    latitude, longitude = float(raw_latitude), float(raw_longitude)
                except ValueError:
                    latitude = longitude = None
                    errors = ["La position GPS indiquée n'est pas valide."]
                else:
                    if (
                        not math.isfinite(latitude) or not math.isfinite(longitude)
                        or not -90 <= latitude <= 90 or not -180 <= longitude <= 180
                    ):
                        latitude = longitude = None
                        errors = ["La position GPS indiquée n'est pas valide."]
                    else:
                        latitude, longitude = round(latitude, 3), round(longitude, 3)
        job_match = find_job_catalog_match(values["trade_name"])
        if not values["category_slug"] and job_match:
            values["category_slug"] = job_match["category"]
            values["subcategory_slug"] = job_match["subcategory"]
        elif not values["category_slug"]:
            values["category_slug"] = "autres"
        limits = {
            "trade_name": 100,
            "category_slug": 40,
            "subcategory_slug": 80,
            "rate": 50,
            "city": 80,
            "service_area": 200,
            "bio": 2000,
            "phone": 30,
            "whatsapp": 30,
            "photo": 200,
            "skills": 500,
            "experience_years": 30,
            "experience": 1000,
            "specialization": 200,
            "portfolio_urls": 2000,
            "certifications": 2000,
        }
        labels = {
            "trade_name": "Le métier",
            "category_slug": "La catégorie",
            "subcategory_slug": "La sous-catégorie",
            "rate": "Le tarif",
            "city": "La ville",
            "service_area": "La zone desservie",
            "bio": "La description",
            "phone": "Le téléphone",
            "whatsapp": "Le numéro WhatsApp",
            "photo": "Le lien de la photo",
            "skills": "Les compétences",
            "experience_years": "L’expérience",
            "experience": "L’expérience",
            "specialization": "La spécialisation",
            "portfolio_urls": "Les liens du portfolio",
            "certifications": "Les certifications",
        }
        errors += [
            f"{labels[field]} ne doit pas dépasser {limit} caractères."
            for field, limit in limits.items()
            if len(values[field]) > limit
        ]
        if not values["trade_name"]:
            errors.append("Indique ton métier.")
        if not values["category_slug"] or not ServiceCategory.query.filter_by(
            slug=values["category_slug"], enabled=True
        ).first():
            errors.append("Choisis une catégorie disponible.")
        valid_subcategories = {
            item["slug"] for item in get_subcategories(values["category_slug"])
        }
        if values["subcategory_slug"] and values["subcategory_slug"] not in valid_subcategories:
            errors.append("Choisis une sous-catégorie disponible.")
        if not values["city"]:
            errors.append("Indique ta ville ou ton quartier.")
        if values["experience_years"] and values["experience_years"] not in {
            "Moins d’un an",
            "1 à 3 ans",
            "4 à 7 ans",
            "8 à 15 ans",
            "Plus de 15 ans",
        }:
            errors.append("Choisis une durée d’expérience proposée.")
        if rate_type not in (*RATE_TYPES, "custom"):
            errors.append("Choisis un mode de tarification valide.")
        if rate_type == "custom" and profile.rate_type != "custom":
            errors.append("Choisis un mode de tarification proposé.")
        if rate_type in ("fixed", "hour", "day"):
            try:
                amount = Decimal(values["rate"].replace(",", "."))
                if not amount.is_finite() or amount <= 0 or amount > Decimal("10000000"):
                    raise InvalidOperation
                values["rate"] = format(amount.normalize(), "f")
            except InvalidOperation:
                errors.append("Indique un tarif positif valide en HTG.")
        if rate_type == "quote":
            values["rate"] = ""
        if not values["phone"] and not values["whatsapp"]:
            errors.append("Indique au moins un moyen de contact (téléphone ou WhatsApp).")
        if values["portfolio_urls"]:
            for portfolio_url in values["portfolio_urls"].splitlines():
                parsed_portfolio = urlparse(portfolio_url.strip())
                if portfolio_url.strip() and (parsed_portfolio.scheme not in ("http", "https") or not parsed_portfolio.netloc):
                    errors.append("Chaque lien du portfolio doit commencer par http:// ou https://.")
        if values["photo"]:
            from urllib.parse import urlparse
            photo_url = urlparse(values["photo"])
            if photo_url.scheme not in ("http", "https") or not photo_url.netloc:
                errors.append("Le lien de la photo doit commencer par http:// ou https://.")
        if errors:
            for error in errors:
                flash(error, "error")
            wizard_step = 1
            error_groups = (
                (1, ("métier", "catégorie", "sous-catégorie", "expérience")),
                (2, ("service", "compétence")),
                (3, ("tarif", "tarification")),
                (4, ("ville", "zone", "position")),
                (5, ("contact", "téléphone", "whatsapp", "portfolio", "photo", "certification", "description")),
            )
            for step, keywords in error_groups:
                if any(
                    keyword in error.casefold()
                    for error in errors
                    for keyword in keywords
                ):
                    wizard_step = step
                    break
            return render_template(
                "edit_profile.html",
                profile=profile,
                categories=get_categories(),
                subcategories=get_subcategories(values["category_slug"]),
                wizard_step=wizard_step,
            )

        for field, value in values.items():
            setattr(profile, field, value)
        profile.rate_type = rate_type
        profile.available = request.form.get("available") == "on"
        availability_status = request.form.get("availability_status", "available")
        profile.availability_status = availability_status if availability_status in ("available", "busy", "unavailable") else "available"
        profile.accepts_emergency = request.form.get("accepts_emergency") == "on"
        profile.verification_status = profile.verification_status or "none"
        profile.latitude = latitude
        profile.longitude = longitude
        db.session.commit()
        flash("Ton profil professionnel a été mis à jour.", "success")
        return redirect(url_for("profil_travailleur", id=profile.id))

    return render_template(
        "edit_profile.html",
        profile=profile,
        categories=get_categories(),
        subcategories=get_subcategories(profile.category_slug),
        wizard_step=1,
    )


@app.route("/favoris/<int:worker_id>", methods=["POST"])
@login_required
def toggle_favorite(worker_id):
    if current_user.role not in ("client", "worker"):
        abort(403)
    profile = visible_profile_or_404(worker_id)
    favorite = Favorite.query.filter_by(
        client_id=current_user.id, worker_id=profile.id
    ).first()
    if favorite:
        db.session.delete(favorite)
        flash("Professionnel retiré de tes favoris.", "success")
    else:
        db.session.add(Favorite(client_id=current_user.id, worker_id=profile.id))
        flash("Professionnel ajouté à tes favoris.", "success")
    db.session.commit()
    return redirect(
        safe_local_url(request.form.get("next"))
        or url_for("profil_travailleur", id=profile.id)
    )


@app.route("/profil/<int:worker_id>/demande", methods=["POST"])
@login_required
def request_booking(worker_id):
    if current_user.role not in ("client", "worker"):
        abort(403)
    profile = visible_profile_or_404(worker_id)
    if profile.user_id == current_user.id:
        abort(403)
    if not profile.available:
        flash("Ce professionnel n’accepte pas de nouvelles demandes actuellement.", "error")
        return redirect(url_for("profil_travailleur", id=profile.id))

    raw_datetime = request.form.get("requested_for", "").strip()
    details = request.form.get("details", "").strip()
    try:
        local_request = datetime.fromisoformat(raw_datetime).replace(tzinfo=LOCAL_TIMEZONE)
    except ValueError:
        local_request = None
    if not local_request or local_request <= datetime.now(LOCAL_TIMEZONE):
        flash("Choisis une date et une heure futures pour ta demande.", "error")
    elif len(details) > 2000:
        flash("Les détails ne doivent pas dépasser 2 000 caractères.", "error")
    else:
        booking = Booking(
            client_id=current_user.id,
            worker_id=profile.id,
            requested_for=local_request.astimezone(timezone.utc),
            details=details,
        )
        db.session.add(booking)
        add_notification(
            profile.user_id,
            "booking",
            "Nouvelle demande de rendez-vous",
            f"{current_user.name} souhaite planifier une prestation.",
            url_for("dashboard"),
        )
        db.session.commit()
        flash("Ta demande est envoyée. Le professionnel devra la confirmer.", "success")
        return redirect(url_for("client_dashboard"))
    return redirect(url_for("profil_travailleur", id=profile.id))


@app.route("/demandes/<int:booking_id>/statut", methods=["POST"])
@login_required
def update_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        abort(404)
    action = request.form.get("action")
    is_worker_side = booking.worker.user_id == current_user.id
    if current_user.role == "worker" and is_worker_side:
        transitions = {
            "accept": ("requested", "accepted", "Demande acceptée."),
            "decline": ("requested", "declined", "Demande refusée."),
            "complete": ("accepted", "completed", "Prestation marquée comme terminée."),
        }
    elif current_user.role in ("client", "worker") and booking.client_id == current_user.id:
        transitions = {
            "cancel": (("requested", "accepted"), "cancelled", "Demande annulée.")
        }
    else:
        abort(403)
    transition = transitions.get(action)
    if not transition:
        abort(400)
    allowed_current, new_status, message = transition
    if isinstance(allowed_current, tuple):
        allowed = booking.status in allowed_current
    else:
        allowed = booking.status == allowed_current
    if not allowed:
        flash("Cette action n’est pas possible pour l’état actuel de la demande.", "error")
    else:
        booking.status = new_status
        if is_worker_side:
            notification_title = {
                "accepted": "Demande acceptée",
                "declined": "Demande refusée",
                "completed": "Prestation terminée",
            }.get(new_status, "Mise à jour de rendez-vous")
            add_notification(
                booking.client_id,
                "booking",
                notification_title,
                f"{current_user.name} a mis à jour votre demande.",
                url_for("dashboard"),
            )
        else:
            add_notification(
                booking.worker.user_id,
                "booking",
                "Demande annulée",
                f"{current_user.name} a annulé la demande.",
                url_for("dashboard"),
            )
        db.session.commit()
        flash(message, "success")
    return redirect(url_for("worker_dashboard" if is_worker_side else "client_dashboard"))


@app.route("/demandes/<int:booking_id>/avis", methods=["POST"])
@login_required
def create_review(booking_id):
    if current_user.role not in ("client", "worker"):
        abort(403)
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        abort(404)
    if booking.client_id != current_user.id:
        abort(403)
    if booking.status != "completed":
        abort(400)
    if Review.query.filter_by(booking_id=booking.id).first():
        flash("Tu as déjà laissé un avis pour cette prestation.", "error")
        return redirect(url_for("dashboard"))
    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        rating = 0
    comment = request.form.get("comment", "").strip()
    if rating not in range(1, 6):
        flash("Choisis une note de 1 à 5.", "error")
    elif len(comment) > 1000:
        flash("L’avis ne doit pas dépasser 1 000 caractères.", "error")
    else:
        db.session.add(Review(
            worker_id=booking.worker_id,
            client_id=current_user.id,
            booking_id=booking.id,
            rating=rating,
            comment=comment,
        ))
        add_notification(
            booking.worker.user_id,
            "review",
            "Nouvel avis",
            f"{current_user.name} vous a attribué une note de {rating}/5.",
            url_for("profil_travailleur", id=booking.worker_id),
        )
        db.session.commit()
        flash("Merci pour ton avis.", "success")
        return redirect(url_for("dashboard"))
    return redirect(url_for("dashboard"))


@app.route("/profil/<int:worker_id>/signaler", methods=["POST"])
@login_required
def report_profile(worker_id):
    if current_user.role not in ("client", "worker"):
        abort(403)
    profile = visible_profile_or_404(worker_id)
    if profile.user_id == current_user.id:
        abort(403)
    reason = request.form.get("reason", "").strip()
    details = request.form.get("details", "").strip()
    reasons = {"fake": "Profil faux", "abuse": "Contenu inapproprié", "contact": "Coordonnées incorrectes", "other": "Autre"}
    if reason not in reasons:
        flash("Choisis un motif de signalement.", "error")
    elif len(details) > 1000:
        flash("Les détails ne doivent pas dépasser 1 000 caractères.", "error")
    elif ProfileReport.query.filter_by(
        reporter_id=current_user.id, worker_id=profile.id, status="open"
    ).first():
        flash("Tu as déjà un signalement en attente pour ce profil.", "error")
    else:
        db.session.add(ProfileReport(
            reporter_id=current_user.id,
            worker_id=profile.id,
            reason=reason,
            details=details,
        ))
        db.session.commit()
        flash("Merci. Ton signalement a été transmis à l’équipe Proxa.", "success")
    return redirect(url_for("profil_travailleur", id=profile.id))


@app.route("/carte")
def map_view():
    worker_id = request.args.get("worker", type=int)
    retour = safe_local_url(request.args.get("retour"))
    radius = request.args.get("rayon", "")
    if radius not in ("", "1", "5", "10", "20"):
        abort(400)
    parameters = {
        key: value
        for key, value in request.args.items()
        if key not in ("worker", "retour") and value
    }
    if worker_id:
        parameters["worker"] = worker_id
    if retour:
        parameters["retour"] = retour
    return redirect(url_for("professionals", **parameters))


@app.route("/client/notifications", endpoint="client_notifications")
@app.route("/travailleur/notifications", endpoint="worker_notifications")
@app.route("/notifications")
@login_required
def notifications():
    if request.path.startswith("/client/"):
        require_role("client")
    elif request.path.startswith("/travailleur/"):
        require_role("worker")
    notifications = Notification.query.filter_by(
        recipient_id=current_user.id
    ).order_by(Notification.created_at.desc()).all()
    return render_template("notifications.html", notifications=notifications)


@app.route("/notifications/lire-toutes", methods=["POST"])
@login_required
def mark_notifications_read():
    unread = Notification.query.filter_by(
        recipient_id=current_user.id,
        read_at=None,
    ).all()
    read_time = now()
    for notification in unread:
        notification.read_at = read_time
    db.session.commit()
    flash("Toutes les notifications ont été marquées comme lues.", "success")
    return redirect(url_for("notifications"))


@app.route("/notifications/<int:notification_id>/lue", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    notification = db.session.get(Notification, notification_id)
    if notification is None:
        abort(404)
    if notification.recipient_id != current_user.id:
        abort(403)
    notification.read_at = now()
    db.session.commit()
    return redirect(safe_local_url(request.form.get("next")) or notification.url or url_for("notifications"))


@app.route("/client/messages", endpoint="client_messages")
@app.route("/travailleur/messages", endpoint="worker_messages")
@app.route("/messages")
@login_required
def messages():
    if current_user.role not in ("client", "worker"):
        abort(403)
    if request.path.startswith("/client/"):
        require_role("client")
    elif request.path.startswith("/travailleur/"):
        require_role("worker")

    conversation_messages = Message.query.filter(
        or_(Message.sender_id == current_user.id, Message.recipient_id == current_user.id)
    ).order_by(Message.created_at.desc()).all()

    participant_ids = []
    for message in conversation_messages:
        participant_id = message.recipient_id if message.sender_id == current_user.id else message.sender_id
        if participant_id not in participant_ids:
            participant_ids.append(participant_id)

    participants = []
    for participant_id in participant_ids:
        participant = db.session.get(User, participant_id)
        if participant is None:
            continue
        allowed = (
            participant.role in ("client", "worker")
            and participant.id != current_user.id
            and (participant.role != current_user.role or current_user.role == "worker")
        )
        if not allowed:
            continue
        latest = next(
            message for message in conversation_messages
            if message.sender_id == participant_id or message.recipient_id == participant_id
        )
        unread = Message.query.filter_by(
            sender_id=participant_id,
            recipient_id=current_user.id,
            read_at=None,
        ).count()
        participants.append({"user": participant, "latest": latest, "unread": unread})

    favorite_profiles = Favorite.query.join(WorkerProfile).filter(
        Favorite.client_id == current_user.id,
        WorkerProfile.visible.is_(True),
    ).order_by(Favorite.created_at.desc()).limit(12).all()

    return render_template(
        "messages.html",
        participants=participants,
        conversation=None,
        conversation_messages=[],
        favorite_profiles=favorite_profiles,
    )


@app.route("/client/messages/<int:user_id>", methods=["GET", "POST"])
@app.route("/travailleur/messages/<int:user_id>", methods=["GET", "POST"])
@app.route("/messages/<int:user_id>", methods=["GET", "POST"])
@login_required
def conversation(user_id):
    if current_user.role not in ("client", "worker"):
        abort(403)
    if request.path.startswith("/client/"):
        require_role("client")
    elif request.path.startswith("/travailleur/"):
        require_role("worker")
    participant = db.session.get(User, user_id)
    if participant is None:
        abort(404)

    allowed = (
        participant.role in ("client", "worker")
        and participant.id != current_user.id
        and (participant.role != current_user.role or current_user.role == "worker")
    )
    if not allowed:
        abort(403)

    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not body:
            flash("Écris un message avant de l’envoyer.", "error")
        elif len(body) > 2000:
            flash("Le message ne doit pas dépasser 2 000 caractères.", "error")
        else:
            db.session.add(Message(
                sender_id=current_user.id,
                recipient_id=participant.id,
                body=body,
            ))
            add_notification(
                participant.id,
                "message",
                "Nouveau message",
                f"{current_user.name} vous a envoyé un message.",
                url_for("conversation", user_id=current_user.id),
            )
            db.session.commit()
            flash("Message envoyé.", "success")
            return redirect(url_for("conversation", user_id=participant.id))

    unread_messages = Message.query.filter_by(
        sender_id=participant.id,
        recipient_id=current_user.id,
        read_at=None,
    ).all()
    for message in unread_messages:
        message.read_at = now()
    db.session.commit()

    conversation_messages = Message.query.filter(
        or_(
            and_(Message.sender_id == current_user.id, Message.recipient_id == participant.id),
            and_(Message.sender_id == participant.id, Message.recipient_id == current_user.id),
        )
    ).order_by(Message.created_at.asc()).all()

    participant_ids = []
    all_messages = Message.query.filter(
        or_(Message.sender_id == current_user.id, Message.recipient_id == current_user.id)
    ).order_by(Message.created_at.desc()).all()
    for message in all_messages:
        participant_id = message.recipient_id if message.sender_id == current_user.id else message.sender_id
        if participant_id not in participant_ids:
            participant_ids.append(participant_id)
    participants = []
    for listed_id in participant_ids:
        listed_user = db.session.get(User, listed_id)
        if listed_user is None:
            continue
        listed_allowed = (
            listed_user.role in ("client", "worker")
            and (listed_user.role != current_user.role or current_user.role == "worker")
        )
        if not listed_allowed:
            continue
        latest = next(
            message for message in all_messages
            if (message.sender_id == listed_id and message.recipient_id == current_user.id)
            or (message.sender_id == current_user.id and message.recipient_id == listed_id)
        )
        unread = Message.query.filter_by(
            sender_id=listed_id,
            recipient_id=current_user.id,
            read_at=None,
        ).count()
        participants.append({"user": listed_user, "latest": latest, "unread": unread})

    favorite_profiles = Favorite.query.join(WorkerProfile).filter(
        Favorite.client_id == current_user.id,
        WorkerProfile.visible.is_(True),
    ).order_by(Favorite.created_at.desc()).limit(12).all()

    return render_template(
        "messages.html",
        participants=participants,
        conversation=participant,
        conversation_messages=conversation_messages,
        favorite_profiles=favorite_profiles,
    )


@app.route("/admin/verification/<int:worker_id>/<action>", methods=["POST"])
@login_required
def update_verification(worker_id, action):
    if current_user.role != "admin":
        abort(403)
    profile = db.session.get(WorkerProfile, worker_id)
    if profile is None:
        abort(404)
    if action not in ("approve", "reject"):
        abort(400)
    profile.verification_status = "verified" if action == "approve" else "rejected"
    add_notification(
        profile.user_id,
        "important",
        "Demande de vérification " + ("acceptée" if action == "approve" else "refusée"),
        "L’équipe Proxa a traité votre demande de vérification.",
        url_for("edit_profile"),
    )
    db.session.commit()
    flash("Statut de vérification mis à jour.", "success")
    return redirect(url_for("admin_reports"))


def require_admin():
    require_role("admin")


@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    require_admin()
    return render_template("admin_dashboard.html", stats={
        "users": User.query.count(),
        "workers": User.query.filter_by(role="worker").count(),
        "clients": User.query.filter_by(role="client").count(),
        "bookings": Booking.query.count(),
        "open_reports": ProfileReport.query.filter_by(status="open").count(),
        "pending_verifications": (
            WorkerProfile.query.filter_by(verification_status="pending").count()
            + IdentityVerification.query.filter_by(status="pending").count()
        ),
    })


@app.route("/admin/utilisateurs")
@login_required
def admin_users():
    require_admin()
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=users, title="Tous les utilisateurs")


@app.route("/admin/travailleurs")
@login_required
def admin_workers():
    require_admin()
    users = User.query.filter_by(role="worker").order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=users, title="Travailleurs")


@app.route("/admin/clients")
@login_required
def admin_clients():
    require_admin()
    users = User.query.filter_by(role="client").order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=users, title="Clients")


@app.route("/admin/utilisateurs/<int:user_id>/statut", methods=["POST"])
@login_required
def admin_toggle_user(user_id):
    require_admin()
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        abort(403)
    user.active = not user.active
    db.session.commit()
    flash("Statut du compte mis à jour.", "success")
    return redirect(safe_local_url(request.form.get("next")) or url_for("admin_users"))


@app.route("/admin/statistiques")
@login_required
def admin_statistics():
    require_admin()
    return render_template("admin_statistics.html", stats={
        "users": User.query.count(),
        "active_users": User.query.filter_by(active=True).count(),
        "workers": User.query.filter_by(role="worker").count(),
        "clients": User.query.filter_by(role="client").count(),
        "visible_profiles": WorkerProfile.query.filter_by(visible=True).count(),
        "bookings": Booking.query.count(),
        "reviews": Review.query.count(),
        "messages": Message.query.count(),
        "reports": ProfileReport.query.count(),
    })


@app.route("/admin/parametres", methods=["GET", "POST"])
@login_required
def admin_settings():
    require_admin()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        slug = request.form.get("slug", "").strip().lower()
        icon = request.form.get("icon", "•").strip()[:20] or "•"
        if not name or len(name) > 100 or not slug or len(slug) > 40 or not slug.replace("-", "").isalnum():
            flash("Indique un nom et un identifiant de catégorie valides.", "error")
        elif ServiceCategory.query.filter_by(slug=slug).first():
            flash("Cette catégorie existe déjà.", "error")
        else:
            db.session.add(ServiceCategory(slug=slug, name=name, icon=icon))
            db.session.commit()
            flash("Catégorie ajoutée.", "success")
            return redirect(url_for("admin_settings"))
    categories = ServiceCategory.query.order_by(ServiceCategory.name).all()
    return render_template("admin_settings.html", categories=categories)


@app.route("/admin/parametres/categories/<int:category_id>", methods=["POST"])
@login_required
def admin_toggle_category(category_id):
    require_admin()
    category = db.session.get(ServiceCategory, category_id)
    if category is None:
        abort(404)
    category.enabled = not category.enabled
    db.session.commit()
    flash("Visibilité de la catégorie mise à jour.", "success")
    return redirect(url_for("admin_settings"))


@app.route("/admin/avis")
@login_required
def admin_reviews():
    require_admin()
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    return render_template("admin_reviews.html", reviews=reviews)


@app.route("/admin/avis/<int:review_id>/visibilite", methods=["POST"])
@login_required
def admin_toggle_review(review_id):
    require_admin()
    review = db.session.get(Review, review_id)
    if review is None:
        abort(404)
    review.visible = not review.visible
    db.session.commit()
    flash("Visibilité de l’avis mise à jour.", "success")
    return redirect(url_for("admin_reviews"))


@app.route("/admin/verifications/<int:verification_id>/document")
@login_required
def admin_identity_document(verification_id):
    if not app.config["IDENTITY_VERIFICATION_ENABLED"]:
        abort(404)
    require_admin()
    verification = db.session.get(IdentityVerification, verification_id)
    if verification is None or not verification.document_storage_name:
        abort(404)
    private_path = app.config["PRIVATE_IDENTITY_DIR"]
    response = send_from_directory(
        private_path,
        verification.document_storage_name,
        as_attachment=True,
        download_name=verification.document_filename or "document-identite",
        mimetype=verification.document_mime,
    )
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/admin/verifications")
@login_required
def admin_verifications():
    if not app.config["IDENTITY_VERIFICATION_ENABLED"]:
        abort(404)
    require_admin()
    profiles = WorkerProfile.query.filter(
        WorkerProfile.verification_status.in_(("pending", "verified", "rejected"))
    ).order_by(WorkerProfile.id.desc()).all()
    identity_requests = IdentityVerification.query.order_by(
        IdentityVerification.created_at.desc()
    ).all()
    return render_template(
        "admin_verifications.html",
        profiles=profiles,
        identity_requests=identity_requests,
    )


@app.route("/admin/verification-identite/<int:verification_id>/<action>", methods=["POST"])
@login_required
def update_identity_verification(verification_id, action):
    if not app.config["IDENTITY_VERIFICATION_ENABLED"]:
        abort(404)
    require_admin()
    verification = db.session.get(IdentityVerification, verification_id)
    if verification is None:
        abort(404)
    if action not in ("approve", "reject"):
        abort(400)
    if verification.status != "pending":
        abort(400, description="Cette demande d’identité a déjà été traitée.")

    rejection_reason = request.form.get("rejection_reason", "").strip()
    if action == "reject":
        if not rejection_reason:
            flash("Indique un motif de refus obligatoire.", "error")
            return redirect(url_for("admin_verifications"))
        if len(rejection_reason) > 500:
            flash("Le motif de refus ne doit pas dépasser 500 caractères.", "error")
            return redirect(url_for("admin_verifications"))

    verification.status = "verified" if action == "approve" else "rejected"
    verification.rejection_reason = rejection_reason if action == "reject" else None
    verification.worker.identity_status = verification.status
    add_notification(
        verification.worker.user_id,
        "important",
        "Vérification d’identité " + ("acceptée" if action == "approve" else "refusée"),
        (
            "Ton identité a été vérifiée par un administrateur autorisé."
            if action == "approve"
            else f"Motif du refus : {rejection_reason}"
        ),
        url_for("worker_verification"),
    )
    db.session.commit()
    flash("Statut de vérification d’identité mis à jour.", "success")
    return redirect(url_for("admin_verifications"))


@app.route("/admin/signalements")
@login_required
def admin_reports():
    if current_user.role != "admin":
        abort(403)
    reports = ProfileReport.query.order_by(
        ProfileReport.status.asc(), ProfileReport.created_at.desc()
    ).all()
    verification_profiles = WorkerProfile.query.filter(
        WorkerProfile.verification_status.in_(("pending", "verified", "rejected"))
    ).join(User).order_by(User.name.asc()).all()
    return render_template(
        "admin_reports.html",
        reports=reports,
        verification_profiles=verification_profiles,
    )


@app.route("/admin/signalements/<int:report_id>", methods=["POST"])
@login_required
def resolve_report(report_id):
    if current_user.role != "admin":
        abort(403)
    report = db.session.get(ProfileReport, report_id)
    if report is None:
        abort(404)
    action = request.form.get("action")
    if action == "hide":
        report.worker.visible = False
        report.status = "resolved"
    elif action == "dismiss":
        report.status = "dismissed"
    elif action == "restore":
        report.worker.visible = True
        report.status = "resolved"
    else:
        abort(400)
    db.session.commit()
    flash("Signalement traité.", "success")
    return redirect(url_for("admin_reports"))


@app.cli.command("create-admin")
@click.argument("email")
def create_admin(email):
    """Create an administrator account interactively."""
    email = email.strip().lower()
    if len(email) > 255 or "@" not in email or "." not in email.split("@")[-1]:
        raise click.ClickException("Indique une adresse e-mail valide.")
    user = User.query.filter_by(email=email).first()
    if user:
        raise click.ClickException("Un compte existe déjà avec cette adresse e-mail.")
    password = click.prompt("Mot de passe administrateur", hide_input=True, confirmation_prompt=True)
    if len(password) < 12:
        raise click.ClickException("Le mot de passe doit contenir au moins 12 caractères.")
    db.session.add(User(
        email=email,
        name="Administrateur Proxa",
        role="admin",
        password_hash=generate_password_hash(password),
    ))
    db.session.commit()
    click.echo("Compte administrateur créé.")


if __name__ == "__main__":
    app.run(debug=True)