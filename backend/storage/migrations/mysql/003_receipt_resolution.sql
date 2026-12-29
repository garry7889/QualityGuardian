CREATE TABLE IF NOT EXISTS receipt_resolution (
    attempt_id VARCHAR(32) PRIMARY KEY,
    decision VARCHAR(24) NOT NULL,
    evidence_ref VARCHAR(128) NOT NULL,
    response JSON NULL,
    created_at DATETIME(6) NOT NULL,
    FOREIGN KEY (attempt_id) REFERENCES attempt(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
