CREATE TABLE IF NOT EXISTS experiment_report (
    id VARCHAR(32) PRIMARY KEY,
    baseline_id VARCHAR(32) NOT NULL,
    experiment_id VARCHAR(32) NOT NULL,
    report JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,
    FOREIGN KEY (baseline_id) REFERENCES evaluation_run(id),
    FOREIGN KEY (experiment_id) REFERENCES evaluation_run(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
