-- GeoCanvas demo data: four Victorian layers with a native GEOMETRY(4326) column named `geometry`, plus two small
-- tables the read_table examples use. Idempotent: every table is CREATE OR REPLACE.
--
-- Before you run it:
--   1. Load the four open datasets below into your workspace (any catalog and schema), then replace the
--      source.open_data.* names with your tables. The SELECTs list the columns they expect; map them if your
--      load names them differently.
--        - Victoria Road Crash Data: Department of Transport and Planning, DataVic (discover.data.vic.gov.au), CC BY 4.0
--        - SA2 boundaries: Australian Bureau of Statistics, ASGS Edition 3 (abs.gov.au), CC BY 4.0
--        - Vicmap Transport road network and Vicmap Admin localities: DataVic, CC BY 4.0
--   2. Replace main.geocanvas with the schema you deploy GeoCanvas with (the bundle's write_schema).
-- Then run:
--   GEOCANVAS_WAREHOUSE_ID=<id> .venv/bin/python scripts/sql.py -f setup/01_demo_data.sql

CREATE SCHEMA IF NOT EXISTS main.geocanvas
  COMMENT 'GeoCanvas demo: inputs, saved workflows and writer outputs';

CREATE OR REPLACE TABLE main.geocanvas.vic_road_crashes
  COMMENT 'Victorian road crashes 2012-2025 as WGS84 points. Source: Victoria Road Crash Data (DataVic, CC BY 4.0).'
AS SELECT
  ACCIDENT_NO AS accident_no,
  ACCIDENT_DATE AS accident_date,
  ACCIDENT_TYPE AS accident_type,
  DAY_OF_WEEK AS day_of_week,
  LIGHT_CONDITION AS light_condition,
  SEVERITY AS severity,
  SPEED_ZONE AS speed_zone,
  ROAD_NAME AS road_name,
  LGA_NAME AS lga_name,
  DTP_REGION AS dtp_region,
  TOTAL_PERSONS AS total_persons,
  FATALITY AS fatalities,
  SERIOUSINJURY AS serious_injuries,
  PEDESTRIAN AS pedestrians,
  BICYCLIST AS bicyclists,
  MOTORCYCLIST AS motorcyclists,
  ST_Point(LONGITUDE, LATITUDE, 4326) AS geometry
FROM source.open_data.victoria_road_crash_data
WHERE LATITUDE BETWEEN -39.5 AND -33.8 AND LONGITUDE BETWEEN 140.8 AND 150.2;

CREATE OR REPLACE TABLE main.geocanvas.vic_sa2
  COMMENT 'Victorian SA2 boundaries (ABS ASGS Edition 3, CC BY 4.0) in WGS84.'
AS SELECT sa2_code, sa2_name, sa4_name, area_km2, geom AS geometry
FROM source.open_data.abs_sa2_boundaries
WHERE state = 'Victoria';

CREATE OR REPLACE TABLE main.geocanvas.melbourne_roads
  COMMENT 'Inner Melbourne road centrelines (Vicmap Transport, DataVic, CC BY 4.0) in WGS84.'
AS SELECT ufi, ftype AS road_class, road_name, ST_GeomFromWKT(wkt, 4326) AS geometry
FROM source.open_data.vicmap_road_network
WHERE wkt IS NOT NULL;

CREATE OR REPLACE TABLE main.geocanvas.melbourne_localities
  COMMENT 'Melbourne localities (Vicmap Admin, DataVic, CC BY 4.0), simplified, in WGS84.'
AS SELECT locality, ST_GeomFromWKT(wkt, 4326) AS geometry
FROM source.open_data.vicmap_locality
WHERE wkt IS NOT NULL;

-- Two small tables for the read_table examples: the same localities as WKT text, and City of Melbourne crashes
-- with longitude and latitude columns, the way a raw CSV load arrives.
CREATE OR REPLACE TABLE main.geocanvas.melbourne_localities_wkt
  COMMENT 'Melbourne localities as WKT text, for the read_table WKT example. Derived from melbourne_localities.'
AS SELECT locality, ST_AsText(geometry) AS wkt FROM main.geocanvas.melbourne_localities;

CREATE OR REPLACE TABLE main.geocanvas.melbourne_crashes_lonlat
  COMMENT 'City of Melbourne crashes with longitude and latitude columns, for the read_table lon/lat example. Derived from vic_road_crashes.'
AS SELECT accident_no AS ACCIDENT_NO, severity AS SEVERITY, lga_name AS LGA_NAME, ST_X(geometry) AS LONGITUDE, ST_Y(geometry) AS LATITUDE
FROM main.geocanvas.vic_road_crashes WHERE lga_name = 'MELBOURNE';

-- Checks: row counts, geometry types and validity per table.
SELECT 'vic_road_crashes' AS layer, count(*) AS rows, min(ST_GeometryType(geometry)) AS type, sum(CASE WHEN ST_IsValid(geometry) THEN 0 ELSE 1 END) AS invalid FROM main.geocanvas.vic_road_crashes
UNION ALL SELECT 'vic_sa2', count(*), min(ST_GeometryType(geometry)), sum(CASE WHEN ST_IsValid(geometry) THEN 0 ELSE 1 END) FROM main.geocanvas.vic_sa2
UNION ALL SELECT 'melbourne_roads', count(*), min(ST_GeometryType(geometry)), sum(CASE WHEN ST_IsValid(geometry) THEN 0 ELSE 1 END) FROM main.geocanvas.melbourne_roads
UNION ALL SELECT 'melbourne_localities', count(*), min(ST_GeometryType(geometry)), sum(CASE WHEN ST_IsValid(geometry) THEN 0 ELSE 1 END) FROM main.geocanvas.melbourne_localities;
