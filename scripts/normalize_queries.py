"""Normalization of the FeDivers queries (scripts/generate_queries.py): SERVICE SILENT -> SERVICE, so that failures
of remote invocations surface as errors instead of silently producing empty solutions."""
import re

SILENT = re.compile(r"\bSERVICE\s+SILENT\b", re.IGNORECASE)


def normalize(text):
    return SILENT.sub("SERVICE", text)
