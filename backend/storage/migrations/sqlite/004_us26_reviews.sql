CREATE TABLE IF NOT EXISTS business_review (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id VARCHAR(32) NOT NULL,
    revision INT NOT NULL,
    data JSON NOT NULL,
    created_at DATETIME NOT NULL,
    UNIQUE (attempt_id, revision),
    FOREIGN KEY (attempt_id) REFERENCES attempt(id) ON DELETE CASCADE
);
