<?php
/**
 * Creates the SQLite schema (if missing) and the two demo users (if missing).
 * Passwords come from DEMO_VIEWER_PASSWORD and DEMO_ANALYST_PASSWORD; an empty value skips that user.
 * Safe to run on every container start.
 */

declare(strict_types=1);

require __DIR__ . '/../vendor/autoload.php';

$config = App\Config::fromEnv();
$db = new App\Database($config);
$db->pdo();
$made = $db->seedDemoUsers();
fwrite(STDOUT, json_encode(['migrated' => true, 'db' => $config->dbPath, 'users_created' => $made]) . PHP_EOL);
