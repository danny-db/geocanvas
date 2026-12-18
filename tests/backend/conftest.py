"""Unit tests run without a workspace: give the settings the values a deployment would set."""
import os

os.environ.setdefault("GEOCANVAS_WRITE_SCHEMA", "danny_catalog.geocanvas")
os.environ.setdefault("DATABRICKS_WAREHOUSE_ID", "unit-test-warehouse")
