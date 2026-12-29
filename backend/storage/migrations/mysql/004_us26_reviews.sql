CREATE TABLE IF NOT EXISTS business_review (
    id INT PRIMARY KEY AUTO_INCREMENT,
    attempt_id VARCHAR(32) NOT NULL,
    revision INT NOT NULL,
    data JSON NOT NULL,
    created_at DATETIME(6) NOT NULL,
    UNIQUE (attempt_id, revision),
    FOREIGN KEY (attempt_id) REFERENCES attempt(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
