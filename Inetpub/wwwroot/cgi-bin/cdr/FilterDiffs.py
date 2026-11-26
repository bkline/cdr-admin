#!/usr/bin/env python

"""Compare filters between the current tier and the production tier.
"""

from sys import stdout
from difflib import unified_diff
from functools import cached_property
from lxml import etree
import json
import cdr
from cdrapi import db
from cdrapi.settings import Tier
from cdrcgi import Controller, FieldStorage


class Control:
    """Wrap the processing in a single namespace."""

    CACHED_PROD_FILTERS = f"{cdr.BASEDIR}/Filters/prod-filters.json"

    def run(self):
        """Run the report (top-level entry point)."""

        if cdr.isProdHost():
            Controller.bail("Can't compare the production server to itself")
        lines = []
        for name in sorted(self.filter_names, key=str.lower):
            if name not in self.local_filters:
                lines += self.only_on(name, "PROD")
            elif name not in self.prod_filters:
                lines += self.only_on(name, self.tier.name)
            else:
                lines += self.compare(name)
        if not lines:
            lines = [f"Filters on {self.tier.name} and PROD are identical"]
        lines = "\n".join(lines) + "\n"
        stdout.buffer.write(b"Content-type: text/plain; charset=utf-8\n")
        stdout.buffer.write(b"X-Content-Type-Options: nosniff\n\n")
        stdout.buffer.write(lines.encode("utf-8"))

    def compare(self, name):
        """Run a diff between the local and production copies of a filter."""

        prod = self.normalize(self.prod_filters[name])
        local = self.normalize(self.local_filters[name])
        opts = dict(lineterm="")
        lines = list(unified_diff(prod, local, "PROD", self.tier.name, **opts))
        if lines:
            return self.filter_banner(name) + lines
        return []

    def filter_banner(self, filter_name):
        """Put the filter name at the top of a message or diff report"""
        return ["=" * len(filter_name), filter_name, "=" * len(filter_name)]

    def only_on(self, filter_name, tier_name):
        """Create a message to show a filter missing from one or the other."""
        return self.filter_banner(filter_name) + [f"Only on {tier_name}", ""]

    @cached_property
    def logger(self):
        return cdr.Logging.get_logger("FilterDiffs")

    @cached_property
    def filter_names(self):
        """Names of all filters, including those on one tier only."""
        return set(self.local_filters) | set(self.prod_filters)

    @cached_property
    def tier(self):
        """Name of the local tier."""
        return Tier()

    @cached_property
    def fields(self):
        """CGI parameters."""
        return FieldStorage()

    @cached_property
    def local_filters(self):
        """Dictionary of local filters, indexed by title."""

        filters = {}
        query = db.Query("document d", "d.title", "d.xml")
        query.join("doc_type t", "t.id = d.doc_type")
        query.where("t.name = 'Filter'")
        for title, xml in query.execute().fetchall():
            filters[title] = xml
        return filters

    @cached_property
    def prod_filters(self):
        """Dictionary of PROD filters, indexed by title.

        We currently have only a single tier, so we mock PROD.
        """

        try:
            with open(self.CACHED_PROD_FILTERS) as fp:
                return json.load(fp)
        except Exception as e:
            Controller.bail(f"Failure loading from cache: {e}")

    @staticmethod
    def normalize(xml):
        """Eliminate irrelevant differeneces."""
        node = etree.fromstring(xml.encode("utf-8"))
        xml = etree.tostring(node, encoding="utf-8").decode("utf-8")
        return (xml.strip().replace("\r", "") + "\n").splitlines()


Control().run()
