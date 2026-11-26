#!/usr/bin/env python

# ----------------------------------------------------------------------
# Sends back Excel workbook report to client.
# ----------------------------------------------------------------------
from cdr import BASEDIR
from cdrcgi import Controller, FieldStorage
from sys import stdout

fields = FieldStorage()
name = fields and fields.getvalue("name") or Controller.bail("Missing name")
try:
    with open(f"{BASEDIR}/reports/{name}", "rb") as fp:
        book = fp.read()
except Exception:
    Controller.bail(f"Report {name} not found")

stdout.buffer.write(f"""\
Content-type: application/vnd.ms-excel
Content-disposition: attachment;filename={name}
X-Content-Type-Options: nosniff

""".encode("utf-8"))
stdout.buffer.write(book)
