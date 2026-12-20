<?php

declare(strict_types=1);

namespace App;

/**
 * PHP sessions with a server-side user record.
 *  - cookie: HttpOnly, SameSite (default Lax), Secure when COOKIE_SECURE=1, no persistent lifetime
 *  - CSRF: the session holds a random token, returned by login and /api/auth/me. State-changing requests
 *    made with the cookie must send it back in the X-CSRF-Token header (a page on another origin cannot read it).
 *  - requests with the cookie from an origin that is not in ALLOWED_ORIGINS are refused (Kernel).
 *
 * @phpstan-type SessionUser array{id: int, username: string, name: string, role: string, initials: string}
 */
final class Auth
{
    public const COOKIE = 'ids_session';
    private const MAX_AGE = 8 * 3600;

    private bool $resolved = false;
    /** @var SessionUser|null */
    private ?array $user = null;
    private string $csrf = '';

    public function __construct(private readonly Config $config, private readonly UserRepository $users)
    {
    }

    private function configure(): void
    {
        if (!is_dir($this->config->sessionPath)) {
            @mkdir($this->config->sessionPath, 0700, true);
        }
        session_name(self::COOKIE);
        session_save_path($this->config->sessionPath);
        session_set_cookie_params([
            'lifetime' => 0,
            'path' => '/',
            'secure' => $this->config->cookieSecure,
            'httponly' => true,
            'samesite' => $this->config->cookieSameSite,
        ]);
        ini_set('session.use_strict_mode', '1');
        ini_set('session.use_only_cookies', '1');
        ini_set('session.gc_maxlifetime', (string) self::MAX_AGE);
        ini_set('session.use_cookies', '1');
        ini_set('session.cache_limiter', '');
    }

    /** @param array<string, string> $cookies */
    private function hasCookie(array $cookies): bool
    {
        return isset($cookies[self::COOKIE]) && $cookies[self::COOKIE] !== '';
    }

    /** @return SessionUser|null the signed-in user, or null */
    public function user(): ?array
    {
        if ($this->resolved) {
            return $this->user;
        }
        $this->resolved = true;
        /** @var array<string, string> $cookies */
        $cookies = $_COOKIE;
        if (!$this->hasCookie($cookies) || session_status() !== PHP_SESSION_NONE) {
            return null;
        }
        $this->configure();
        // read_and_close: do not hold the session file lock for the whole request
        if (!@session_start(['read_and_close' => true])) {
            return null;
        }
        $uid = $_SESSION['uid'] ?? null;
        $at = $_SESSION['at'] ?? 0;
        $csrf = $_SESSION['csrf'] ?? '';
        if (!is_int($uid) || !is_int($at) || $at < time() - self::MAX_AGE || !is_string($csrf)) {
            return null;
        }
        $row = $this->users->find($uid);
        if ($row === null) {
            return null;
        }
        $this->csrf = $csrf;
        $this->user = self::publicUser($row);
        return $this->user;
    }

    public function csrfToken(): string
    {
        $this->user();
        return $this->csrf;
    }

    /** True when the X-CSRF-Token header matches the session's token. */
    public function csrfValid(Request $request): bool
    {
        $sent = $request->header('x-csrf-token');
        return $this->user() !== null && $this->csrf !== '' && $sent !== '' && hash_equals($this->csrf, $sent);
    }

    /**
     * @param array{id: int, username: string, name: string, role: string, password_hash: string} $row
     * @return SessionUser
     */
    public function login(array $row): array
    {
        $this->configure();
        if (session_status() === PHP_SESSION_ACTIVE) {
            session_write_close();
        }
        session_start();
        session_regenerate_id(true);
        $_SESSION = ['uid' => $row['id'], 'at' => time(), 'csrf' => bin2hex(random_bytes(24))];
        $this->csrf = $_SESSION['csrf'];
        session_write_close();
        $this->resolved = true;
        $this->user = self::publicUser($row);
        return $this->user;
    }

    public function logout(): void
    {
        /** @var array<string, string> $cookies */
        $cookies = $_COOKIE;
        if ($this->hasCookie($cookies) && session_status() === PHP_SESSION_NONE) {
            $this->configure();
            if (@session_start()) {
                $_SESSION = [];
                session_destroy();
            }
        }
        setcookie(self::COOKIE, '', [
            'expires' => 1,
            'path' => '/',
            'secure' => $this->config->cookieSecure,
            'httponly' => true,
            'samesite' => $this->config->cookieSameSite,
        ]);
        $this->resolved = true;
        $this->user = null;
        $this->csrf = '';
    }

    /**
     * @param array{id: int, username: string, name: string, role: string, password_hash: string} $row
     * @return SessionUser
     */
    public static function publicUser(array $row): array
    {
        $initials = '';
        foreach (preg_split('/[\s.]+/', $row['name']) ?: [] as $word) {
            if ($word !== '' && strlen($initials) < 2) {
                $initials .= strtoupper($word[0]);
            }
        }
        return [
            'id' => $row['id'],
            'username' => $row['username'],
            'name' => $row['name'],
            'role' => $row['role'],
            'initials' => $initials,
        ];
    }
}
