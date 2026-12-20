<?php

declare(strict_types=1);

namespace App;

/** All settings, read once from environment variables (see .env.example). */
final class Config
{
    /**
     * @param list<string> $origins
     */
    public function __construct(
        public readonly string $mlUrl,
        public readonly int $rateLimit,
        public readonly array $origins,
        public readonly string $dbPath,
        public readonly string $sessionPath,
        public readonly string $cookieSameSite,
        public readonly bool $cookieSecure,
        public readonly string $ingestKey,
        public readonly float $bandLow,
        public readonly float $bandHigh,
        public readonly int $actionTtlSeconds,
        public readonly int $suggestAfter,
        public readonly string $demoViewerPassword,
        public readonly string $demoAnalystPassword,
    ) {
    }

    /** @param array<string, string>|null $env defaults to the process environment */
    public static function fromEnv(?array $env = null): self
    {
        $env ??= getenv();
        $get = static fn (string $k, string $default = ''): string => isset($env[$k]) && $env[$k] !== '' ? (string) $env[$k] : $default;
        $tmp = sys_get_temp_dir();
        $origins = array_values(array_filter(array_map('trim', explode(',', $get(
            'ALLOWED_ORIGINS',
            'http://localhost:4200,http://127.0.0.1:4200,https://se-muhammad-shamoil.github.io'
        )))));
        $sameSite = ucfirst(strtolower($get('COOKIE_SAMESITE', 'Lax')));
        if (!in_array($sameSite, ['Lax', 'Strict', 'None'], true)) {
            $sameSite = 'Lax';
        }
        $secure = in_array(strtolower($get('COOKIE_SECURE', '0')), ['1', 'true', 'yes'], true);
        if ($sameSite === 'None') {
            $secure = true; // browsers reject SameSite=None cookies that are not Secure
        }
        return new self(
            mlUrl: rtrim($get('ML_URL', $get('BACKEND_URL', 'http://ml:5000')), '/'),
            rateLimit: (int) $get('RATE_LIMIT', '600'),
            origins: $origins,
            dbPath: $get('DB_PATH', $tmp . '/ids.sqlite'),
            sessionPath: $get('SESSION_PATH', $tmp . '/ids-sessions'),
            cookieSameSite: $sameSite,
            cookieSecure: $secure,
            ingestKey: $get('INGEST_API_KEY'),
            bandLow: (float) $get('BAND_LOW', '0.3'),
            bandHigh: (float) $get('BAND_HIGH', '0.7'),
            actionTtlSeconds: max(60, (int) $get('ACTION_TTL_SECONDS', '900')),
            suggestAfter: max(1, (int) $get('SUGGEST_AFTER_ALERTS', '3')),
            demoViewerPassword: $get('DEMO_VIEWER_PASSWORD'),
            demoAnalystPassword: $get('DEMO_ANALYST_PASSWORD'),
        );
    }
}
