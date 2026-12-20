<?php

declare(strict_types=1);

namespace App;

use PDO;

/** SQLite through PDO. The schema is created on first use (idempotent), demo users by bin/migrate.php. */
final class Database
{
    private const SCHEMA_VERSION = 1;
    private ?PDO $pdo = null;

    public function __construct(private readonly Config $config)
    {
    }

    public function pdo(): PDO
    {
        if ($this->pdo === null) {
            $dir = dirname($this->config->dbPath);
            if (!is_dir($dir)) {
                @mkdir($dir, 0775, true);
            }
            $pdo = new PDO('sqlite:' . $this->config->dbPath, null, null, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES => false,
            ]);
            $pdo->exec('PRAGMA busy_timeout = 5000');
            $pdo->exec('PRAGMA foreign_keys = ON');
            $pdo->exec('PRAGMA journal_mode = WAL');
            $this->migrate($pdo);
            $this->pdo = $pdo;
        }
        return $this->pdo;
    }

    public function ping(): bool
    {
        try {
            return $this->pdo()->query('SELECT 1') !== false;
        } catch (\Throwable) {
            return false;
        }
    }

    private function migrate(PDO $pdo): void
    {
        $version = (int) $pdo->query('PRAGMA user_version')->fetchColumn();
        if ($version >= self::SCHEMA_VERSION) {
            return;
        }
        $pdo->beginTransaction();
        $pdo->exec(<<<'SQL'
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('viewer', 'analyst')),
    password_hash TEXT NOT NULL,
    created_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    ip TEXT NOT NULL,
    at_s INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures (ip, at_s);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ms INTEGER NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('attack', 'review')),
    type TEXT NOT NULL,
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    port INTEGER NOT NULL,
    proto TEXT NOT NULL,
    service TEXT NOT NULL,
    p REAL NOT NULL,
    sbytes REAL NOT NULL,
    dbytes REAL NOT NULL,
    dur REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'Confirmed', 'Dismissed')),
    assignee TEXT,
    top_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    reporter TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts (created_ms DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_src ON alerts (src);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts (status);
CREATE TABLE IF NOT EXISTS alert_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL REFERENCES alerts (id) ON DELETE CASCADE,
    at_ms INTEGER NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_history_alert ON alert_history (alert_id);
CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src TEXT NOT NULL,
    step TEXT NOT NULL,
    reason TEXT NOT NULL,
    confidence REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'dismissed')),
    created_ms INTEGER NOT NULL,
    decided_ms INTEGER,
    decided_by TEXT
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suggestion_id INTEGER REFERENCES suggestions (id),
    src TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('dry', 'enforce')),
    started_ms INTEGER NOT NULL,
    ttl_ms INTEGER NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0,
    created_by TEXT NOT NULL,
    undone_by TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
SQL);
        $pdo->exec('PRAGMA user_version = ' . self::SCHEMA_VERSION);
        $pdo->commit();
    }

    /** Insert the two demo users if missing (passwords come from the environment, never from code). */
    public function seedDemoUsers(): int
    {
        $made = 0;
        $users = [
            ['viewer', 'Guest viewer', 'viewer', $this->config->demoViewerPassword],
            ['analyst', 'M. Shamoil', 'analyst', $this->config->demoAnalystPassword],
        ];
        $pdo = $this->pdo();
        $st = $pdo->prepare('INSERT OR IGNORE INTO users (username, name, role, password_hash, created_ms) VALUES (?, ?, ?, ?, ?)');
        foreach ($users as [$username, $name, $role, $password]) {
            if ($password === '') {
                continue;
            }
            $st->execute([$username, $name, $role, password_hash($password, PASSWORD_DEFAULT), (int) (microtime(true) * 1000)]);
            $made += $st->rowCount();
        }
        return $made;
    }
}
