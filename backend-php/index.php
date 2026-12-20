<?php
/**
 * Front controller of the PHP tier: the API under /api/..., the health endpoint /gateway/health, and
 * pass-through of every other request to the Flask ML service. Logic lives in src/ (App\Kernel).
 *
 * Settings (environment variables, see .env.example): ML_URL, RATE_LIMIT, ALLOWED_ORIGINS, DB_PATH,
 * SESSION_PATH, COOKIE_SAMESITE, COOKIE_SECURE, INGEST_API_KEY, BAND_LOW, BAND_HIGH, ACTION_TTL_SECONDS.
 */

declare(strict_types=1);

require __DIR__ . '/vendor/autoload.php';

(new App\Kernel(App\Config::fromEnv()))->run();
