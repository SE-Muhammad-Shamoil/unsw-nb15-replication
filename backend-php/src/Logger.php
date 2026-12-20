<?php

declare(strict_types=1);

namespace App;

/** One JSON line per event on stderr (docker compose logs php). */
final class Logger
{
    /** @param array<string, mixed> $entry */
    public static function write(array $entry): void
    {
        $entry = ['time' => gmdate('Y-m-d\TH:i:s\Z')] + $entry;
        file_put_contents('php://stderr', json_encode($entry, JSON_UNESCAPED_SLASHES) . PHP_EOL);
    }
}
