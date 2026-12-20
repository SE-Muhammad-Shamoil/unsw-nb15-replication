<?php

declare(strict_types=1);

namespace App;

/** Fixed-window counter per IP, kept in small files so every Apache worker process shares it. */
final class RateLimiter
{
    public const WINDOW = 60;

    /** @return array{0: bool, 1: int, 2: int} allowed, remaining, seconds until the window resets */
    public static function check(string $ip, int $limit): array
    {
        $now = time();
        $window = intdiv($now, self::WINDOW);
        $reset = self::WINDOW - ($now % self::WINDOW);
        $dir = sys_get_temp_dir() . '/gateway-ratelimit';
        if (!is_dir($dir)) {
            @mkdir($dir, 0700, true);
        }
        $fh = @fopen($dir . '/' . sha1($ip), 'c+');
        if ($fh === false) {
            return [true, $limit, $reset]; // storage problem: fail open rather than block everyone
        }
        flock($fh, LOCK_EX);
        $parts = explode(' ', trim((string) stream_get_contents($fh)));
        $savedWindow = (int) $parts[0];
        $count = (int) ($parts[1] ?? '0');
        $count = $savedWindow === $window ? $count + 1 : 1;
        ftruncate($fh, 0);
        rewind($fh);
        fwrite($fh, "$window $count");
        fflush($fh);
        flock($fh, LOCK_UN);
        fclose($fh);
        return [$count <= $limit, max(0, $limit - $count), $reset];
    }
}
