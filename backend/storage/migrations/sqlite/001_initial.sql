CREATE TABLE IF NOT EXISTS "dataset_version" (
    "id" VARCHAR(32) NOT NULL PRIMARY KEY,
    "index_version" VARCHAR(128) NOT NULL,
    "report" JSON NOT NULL,
    "published_at" TIMESTAMP,
    "excluded_rows" JSON
);
CREATE TABLE IF NOT EXISTS "evaluation_case" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "case_id" VARCHAR(128) NOT NULL,
    "row_number" INT NOT NULL,
    "data" JSON NOT NULL,
    "dataset_id" VARCHAR(32) NOT NULL REFERENCES "dataset_version" ("id") ON DELETE CASCADE,
    CONSTRAINT "uid_evaluation__dataset_1af384" UNIQUE ("dataset_id", "case_id")
);
CREATE TABLE IF NOT EXISTS "evidence_map" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "chunk_id" VARCHAR(255) NOT NULL,
    "location" JSON NOT NULL,
    "dataset_id" VARCHAR(32) NOT NULL REFERENCES "dataset_version" ("id") ON DELETE CASCADE,
    CONSTRAINT "uid_evidence_ma_dataset_da6267" UNIQUE ("dataset_id", "chunk_id")
);
CREATE TABLE IF NOT EXISTS "evaluation_run" (
    "id" VARCHAR(32) NOT NULL PRIMARY KEY,
    "operation_id" VARCHAR(128) NOT NULL UNIQUE,
    "config" JSON NOT NULL,
    "created_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "dataset_id" VARCHAR(32) NOT NULL REFERENCES "dataset_version" ("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS "run_case" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "status" VARCHAR(24) NOT NULL DEFAULT 'pending',
    "case_id" INT NOT NULL REFERENCES "evaluation_case" ("id") ON DELETE CASCADE,
    "run_id" VARCHAR(32) NOT NULL REFERENCES "evaluation_run" ("id") ON DELETE CASCADE,
    CONSTRAINT "uid_run_case_run_id_ee4fb3" UNIQUE ("run_id", "case_id")
);
CREATE TABLE IF NOT EXISTS "attempt" (
    "id" VARCHAR(32) NOT NULL PRIMARY KEY,
    "group_no" INT NOT NULL DEFAULT 1,
    "sequence" INT NOT NULL DEFAULT 1,
    "request_id" VARCHAR(128) NOT NULL,
    "request" JSON,
    "response" JSON,
    "error" VARCHAR(64),
    "started_at" TIMESTAMP NOT NULL,
    "finished_at" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "item_id" INT NOT NULL REFERENCES "run_case" ("id") ON DELETE CASCADE,
    CONSTRAINT "uid_attempt_item_id_7ae035" UNIQUE ("item_id", "group_no", "sequence")
);
CREATE TABLE IF NOT EXISTS "metric_score" (
    "id" INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    "metric" VARCHAR(24) NOT NULL,
    "revision" INT NOT NULL DEFAULT 1,
    "status" VARCHAR(24) NOT NULL,
    "value" REAL,
    "reason" VARCHAR(128),
    "attempt_id" VARCHAR(32) NOT NULL REFERENCES "attempt" ("id") ON DELETE CASCADE,
    CONSTRAINT "uid_metric_scor_attempt_5985a3" UNIQUE ("attempt_id", "metric", "revision")
);
