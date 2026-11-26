#!/usr/bin/env python

"""Collect settings from this tier as JSON (OCECDR-4101).
"""

from functools import cached_property
from hashlib import md5
from importlib.metadata import packages_distributions, version
from json import dumps
from os import environ, walk, uname as os_uname
from pathlib import Path
from platform import freedesktop_os_release
from sys import version as sys_version
from lxml import etree
from cdr import run_command
from cdrcgi import Controller
import pyodbc

class Control(Controller):
    """Web page creator."""

    TITLE = SUBTITLE = "Tier Settings"
    LOGNAME = "tier-settings"

    def populate_form(self, page):
        """Explain the report.

        Required positional argument:
          page - instance of the cdrcgi.HTMLPage class
        """

        fieldset = page.fieldset("Instructions")
        fieldset.append(page.B.P(
            "Click Submit to generate a JSON representation of the "
            f"settings for this tier ({self.session.tier}). "
            "This information includes:"
        ))
        fieldset.append(
            page.B.UL(
                page.B.LI("Operating system version identification"),
                page.B.LI("Environment variable values"),
                page.B.LI("Executable search path locations"),
                page.B.LI("Database settings"),
                page.B.LI("Python interpreter and module versions"),
                page.B.LI("Web server configuration settings"),
                page.B.LI("Checksums for relevant file system content"),
                page.B.LI("CDR document types and valid value enumerations")
            )
        )
        page.form.append(fieldset)

    def run(self):
        """Customized routing."""

        if not self.session.can_do("GET SYS CONFIG"):
            message = "User not authorized for viewing system settings."
            print(f"Status: 403\n\n{message}")
        elif self.fields.getvalue("prompt"):
            self.show_form()
        else:
            settings = Settings(self)
            self.send_page(settings.json, mime_type="application/json")


class Settings:
    """Collection of CDR server environment settings."""

    WEBCONFIG_ROOT = "Inetpub/wwwroot/web.config"
    WEBCONFIG_SECURE = "Inetpub/wwwroot/cgi-bin/secure/web.config"
    WEBCONFIG_API = "cdr/api/web.config"
    WEBCONFIG = dict(
        root=WEBCONFIG_ROOT,
        secure=WEBCONFIG_SECURE,
        api=WEBCONFIG_API,
    )
    REPOS = "/home/bkline/repos/cdr"
    BASEDIR = environ.get("CDR_BASEDIR", "/usr/local/cdr")
    DIRECTORIES = (
        f"{REPOS}/lib",
        f"{BASEDIR}/Bin",
        f"{BASEDIR}/Build",
        f"{BASEDIR}/ClientFiles",
        f"{BASEDIR}/Licensee",
        f"{BASEDIR}/Mailers",
        f"{BASEDIR}/Publishing",
        f"{REPOS}/admin/Inetpub/wwwroot",
    )

    def __init__(self, control):
        """Remember the caller's control object.

        Required positional argument:
          session - access to the database and the environment
        """

        self.control = control

    @cached_property
    def basedir(self):
        """Top-level directory for CDR files."""
        return Path(self.tier.basedir)

    @cached_property
    def conn(self):
        """Access to the database."""
        return self.control.conn

    @cached_property
    def cursor(self):
        """Used for database queries."""
        return self.control.cursor

    @cached_property
    def doctypes(self):
        """Information about CDR document types."""

        doctypes = {}
        path = self.basedir / "ClientFiles" / "CdrDocTypes.xml"
        root = etree.parse(str(path)).getroot()
        for node in root.findall("CdrGetDocTypeResp"):
            key = node.get("Type")
            doctypes[key] = {}
            for child in node:
                if child.tag == "EnumSet":
                    values = [vv.text for vv in child.findall("ValidValue")]
                    doctypes[key][child.get("Node")] = sorted(values)
                elif child.tag == "LinkingElements":
                    elems = [e.text for e in child.findall("LinkingElements")]
                    doctypes[key]["linking-elements"] = sorted(elems)
        return doctypes

    @cached_property
    def files(self):
        """Information about the CDR files."""

        files = {}
        for location in self.DIRECTORIES:
            for dirpath, _, filenames in walk(location):
                if "__pycache__" not in dirpath:
                    directory = Path(dirpath)
                    node = files
                    for name in directory.parts[1:]:
                        if name not in node:
                            node[name] = {}
                        node = node[name]
                    for name in filenames:
                        path = directory / name
                        try:
                            filehash = md5(path.read_bytes())
                            node[name] = filehash.hexdigest().lower()
                        except Exception:
                            self.control.logger.exception(path)
                            node[name] = "unreadable"
        return files

    @cached_property
    def web_settings(self):
        """Web server settings."""

        class Config:
            """Extract web server values to a dictionary."""

            def __init__(self, path):
                """Remember the location of the configuration file.

                Required positional argument:
                  path - instance of the pathlib.Path class
                """
                self.path = path

            @cached_property
            def build(self):
                """Get the nginx build information."""
                return run_command("nginx -V").stdout.strip()

            def sites(self):
                """Get site configuration inforatmion for cdr and cdrapi."""

                payload = crossplane.parse("/etc/nginx/nginx.conf")
                sites = {}
                for config in payload["config"]:
                    if config["file"].endswith("/cdr"):
                        sites["cdr"] = config["config"]
                    elif config["file"].endswith("cdrapi"):
                        sites["cdrapi"] = config["config"]
                return sites

        config = Config("")
        return {
            "build": config.build,
            "sites": config.sites,
        }

    @cached_property
    def json(self):
        """Serialize the collected settings."""

        opts = dict(indent=2, default=str)
        return dumps(self.all_settings, **opts)

    @cached_property
    def db_settings(self):
        """Information about the SQL Server database."""

        self.cursor.execute("SHOW ALL")
        values = []
        settings = {"values": values}
        for name, value, description in self.cursor.fetchall():
            values.append({
                "name": name,
                "value": value,
                "description": description,
            })
        info = [
            "SQL_DBMS_NAME", "SQL_DBMS_VER", "SQL_SERVER_NAME",
            "SQL_DATABASE_NAME", "SQL_USER_NAME", "SQL_DRIVER_NAME",
            "SQL_DRIVER_VER", "SQL_DRIVER_ODBC_VER",
            "SQL_IDENTIFIER_QUOTE_CHAR", "SQL_MAX_IDENTIFIER_LEN",
            "SQL_MAX_TABLE_NAME_LEN", "SQL_MAX_COLUMN_NAME_LEN",
            "SQL_MAX_COLUMNS_IN_TABLE", "SQL_CATALOG_TERM", "SQL_SCHEMA_TERM",
            "SQL_TABLE_TERM", "SQL_SEARCH_PATTERN_ESCAPE", "SQL_TXN_CAPABLE",
        ]
        for name in info:
            const = getattr(pyodbc, name, None)
            if const is None:
                continue
            try:
                settings[name] = self.conn.getinfo(const)
            except pyodbc.Error as e:
                settings[name] = f"<not supported: {e.args[0]}>"
        return settings

    @cached_property
    def org(self):
        """CBIIT or (obsolete) OCE."""

        path = Path(self.tier.etc) / "cdrenv.rc"
        try:
            return path.read_text(encoding="ascii").strip()
        except Exception:
            self.logger.exception("Failure loading organization")
            return "CBIIT"

    @cached_property
    def python_settings(self):
        """Information about the server's Python environment."""

        distributions = packages_distributions()
        settings = dict(python=sys_version)
        for name in distributions:
            for package in distributions[name]:
                settings[package] = version(package)
        return settings

    @cached_property
    def session(self):
        """Provides access to the environment."""
        return self.control.session

    @cached_property
    def tier(self):
        """Information about the tier on which we're running."""
        return self.session.tier

    @cached_property
    def all_settings(self):
        """Collect all the settings into one dictionary."""

        uname = os_uname()
        parts = uname.release.split(".")
        major = int(parts[0]) if parts and parts[0].isdigit() else ""
        minor = ""
        if len(parts) > 1:
            minor = int("".join(c for c in parts[1] if c.isdigit()) or 0)
        os_settings = {
            "PLATFORM": uname.sysname,
            "RELEASE": uname.release,
            "BUILD": uname.version,
            "MACHINE": uname.machine,
            "MAJOR": major,
            "MINOR": minor,
        }
        distro_settings = freedesktop_os_release()
        settings = {"os": os_settings, "distro": distro_settings}
        settings["environ"] = dict(environ)
        path = [p for p in environ.get("PATH").split(":") if p]
        settings["search_path"] = path
        settings["db"] = self.db_settings
        settings["python"] = self.python_settings
        settings["web"] = self.web_settings
        settings["files"] = self.files
        settings["doctypes"] = self.doctypes
        return settings


if __name__ == "__main__":
    Control().run()
