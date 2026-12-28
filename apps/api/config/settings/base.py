"""Base Django settings for moc-community."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-secret-key-change-in-prod")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,api,caddy").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.openid_connect",
    "core",
    "accounts",
    "sync_engine",
    "events",
]

SITE_ID = 1
AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "accounts.middleware.AccountCheckMiddleware",
    "core.offline_copies.OfflineCopyMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "community_db"),
        "USER": os.environ.get("POSTGRES_USER", "moc_community"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "moc_community_dev_pass"),
        "HOST": os.environ.get("POSTGRES_HOST", "postgres"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        # The home server's PostgreSQL accepts this site only over SSL (spec 008); dev: "prefer".
        "OPTIONS": {"sslmode": os.environ.get("POSTGRES_SSLMODE", "prefer")},
    }
}

REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
REDIS_PORT = os.environ.get("REDIS_PORT", "6379")
REDIS_CACHE_DB = os.environ.get("REDIS_CACHE_DB", "2")
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD", "")
REDIS_AUTH = f":{REDIS_PASSWORD}@" if REDIS_PASSWORD else ""

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"redis://{REDIS_AUTH}{REDIS_HOST}:{REDIS_PORT}/{REDIS_CACHE_DB}",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SOCKET_CONNECT_TIMEOUT": 2,
            "SOCKET_TIMEOUT": 2,
        },
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
# Event dates are local dates: "today" for events is taken in this zone (spec 015).
COMMUNITY_TIME_ZONE = os.environ.get("COMMUNITY_TIME_ZONE", "Asia/Kolkata")

# Spec 010: country code added to phones typed without one (member form and import).
COMMUNITY_PHONE_COUNTRY_CODE = os.environ.get("COMMUNITY_PHONE_COUNTRY_CODE", "91").strip() or "91"

# Free phone alerts (Web Push, spec 019). Empty keys turn alerts off; the keys live only in the
# server's env file. WEBPUSH_INLINE sends in the request thread (tests) instead of a background one.
WEBPUSH_VAPID_PUBLIC_KEY = os.environ.get("WEBPUSH_VAPID_PUBLIC_KEY", "").strip()
WEBPUSH_VAPID_PRIVATE_KEY = os.environ.get("WEBPUSH_VAPID_PRIVATE_KEY", "").strip()
WEBPUSH_VAPID_SUBJECT = os.environ.get("WEBPUSH_VAPID_SUBJECT", "").strip()
WEBPUSH_INLINE = False
# Where the browsers let their alerts be sent. Nothing else gets a message from this server. From
# github.com/pushpad/known-push-services; a dot in front stands for all names below it.
WEBPUSH_SERVICES = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "jmt17.google.com",
    "updates.push.services.mozilla.com",
    ".notify.windows.com",
    ".push.apple.com",
)
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Email (Mailpit in dev, Brevo SMTP in prod)
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "mailpit")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "false").lower() == "true"
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL", "no-reply@community.malayonlineclasses.in"
)

# django-allauth as an OpenID Connect client of the main site (spec 007, constitution 2.0.0): one
# shared Malay Online Classes account. Google and the email code live on malayonlineclasses.in;
# this site never handles a Google key, a password or a code.
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
# Nobody gets an account except by a sign-in through the main site, which has checked the email.
SOCIALACCOUNT_ONLY = True
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_ADAPTER = "accounts.adapters.CommunityAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_STORE_TOKENS = (
    True  # the refresh token drives the 24-hour account check (research R5)
)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False  # a returning member is found by the account number only
SOCIALACCOUNT_ADAPTER = "accounts.adapters.CommunitySocialAccountAdapter"
LOGIN_REDIRECT_URL = "/me"
LOGOUT_REDIRECT_URL = "/"

SITE_URL = os.environ.get("NEXT_PUBLIC_SITE_URL", "http://localhost:8090").rstrip("/")
MOC_OIDC_ISSUER = os.environ.get("MOC_OIDC_ISSUER", "https://malayonlineclasses.in").rstrip("/")
MOC_OIDC_CLIENT_ID = os.environ.get("MOC_OIDC_CLIENT_ID", "community")
MOC_OIDC_CLIENT_SECRET = os.environ.get("MOC_OIDC_CLIENT_SECRET", "")
MOC_OIDC_PROVIDER_ID = "moc"
MOC_ACCOUNT_CHECK_SECONDS = 24 * 60 * 60
MOC_ACCOUNT_RETRY_SECONDS = 15 * 60

SOCIALACCOUNT_PROVIDERS = {
    "openid_connect": {
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [
            {
                "provider_id": MOC_OIDC_PROVIDER_ID,
                "name": "Malay Online Classes",
                "client_id": MOC_OIDC_CLIENT_ID,
                "secret": MOC_OIDC_CLIENT_SECRET,
                "settings": {
                    "server_url": MOC_OIDC_ISSUER,
                    "token_auth_method": "client_secret_basic",
                },
            }
        ],
    }
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Spec 032 FR-020: a hall or a village shares one address, so these must fit a crowd.
        "intake_submit": "60/min",
        "intake_phone": "30/hour",  # Per phone number: one helper may enter many relatives.
        "intake_status": "60/min",
        "edit_suggestions": "20/hour",
        "feedback_post": "15/hour",
        "identity_claims": "15/hour",
        "claim_code": "15/hour",
        "talent_nominations": "10/hour",
        "news_send": "60/hour",  # Per person; a phone that was offline sends several at once.
        "news_photo": "300/hour",  # Per person: at most five for each story.
        "photo_add": "200/hour",  # Per person: at most 10 for each entry anyway.
        "photo_report": "30/hour",  # Also without signing in; each hides a photo.
        "picture": "60/hour",  # Per person: their own photo, or the logos of many teams.
        "control_people": "120/min",  # Per person: search as you type on match day.
        "team_people": "60/min",  # Per person: search as you type for one's own team.
        "control_call": "60/hour",  # Per person: each call shows one phone number to one phone.
        "volunteer": "60/hour",  # Per person: each tap on a task is one call.
        "push": "240/min",  # Phones tell which alerts they want, also without signing in.
        "files": "300/hour",  # Per person: each answer to a question reads the file again.
    },
    # Host proxy + Caddy (infra/docker/Caddyfile.prod); override with DJANGO_NUM_PROXIES in prod.
    "NUM_PROXIES": int(os.environ.get("DJANGO_NUM_PROXIES", "1")),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Community site API",
    "DESCRIPTION": "Community site REST API: events, games, results and members (moc-community)",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "DependencyStatusEnum": [("ok", "ok"), ("error", "error")],
        "FestivalStatusEnum": "events.models.Festival.Status",
        "RegistrationStatusEnum": "events.models.EventRegistration.Status",
        "RegistrationRequestTypeEnum": "events.models.RegistrationRequest.RequestType",
        "RegistrationRequestStatusEnum": "events.models.RegistrationRequest.Status",
        "IntakePartnerModeEnum": [
            ("NONE", "None"),
            ("NAMED", "I have a partner"),
            ("LOOKING", "Looking for a partner"),
        ],
        "EntryTypeEnum": "events.models.EventCategory.EntryType",
        "FileStatusEnum": "events.serializers_files.STATUSES",
        "FileQuestionKindEnum": "events.serializers_files.QUESTIONS",
        "PhotoDecisionEnum": [(d, d) for d in ("SHOW", "HIDE", "MOVE")],
        "PhotoStopKindEnum": [(k, k) for k in ("EVENT", "PROGRAMME", "ENTRY", "PERSON")],
        "PhotoFrontEnum": "events.models.EntryPhoto.Front",
        "CoverageKindEnum": "events.services.coverage.KINDS",
        "LinkPhotoKindEnum": [("NEWS", "Of a news post"), ("ENTRY", "Of an entry")],
        "CoverageOutcomeEnum": "events.services.coverage.OUTCOMES",
        "MatchStatusEnum": "events.models.Match.Status",
        "MatchSideEnum": "events.models.Match.Side",
        "BracketKindEnum": "events.models.BracketTemplate.Kind",
        "DrawStateEnum": "events.models.Draw.State",
        "VolunteerTaskEnum": "events.models.VolunteerRequest.Task",
        "VolunteerStatusEnum": "events.models.VolunteerRequest.Status",
        "NewsKindEnum": "events.models.NewsKind",
        "NewsStateEnum": "events.models.NewsPost.State",
        "NewsSubjectTypeEnum": "events.services.news.SUBJECTS",
        "NewsWordsEnum": "events.services.news_words.FIELDS",
        "NewsDecisionEnum": "events.services.news.DECISIONS",
        "NewsPinEnum": "events.services.news.PINS",
        "NewsResultEnum": "events.serializers_news.RESULTS",
        "RoleEnum": "accounts.models.RoleAssignment.Role",
        "EventAdminAreaEnum": "accounts.models.RoleAssignment.Area",
        "MyAlertKindEnum": "events.services.my_alerts.KINDS",
        "PersonRightEnum": "events.services.access.RIGHTS",
        "VolunteerControlEnum": "events.serializers_volunteers.CONTROLS",
        "ControlKindEnum": "events.models.ControlAction.Kind",
        "PerformanceEntryStatusEnum": "events.models.PerformanceEntry.Status",
        "CasualMatchStatusEnum": [
            ("IN_PROGRESS", "In Progress"),
            ("COMPLETED", "Completed"),
        ],
        "ActivityLiveStatusEnum": "events.models.ActivityModule.LiveStatus",
        "ScheduleTrackStateEnum": "events.models.ScheduleTrack.State",
        "ScheduleBlockStateEnum": "events.models.ScheduleBlock.State",
        "ScheduleBreakStateEnum": "events.models.ScheduleBreak.State",
        "FestivalRegistrationActionEnum": [
            ("open", "Open digitization"),
            ("close", "Close digitization"),
        ],
        "EditSuggestionStatusEnum": "events.models.RegistrationEditSuggestion.Status",
        "FeedbackTopicEnum": "events.models.EventFeedbackNote.Topic",
        "FeedbackStatusEnum": "events.models.EventFeedbackNote.Status",
        "IntakeStateEnum": [
            ("OPEN", "Open"),
            ("NOT_YET", "Not open yet"),
            ("LATE", "Late requests only"),
            ("CLOSED", "Closed"),
        ],
        "TeamModeEnum": [
            ("NONE", "Not a team game"),
            ("HAVE_TEAM", "I have a team"),
            ("FIND_TEAM", "Find me a team"),
        ],
        "ActivityKindEnum": "events.models.ActivityModule.Kind",
        "ClaimRelationEnum": "events.models.IdentityClaimRequest.Relation",
        "TalentNominationStatusEnum": "events.models.TalentNomination.Status",
        "CategoryFormatEnum": "events.models.EventCategory.Format",
        "DirectPodiumHeatStatusEnum": "events.models.DirectPodiumHeat.Status",
        "PaperworkDocTypeEnum": [
            ("all", "All"),
            ("brackets", "Brackets"),
            ("scorecards", "Scorecards"),
            ("heats", "Mass-Start Heats"),
            ("stage_queue", "Stage list"),
            ("innings", "Innings game sheets"),
            ("set_points", "Point-by-point set sheets"),
            ("team_sheets", "Team sheets"),
            ("schedule", "Day schedule"),
            ("winners", "Winners sheet"),
        ],
        "PaperworkScheduleKindEnum": [("MATCH", "Match"), ("SESSION", "Session")],
    },
}

API_VERSION = "1.0.0"
SERVICE_NAME = "moc-community-api"
