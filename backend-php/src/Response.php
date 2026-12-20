<?php

declare(strict_types=1);

namespace App;

final class Response
{
    /**
     * @param array<string, mixed>|list<mixed>|null $data JSON body (null = no body)
     * @param list<string> $headers
     */
    public function __construct(
        public readonly int $status,
        public readonly array|null $data = null,
        public array $headers = [],
    ) {
    }

    /** @param array<string, mixed>|list<mixed> $data */
    public static function json(array $data, int $status = 200): self
    {
        return new self($status, $data);
    }

    public function withHeader(string $line): self
    {
        $this->headers[] = $line;
        return $this;
    }
}
