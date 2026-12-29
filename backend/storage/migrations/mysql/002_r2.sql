CREATE TABLE IF NOT EXISTS judge_record (
    attempt_id VARCHAR(32) PRIMARY KEY,
    data JSON NOT NULL,
    FOREIGN KEY (attempt_id) REFERENCES attempt(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS judge_budget (
    id INT PRIMARY KEY,
    used_micro BIGINT NOT NULL DEFAULT 0
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
INSERT IGNORE INTO judge_budget (id, used_micro) VALUES (1, 0);
CREATE TABLE IF NOT EXISTS run_retry (
    id INT PRIMARY KEY AUTO_INCREMENT,
    run_id VARCHAR(32) NOT NULL,
    operation_id VARCHAR(128) NOT NULL,
    selected JSON NOT NULL,
    groups_json JSON NOT NULL,
    UNIQUE (run_id, operation_id),
    FOREIGN KEY (run_id) REFERENCES evaluation_run(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS score_review (
    id INT PRIMARY KEY AUTO_INCREMENT,
    score_id INT NOT NULL,
    revision INT NOT NULL,
    conclusion VARCHAR(128) NOT NULL,
    note TEXT NOT NULL,
    created_at DATETIME(6) NOT NULL,
    FOREIGN KEY (score_id) REFERENCES metric_score(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
