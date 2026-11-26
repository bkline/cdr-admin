#!/usr/bin/env python

"""Create a new session for an authenticated user.
"""

from functools import cached_property
from cdrcgi import Controller
from cdrapi.users import Session


class Control(Controller):
    """Encapsulates processing logic for the form and its handler."""

    SUBTITLE = "CDR Login"
    LOGNAME = "login"
    LOGIN = "Login"
    LOGLEVEL = "INFO"

    def build_tables(self):
        """Handle the login form

        We don't really have any tables to show. We'll redirect to the
        admin landing page on success, and just re-draw the form (with
        a warning alert) on failure.
        """

        with open("/tmp/cdr.log", "a", encoding="utf-8") as file:
            file.write("top of build_tables()\n")
        self.logger.info("top of build_tables()")
        # Make sure we have values for both fields.
        if not self.username or not self.password:
            self.logger.warning("username=%s password=%s", self.username,
                                self.password)
            message = "Both username and password are required fields."
            self.alerts.append({"message": message, "type": "error"})
            return self.show_form()

        # Try creating a new session.
        try:
            opts = {"password": self.password, "tier": str(self.session.tier)}
            session = Session.create_session(self.username, **opts)
        except Exception as e:
            with open("/tmp/cdr.err", "a", encoding="utf-8") as file:
                file.write(f"create_session(): {e}\n")
            self.logger.warning("create_session(): %s", e)
            message = "Invalid credentials"
            self.alerts.append({"message": message, "type": "error"})
            return self.show_form()

        # Redirect to the CDR admin landing page.
        self.logger.info("redirecting to admin page")
        self.redirect("Admin.py", session=str(session))

    def populate_form(self, page):
        """Add user editing links and custom formatting to the page."""

        with open("/tmp/cdr.log", "a", encoding="utf-8") as file:
            file.write("top of populate_form()\n")
        page.is_login_page = True
        if self.session and str(self.session).lower() != "guest":
            opts = {
                "session": str(self.session),
                "warning": "You are already logged into the CDR.",
            }
            self.redirect("Admin.py", **opts)  # Won't return.
        fieldset = page.fieldset("Account Credentials")
        fieldset.append(page.text_field("username"))
        fieldset.append(page.password_field("password"))
        page.form.append(fieldset)

    @cached_property
    def password(self):
        """Plain-text password for the CDR login account."""
        return (self.fields.getvalue("password") or "").strip()

    @cached_property
    def username(self):
        """Name for the CDR login account."""
        return (self.fields.getvalue("username") or "").strip()

    @property
    def buttons(self):
        """Override to specify custom button for this page."""
        return [self.LOGIN]

    @cached_property
    def same_window(self):
        """Don't multiply browser tabs recursively."""
        return [self.LOGIN]


if __name__ == "__main__":
    """Don't execute the script if loaded as a module."""
    Control().run()
