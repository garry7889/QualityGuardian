CREATE TABLE IF NOT EXISTS `dataset_version` (
    `id` VARCHAR(32) NOT NULL PRIMARY KEY,
    `index_version` VARCHAR(128) NOT NULL,
    `report` JSON NOT NULL,
    `published_at` DATETIME(6),
    `excluded_rows` JSON
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `evaluation_case` (
    `id` INT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `case_id` VARCHAR(128) NOT NULL,
    `row_number` INT NOT NULL,
    `data` JSON NOT NULL,
    `dataset_id` VARCHAR(32) NOT NULL,
    UNIQUE KEY `uid_evaluation__dataset_1af384` (`dataset_id`, `case_id`),
    CONSTRAINT `fk_evaluati_dataset__4f01f9c2` FOREIGN KEY (`dataset_id`) REFERENCES `dataset_version` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `evidence_map` (
    `id` INT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `chunk_id` VARCHAR(255) NOT NULL,
    `location` JSON NOT NULL,
    `dataset_id` VARCHAR(32) NOT NULL,
    UNIQUE KEY `uid_evidence_ma_dataset_da6267` (`dataset_id`, `chunk_id`),
    CONSTRAINT `fk_evidence_dataset__c8e13493` FOREIGN KEY (`dataset_id`) REFERENCES `dataset_version` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `evaluation_run` (
    `id` VARCHAR(32) NOT NULL PRIMARY KEY,
    `operation_id` VARCHAR(128) NOT NULL UNIQUE,
    `config` JSON NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `dataset_id` VARCHAR(32) NOT NULL,
    CONSTRAINT `fk_evaluati_dataset__d1959687` FOREIGN KEY (`dataset_id`) REFERENCES `dataset_version` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `run_case` (
    `id` INT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `status` VARCHAR(24) NOT NULL DEFAULT 'pending',
    `case_id` INT NOT NULL,
    `run_id` VARCHAR(32) NOT NULL,
    UNIQUE KEY `uid_run_case_run_id_ee4fb3` (`run_id`, `case_id`),
    CONSTRAINT `fk_run_case_evaluati_bfe5b81a` FOREIGN KEY (`case_id`) REFERENCES `evaluation_case` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_run_case_evaluati_a1043eed` FOREIGN KEY (`run_id`) REFERENCES `evaluation_run` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `attempt` (
    `id` VARCHAR(32) NOT NULL PRIMARY KEY,
    `group_no` INT NOT NULL DEFAULT 1,
    `sequence` INT NOT NULL DEFAULT 1,
    `request_id` VARCHAR(128) NOT NULL,
    `request` JSON,
    `response` JSON,
    `error` VARCHAR(64),
    `started_at` DATETIME(6) NOT NULL,
    `finished_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `item_id` INT NOT NULL,
    UNIQUE KEY `uid_attempt_item_id_7ae035` (`item_id`, `group_no`, `sequence`),
    CONSTRAINT `fk_attempt_run_case_1c215587` FOREIGN KEY (`item_id`) REFERENCES `run_case` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
CREATE TABLE IF NOT EXISTS `metric_score` (
    `id` INT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `metric` VARCHAR(24) NOT NULL,
    `revision` INT NOT NULL DEFAULT 1,
    `status` VARCHAR(24) NOT NULL,
    `value` DOUBLE,
    `reason` VARCHAR(128),
    `attempt_id` VARCHAR(32) NOT NULL,
    UNIQUE KEY `uid_metric_scor_attempt_5985a3` (`attempt_id`, `metric`, `revision`),
    CONSTRAINT `fk_metric_s_attempt_a1d88868` FOREIGN KEY (`attempt_id`) REFERENCES `attempt` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
