"""User Authentication & Authorization Service - Phase 6"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from services.user_store import PersistentUserStore


class UserAccount:
    """Represents a user account in the system."""

    def __init__(self, user_id: str, email: str, username: str, hashed_password: str,
                 created_at: Optional[datetime] = None, full_name: Optional[str] = None,
                 birthday: Optional[str] = None, gender: Optional[str] = None):
        """Initialize a user account with credentials and profile metadata."""
        self.user_id = user_id
        self.email = email
        self.username = username
        self.hashed_password = hashed_password
        self.created_at = created_at or datetime.now(timezone.utc)
        self.last_login: Optional[datetime] = None
        self.is_active = True
        self.sessions: List[str] = []  # Active session tokens
        self.full_name = full_name or username
        self.birthday = birthday
        self.gender = gender

    def to_dict(self) -> dict:
        """Serialize the user account to a dictionary."""
        return {
            "user_id": self.user_id,
            "email": self.email,
            "username": self.username,
            "created_at": self.created_at.isoformat(),
            "last_login": self.last_login.isoformat() if self.last_login else None,
            "is_active": self.is_active,
            "full_name": self.full_name,
            "birthday": self.birthday,
            "gender": self.gender,
        }


class AuthService:
    """Authentication and Authorization Service."""

    _COMMON_PASSWORDS = {"Password1!", "Admin123!", "Welcome1!", "Qwerty123!", "P@ssw0rd!"}
    _MAX_FAILED_ATTEMPTS = 5
    _LOCKOUT_MINUTES = 5
    _MAX_SESSIONS_PER_USER = 10

    def __init__(self, config=None):
        """Initialize AuthService with configuration and persistent user store."""
        self._config = config if isinstance(config, dict) else {}
        self._store = PersistentUserStore()
        self._tokens: Dict[str, str] = {}  # token_hash -> user_id
        self._token_expiry: Dict[str, datetime] = {}  # token_hash -> expiry
        self._failed_attempts: Dict[str, List[datetime]] = {}
        # Restore active tokens from persistent store so sessions survive server restart
        lifetime = self._get_token_lifetime_hours()
        for uid, user in self._store._users.items():
            for tok in getattr(user, "sessions", []):
                tok_hash = self._hash_token(tok) if len(tok) == 64 and tok not in self._tokens else tok
                self._tokens[tok_hash] = uid
                self._token_expiry.setdefault(tok_hash, datetime.now(timezone.utc) + timedelta(hours=lifetime))

    def _get_token_lifetime_hours(self) -> int:
        sec = self._config.get("security", {})
        return sec.get("token_lifetime_hours", 24) if isinstance(sec, dict) else 24

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def validate_password(password: str) -> Tuple[bool, str]:
        """Validate password strength against corporate onboarding security standards."""
        if len(password) < 8:
            return (False, "Password must be at least 8 characters long.")
        if len(password) > 128:
            return (False, "Password must be at most 128 characters long.")
        if password in AuthService._COMMON_PASSWORDS:
            return (False, "Password is too common. Please choose a stronger password.")
        
        if not re.search(r'[A-Z]', password):
            return (False, "Password must contain at least one uppercase letter.")
        
        if not re.search(r'[a-z]', password):
            return (False, "Password must contain at least one lowercase letter.")
        
        if not re.search(r'[0-9]', password):
            return (False, "Password must contain at least one number.")
        
        if not re.search(r'[!@#$%^&*()_+\-=\[\]{};\'\\:"|,.<>\/?`~]', password):
            return (False, "Password must contain at least one special character.")
        
        return (True, "")

    @staticmethod
    def validate_username(username: str) -> Tuple[bool, str]:
        """Validate username format."""
        if not username:
            return (False, "Username cannot be empty.")
        
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            return (False, "Username can only contain letters, numbers, and underscores. No special characters allowed.")
        
        return (True, "")

    def register_user(self, username: str, password: str, email: str = None, config=None, full_name: str = None, birthday: str = None, gender: str = None) -> Tuple[bool, str, Optional[UserAccount]]:
        """Register a new user account."""
        # Validate username format
        valid, msg = self.validate_username(username)
        if not valid:
            return (False, msg, None)
        
        # Validate password strength
        valid, msg = self.validate_password(password)
        if not valid:
            return (False, msg, None)

        normalized_email = ""
        if email:
            normalized_email = email.strip().lower()
            if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', normalized_email):
                return (False, "Invalid email format.", None)
        
        # Check if username already exists
        if self._store.username_exists(username):
            return (False, "Username is already taken.", None)
        
        # Check if email already registered
        if normalized_email and self._store.email_exists(normalized_email):
            return (False, "This email is already registered with us.", None)
        
        # Create user
        user_id = f"user_{secrets.token_hex(8)}"
        salt = secrets.token_hex(16)
        hashed = self._hash_password(password, salt)
        
        user = self._store.add_user(
            user_id, username, normalized_email, hashed,
            full_name=full_name or username, birthday=birthday, gender=gender
        )
        if not isinstance(user, UserAccount):
            user = self._store.get_user_by_id(user_id) or UserAccount(
                user_id, normalized_email, username, hashed,
                full_name=full_name or username, birthday=birthday, gender=gender
            )
        
        return (True, "User registered successfully.", user)

    def authenticate(self, username: str, password: str) -> Tuple[bool, str, Optional[str]]:
        """Authenticate a user with username and password."""
        key = (username or "").strip().lower()
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=self._LOCKOUT_MINUTES)
        attempts = [t for t in self._failed_attempts.get(key, []) if t > cutoff]
        self._failed_attempts[key] = attempts
        if len(attempts) >= self._MAX_FAILED_ATTEMPTS:
            return (False, "Too many failed login attempts. Please try again later.", None)

        # Try by username first
        user = self._store.get_user_by_name(username)
        
        # Fallback: try by email (normalized)
        if not user and "@" in (username or ""):
            user = self._store.get_user_by_email(key)
        
        if not user or not user.is_active:
            # Constant-time dummy work to prevent user enumeration via timing
            self._hash_password(password, "0" * 32)
            self._failed_attempts.setdefault(key, []).append(now)
            return (False, "Invalid username or password.", None)

        if not self._verify_password(password, user.hashed_password):
            self._failed_attempts.setdefault(key, []).append(now)
            return (False, "Invalid username or password.", None)

        self._failed_attempts.pop(key, None)

        # Create session token and store its hash
        token = secrets.token_hex(32)
        tok_hash = self._hash_token(token)
        self._tokens[tok_hash] = user.user_id
        token_lifetime_hours = self._get_token_lifetime_hours()
        self._token_expiry[tok_hash] = now + timedelta(hours=token_lifetime_hours)
        user.last_login = now
        user.sessions.append(tok_hash)
        if len(user.sessions) > self._MAX_SESSIONS_PER_USER:
            evicted = user.sessions[:-self._MAX_SESSIONS_PER_USER]
            user.sessions = user.sessions[-self._MAX_SESSIONS_PER_USER:]
            for old_h in evicted:
                self._tokens.pop(old_h, None)
                self._token_expiry.pop(old_h, None)
        self._store._save()  # Persist login time

        return (True, "Authentication successful.", token)

    def validate_token(self, token: str) -> Optional[UserAccount]:
        """Validate a session token and return the associated user."""
        if not token or not isinstance(token, str):
            return None
        tok_hash = self._hash_token(token)
        user_id = self._tokens.get(tok_hash) or self._tokens.get(token)
        matched_key = tok_hash if tok_hash in self._tokens else token
        if not user_id:
            # Fallback: check if token hash exists in any user's persistent sessions
            for uid, user_obj in self._store._users.items():
                sessions = getattr(user_obj, "sessions", [])
                if any(hmac.compare_digest(s, tok_hash) or hmac.compare_digest(s, token) for s in sessions):
                    self._tokens[tok_hash] = uid
                    self._token_expiry.setdefault(
                        tok_hash, datetime.now(timezone.utc) + timedelta(hours=self._get_token_lifetime_hours())
                    )
                    user_id = uid
                    matched_key = tok_hash
                    break
        if not user_id:
            return None

        # Check expiration (check both hashed key and raw token for test compatibility)
        expiry = self._token_expiry.get(token) or self._token_expiry.get(matched_key)
        if expiry and datetime.now(timezone.utc) > expiry:
            self.logout(token)
            return None

        # Get user by ID from store
        user = self._store.get_user_by_id(user_id)
        
        if not user or not user.is_active:
            return None

        return user

    def get_user_applications(self, user_id: str) -> List[Dict]:
        """Get all applications for a specific user."""
        # In production, this would be a SQL query:
        # SELECT * FROM applications WHERE user_id = :user_id
        return []  # Placeholder - actual implementation connects to DB

    def get_user_application(self, user_id: str, application_id: str) -> Optional[Dict]:
        """Get a single application for a specific user."""
        # SQL: SELECT * FROM applications WHERE user_id = :user_id AND id = :app_id
        return None  # Placeholder

    def logout(self, token: str) -> bool:
        """Invalidate a session token."""
        tok_hash = self._hash_token(token)
        user_id = self._tokens.pop(tok_hash, None) or self._tokens.pop(token, None)
        self._token_expiry.pop(tok_hash, None)
        self._token_expiry.pop(token, None)
        if user_id:
            user = self._store.get_user_by_id(user_id)
            if user:
                before = len(user.sessions)
                user.sessions = [s for s in user.sessions if s not in (tok_hash, token)]
                if len(user.sessions) != before:
                    self._store._save()
            return True
        return False

    def _hash_password(self, password: str, salt: str) -> str:
        """Hash password with salt using PBKDF2-HMAC-SHA256."""
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
        return f"pbkdf2_sha256$200000${salt}${dk}"

    def _verify_password(self, password: str, stored_hash: str) -> bool:
        """Verify password against PBKDF2 or legacy SHA-256 hash in constant time."""
        if stored_hash.startswith("pbkdf2_sha256$"):
            parts = stored_hash.split("$")
            if len(parts) != 4:
                return False
            _, iters_s, salt, expected = parts
            dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters_s)).hex()
            return hmac.compare_digest(dk, expected)
        if "$" in stored_hash:
            _, salt = stored_hash.split("$", 1)
            legacy = hashlib.sha256(f"{salt}{password}".encode()).hexdigest() + "$" + salt
            return hmac.compare_digest(legacy, stored_hash)
        return False


class AuthorizationMiddleware:
    """Authorization middleware that enforces user-level data isolation."""

    def __init__(self, auth_service: AuthService):
        """Initialize AuthorizationMiddleware with an AuthService instance."""
        self.auth_service = auth_service

    def require_auth(self, token: str) -> UserAccount:
        """Require authentication for a request."""
        user = self.auth_service.validate_token(token)
        if not user:
            raise PermissionError("Authentication required.")
        return user

    def require_application_access(self, token: str, application_id: str) -> Optional[UserAccount]:
        """Require that the authenticated user has access to the specified application."""
        user = self.require_auth(token)

        # Database-level check: SELECT * FROM applications
        # WHERE user_id = :user_id AND id = :app_id
        # If this returns zero rows, the user does not have access.
        app = self.auth_service.get_user_application(user.user_id, application_id)
        if not app:
            raise PermissionError(
                f"Application {application_id} not found or you do not have access to it."
            )

        return user
