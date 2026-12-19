-- SHFT MySQL schema (Phase 3 design, section 4.4). 13 tables.
-- Every user-owned table carries user_id and every query filters by it.

CREATE TABLE IF NOT EXISTS users (
    user_id          INT AUTO_INCREMENT PRIMARY KEY,
    username         VARCHAR(20) NOT NULL UNIQUE,   -- compared ignoring case
    password_hash    CHAR(64) NOT NULL,
    salt             CHAR(32) NOT NULL,
    full_name        VARCHAR(60) NOT NULL,
    email            VARCHAR(254),
    age              INT CHECK (age IS NULL OR age BETWEEN 13 AND 100),
    gender           VARCHAR(20),
    height_cm        DOUBLE CHECK (height_cm IS NULL OR height_cm BETWEEN 50 AND 250),
    weight_kg        DOUBLE CHECK (weight_kg IS NULL OR weight_kg BETWEEN 20 AND 300),
    activity_level   VARCHAR(10) CHECK (activity_level IS NULL OR activity_level IN ('Low','Moderate','High')),
    bmi              DOUBLE,
    failed_attempts  INT NOT NULL DEFAULT 0,
    lock_until       DATETIME(6),
    streak_criterion VARCHAR(30) NOT NULL DEFAULT 'default',
    streak_milestone INT NOT NULL DEFAULT 0
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS targets (
    target_id             INT AUTO_INCREMENT PRIMARY KEY,
    user_id               INT NOT NULL,
    steps_target          INT NOT NULL,
    active_minutes_target INT NOT NULL,
    water_target_ml       INT NOT NULL,
    sleep_target_hours    DOUBLE NOT NULL,
    effective_from        DATE NOT NULL,
    UNIQUE KEY uq_targets_user_date (user_id, effective_from),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS steps (
    step_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT NOT NULL,
    date       DATE NOT NULL,
    step_count INT NOT NULL CHECK (step_count BETWEEN 0 AND 100000),
    UNIQUE KEY uq_steps_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS exercise_types (
    type_id      INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE,
    light_met    DOUBLE NOT NULL,
    moderate_met DOUBLE NOT NULL,
    vigorous_met DOUBLE NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS exercises (
    session_id       INT AUTO_INCREMENT PRIMARY KEY,
    user_id          INT NOT NULL,
    type_id          INT NOT NULL,
    date             DATE NOT NULL,
    duration_minutes INT NOT NULL CHECK (duration_minutes BETWEEN 1 AND 600),
    intensity        VARCHAR(10) NOT NULL CHECK (intensity IN ('Light','Moderate','Vigorous')),
    note             VARCHAR(200),
    calories_burned  INT NOT NULL,
    KEY idx_exercises_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (type_id) REFERENCES exercise_types(type_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS water (
    water_id  INT AUTO_INCREMENT PRIMARY KEY,
    user_id   INT NOT NULL,
    date      DATE NOT NULL,
    timestamp DATETIME NOT NULL,
    amount_ml INT NOT NULL CHECK (amount_ml BETWEEN 1 AND 5000),
    KEY idx_water_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sleep (
    sleep_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    date        DATE NOT NULL,
    bed_time    VARCHAR(5),
    wake_time   VARCHAR(5),
    total_hours DOUBLE NOT NULL CHECK (total_hours BETWEEN 0.5 AND 24),
    status      VARCHAR(20) NOT NULL CHECK (status IN ('Below target','On target','Above target')),
    UNIQUE KEY uq_sleep_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS weights (
    weight_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT NOT NULL,
    date         DATE NOT NULL,
    weight_kg    DOUBLE NOT NULL CHECK (weight_kg BETWEEN 20 AND 300),
    bmi          DOUBLE,
    bmi_category VARCHAR(20),
    UNIQUE KEY uq_weights_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- The tables below are for FR-11 to FR-20 (next phase).
CREATE TABLE IF NOT EXISTS goals (
    goal_id               INT AUTO_INCREMENT PRIMARY KEY,
    user_id               INT NOT NULL,
    goal_type             VARCHAR(30) NOT NULL,
    target_value          DOUBLE NOT NULL,
    start_value           DOUBLE NOT NULL,
    deadline              DATE NOT NULL,
    completion_percentage DOUBLE NOT NULL DEFAULT 0,
    status                VARCHAR(10) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Completed','Expired')),
    KEY idx_goals_user (user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reminders (
    reminder_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id        INT NOT NULL,
    title          VARCHAR(100) NOT NULL,
    time_of_day    VARCHAR(5) NOT NULL,
    repeat_days    VARCHAR(50) NOT NULL,
    category       VARCHAR(10) NOT NULL CHECK (category IN ('Water','Exercise','Sleep','Medication','Other')),
    is_enabled     TINYINT NOT NULL DEFAULT 1,
    last_triggered DATETIME,
    snoozed_until  DATETIME,
    KEY idx_reminders_user (user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS badges (
    badge_id      INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(60) NOT NULL UNIQUE,
    description   VARCHAR(255) NOT NULL,
    condition_key VARCHAR(40) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_badges (
    earned_id   INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    badge_id    INT NOT NULL,
    date_earned DATE NOT NULL,
    UNIQUE KEY uq_user_badge (user_id, badge_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (badge_id) REFERENCES badges(badge_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS challenges (
    challenge_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT NOT NULL,
    date         DATE NOT NULL,
    text         VARCHAR(255) NOT NULL,
    metric       VARCHAR(30) NOT NULL,
    target_value DOUBLE NOT NULL,
    status       VARCHAR(10) NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending','Accepted','Completed','Skipped')),
    UNIQUE KEY uq_challenges_user_date (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;
