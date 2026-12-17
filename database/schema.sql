-- Smart Invoice Extraction & Verification System
-- MySQL 8 Database Schema (smart_invoice_db)

CREATE DATABASE IF NOT EXISTS `smart_invoice_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `smart_invoice_db`;

CREATE TABLE IF NOT EXISTS `users` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `full_name` VARCHAR(150) NOT NULL,
  `email` VARCHAR(255) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` ENUM('admin', 'clerk', 'reviewer') NOT NULL DEFAULT 'clerk',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `vendors` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `vendor_name` VARCHAR(255) NOT NULL,
  `normalized_name` VARCHAR(255) NOT NULL,
  `email` VARCHAR(255) DEFAULT NULL,
  `phone` VARCHAR(30) DEFAULT NULL,
  `address` TEXT,
  `tax_registration_number` VARCHAR(100) DEFAULT NULL,
  `bank_account_last4` VARCHAR(4) DEFAULT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_vendor_name` (`normalized_name`),
  KEY `idx_vendor_tax_number` (`tax_registration_number`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoices` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `vendor_id` BIGINT UNSIGNED DEFAULT NULL,
  `invoice_number` VARCHAR(100) DEFAULT NULL,
  `invoice_date` DATE DEFAULT NULL,
  `due_date` DATE DEFAULT NULL,
  `currency` CHAR(3) NOT NULL DEFAULT 'INR',
  `subtotal` DECIMAL(15, 2) DEFAULT NULL,
  `tax_amount` DECIMAL(15, 2) DEFAULT NULL,
  `discount_amount` DECIMAL(15, 2) DEFAULT NULL,
  `other_charges` DECIMAL(15, 2) DEFAULT 0.00,
  `total_amount` DECIMAL(15, 2) DEFAULT NULL,
  `extracted_vendor_name` VARCHAR(255) DEFAULT NULL,
  `extraction_status` ENUM('pending', 'processing', 'completed', 'failed') NOT NULL DEFAULT 'pending',
  `review_status` ENUM('pending', 'ready_for_review', 'under_review', 'approved', 'rejected', 'on_hold') NOT NULL DEFAULT 'pending',
  `created_by` BIGINT UNSIGNED DEFAULT NULL,
  `reviewed_by` BIGINT UNSIGNED DEFAULT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_invoice_creator` (`created_by`),
  KEY `fk_invoice_reviewer` (`reviewed_by`),
  KEY `idx_invoice_number` (`invoice_number`),
  KEY `idx_invoice_vendor_number` (`vendor_id`, `invoice_number`),
  KEY `idx_invoice_date` (`invoice_date`),
  KEY `idx_invoice_review_status` (`review_status`),
  KEY `idx_invoice_created_at` (`created_at`),
  CONSTRAINT `fk_invoice_creator` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_invoice_reviewer` FOREIGN KEY (`reviewed_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_invoice_vendor` FOREIGN KEY (`vendor_id`) REFERENCES `vendors` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoice_documents` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `original_filename` VARCHAR(255) NOT NULL,
  `stored_filename` VARCHAR(255) NOT NULL,
  `file_path` VARCHAR(500) NOT NULL,
  `mime_type` VARCHAR(100) NOT NULL,
  `file_size` BIGINT UNSIGNED NOT NULL,
  `sha256_hash` CHAR(64) NOT NULL,
  `page_count` INT UNSIGNED DEFAULT NULL,
  `document_status` ENUM('uploaded', 'processing', 'processed', 'failed') NOT NULL DEFAULT 'uploaded',
  `uploaded_by` BIGINT UNSIGNED DEFAULT NULL,
  `uploaded_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_document_uploader` (`uploaded_by`),
  KEY `idx_document_hash` (`sha256_hash`),
  KEY `idx_document_invoice` (`invoice_id`),
  CONSTRAINT `fk_document_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_document_uploader` FOREIGN KEY (`uploaded_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoice_line_items` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `item_description` TEXT NOT NULL,
  `quantity` DECIMAL(15, 4) NOT NULL DEFAULT 1.0000,
  `unit_price` DECIMAL(15, 2) DEFAULT NULL,
  `tax_rate` DECIMAL(7, 4) DEFAULT NULL,
  `tax_amount` DECIMAL(15, 2) DEFAULT NULL,
  `discount_amount` DECIMAL(15, 2) DEFAULT NULL,
  `line_total` DECIMAL(15, 2) NOT NULL,
  `line_number` INT UNSIGNED NOT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_line_invoice` (`invoice_id`),
  CONSTRAINT `fk_line_item_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoice_taxes` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `tax_name` VARCHAR(100) NOT NULL,
  `tax_rate` DECIMAL(7, 4) DEFAULT NULL,
  `taxable_amount` DECIMAL(15, 2) DEFAULT NULL,
  `tax_amount` DECIMAL(15, 2) NOT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_tax_invoice` (`invoice_id`),
  CONSTRAINT `fk_tax_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `extraction_runs` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `document_id` BIGINT UNSIGNED NOT NULL,
  `provider` VARCHAR(100) DEFAULT NULL,
  `model_name` VARCHAR(150) DEFAULT NULL,
  `extraction_method` ENUM('pdf_text', 'ocr', 'ai_vision', 'hybrid') NOT NULL,
  `raw_ai_response` JSON DEFAULT NULL,
  `processing_status` ENUM('started', 'completed', 'failed') NOT NULL DEFAULT 'started',
  `error_message` TEXT,
  `processing_time_ms` INT UNSIGNED DEFAULT NULL,
  `started_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `completed_at` TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_extraction_document` (`document_id`),
  KEY `idx_extraction_invoice` (`invoice_id`),
  CONSTRAINT `fk_extraction_document` FOREIGN KEY (`document_id`) REFERENCES `invoice_documents` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_extraction_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `extracted_fields` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `extraction_run_id` BIGINT UNSIGNED NOT NULL,
  `field_name` VARCHAR(100) NOT NULL,
  `extracted_value` TEXT,
  `normalized_value` TEXT,
  `confidence_score` DECIMAL(5, 2) DEFAULT NULL,
  `source_page` INT UNSIGNED DEFAULT NULL,
  `source_text` TEXT,
  `verification_status` ENUM('unverified', 'verified', 'corrected', 'flagged') NOT NULL DEFAULT 'unverified',
  `corrected_value` TEXT,
  `verified_by` BIGINT UNSIGNED DEFAULT NULL,
  `verified_at` TIMESTAMP NULL DEFAULT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_field_verifier` (`verified_by`),
  KEY `idx_field_extraction` (`extraction_run_id`),
  KEY `idx_field_name` (`field_name`),
  CONSTRAINT `fk_field_extraction` FOREIGN KEY (`extraction_run_id`) REFERENCES `extraction_runs` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_field_verifier` FOREIGN KEY (`verified_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `validation_results` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `rule_code` VARCHAR(100) NOT NULL,
  `rule_name` VARCHAR(255) NOT NULL,
  `severity` ENUM('info', 'warning', 'error', 'critical') NOT NULL,
  `validation_status` ENUM('passed', 'failed', 'needs_review') NOT NULL,
  `message` TEXT NOT NULL,
  `expected_value` TEXT,
  `actual_value` TEXT,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_validation_invoice` (`invoice_id`),
  KEY `idx_validation_status` (`validation_status`),
  CONSTRAINT `fk_validation_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `duplicate_matches` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `matched_invoice_id` BIGINT UNSIGNED NOT NULL,
  `match_type` ENUM('exact_file', 'same_vendor_invoice', 'similar_invoice') NOT NULL,
  `similarity_score` DECIMAL(5, 2) DEFAULT NULL,
  `review_status` ENUM('pending', 'confirmed_duplicate', 'not_duplicate') NOT NULL DEFAULT 'pending',
  `reviewed_by` BIGINT UNSIGNED DEFAULT NULL,
  `reviewed_at` TIMESTAMP NULL DEFAULT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_duplicate_pair` (`invoice_id`, `matched_invoice_id`, `match_type`),
  KEY `fk_duplicate_reviewer` (`reviewed_by`),
  KEY `idx_duplicate_invoice` (`invoice_id`),
  KEY `idx_duplicate_match` (`matched_invoice_id`),
  CONSTRAINT `fk_duplicate_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_duplicate_reviewer` FOREIGN KEY (`reviewed_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_matched_invoice` FOREIGN KEY (`matched_invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE,
  CONSTRAINT `chk_different_invoices` CHECK ((`invoice_id` <> `matched_invoice_id`))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoice_reviews` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED NOT NULL,
  `reviewer_id` BIGINT UNSIGNED NOT NULL,
  `decision` ENUM('approved', 'rejected', 'on_hold', 'correction_requested') NOT NULL,
  `comments` TEXT,
  `reviewed_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_review_invoice` (`invoice_id`),
  KEY `idx_review_reviewer` (`reviewer_id`),
  CONSTRAINT `fk_review_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_review_user` FOREIGN KEY (`reviewer_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `audit_logs` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `invoice_id` BIGINT UNSIGNED DEFAULT NULL,
  `user_id` BIGINT UNSIGNED DEFAULT NULL,
  `action` VARCHAR(100) NOT NULL,
  `entity_type` VARCHAR(100) DEFAULT NULL,
  `entity_id` BIGINT UNSIGNED DEFAULT NULL,
  `old_values` JSON DEFAULT NULL,
  `new_values` JSON DEFAULT NULL,
  `ip_address` VARCHAR(45) DEFAULT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_audit_invoice` (`invoice_id`),
  KEY `idx_audit_user` (`user_id`),
  KEY `idx_audit_action` (`action`),
  KEY `idx_audit_created` (`created_at`),
  CONSTRAINT `fk_audit_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_audit_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
