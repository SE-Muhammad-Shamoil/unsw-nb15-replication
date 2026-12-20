<?php

declare(strict_types=1);

namespace App;

/** An error that becomes a JSON response: {"error": message, ...extra}. */
final class HttpException extends \RuntimeException
{
    /**
     * @param array<string, mixed> $extra
     * @param list<string> $headers
     */
    public function __construct(
        public readonly int $status,
        string $message,
        public readonly array $extra = [],
        public readonly array $headers = [],
    ) {
        parent::__construct($message);
    }
}
