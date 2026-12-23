-- User-changeable settings (key/value). Only keys in core.config.UserSettings are ever written.
CREATE TABLE application_settings (
    key        TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
