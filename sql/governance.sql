-- Access control for the Ulta reviews platform. Run it with:  python src/apply_governance.py
-- Safe to run again at any time.

CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

-- 1. Group roles: permissions belong to the job, not to a person
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'beauty_engineer') THEN CREATE ROLE beauty_engineer; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'beauty_analyst')  THEN CREATE ROLE beauty_analyst;  END IF;
END $$;

-- 2. Engineers: read and write Silver and Gold
GRANT USAGE, CREATE ON SCHEMA silver, gold TO beauty_engineer;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA silver, gold TO beauty_engineer;

-- 3. Analysts and the dashboard: read Gold only
REVOKE ALL ON SCHEMA silver FROM beauty_analyst;
REVOKE ALL ON ALL TABLES IN SCHEMA silver FROM beauty_analyst;
GRANT USAGE ON SCHEMA gold TO beauty_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO beauty_analyst;

-- 4. dbt drops and recreates Gold tables, which would lose the grants above.
--    Default privileges apply the same rules to every table the pipeline user creates later.
ALTER DEFAULT PRIVILEGES IN SCHEMA silver, gold
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO beauty_engineer;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold
    GRANT SELECT ON TABLES TO beauty_analyst;
