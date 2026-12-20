<?php

declare(strict_types=1);

namespace App;

final class Request
{
    /**
     * @param array<string, string> $headers lower-case names
     * @param array<string, mixed> $query
     */
    public function __construct(
        public readonly string $method,
        public readonly string $path,
        public readonly array $query,
        public readonly array $headers,
        public readonly string $body,
        public readonly string $ip,
        public readonly string $id,
        public readonly string $uri,
    ) {
    }

    /** @param array<string, mixed> $server */
    public static function fromGlobals(array $server, string $body): self
    {
        $headers = [];
        foreach ($server as $k => $v) {
            if (is_string($v) && str_starts_with($k, 'HTTP_')) {
                $headers[strtolower(str_replace('_', '-', substr($k, 5)))] = $v;
            }
        }
        foreach (['CONTENT_TYPE' => 'content-type', 'CONTENT_LENGTH' => 'content-length'] as $k => $name) {
            if (isset($server[$k]) && is_string($server[$k])) {
                $headers[$name] = $server[$k];
            }
        }
        $uri = is_string($server['REQUEST_URI'] ?? null) ? $server['REQUEST_URI'] : '/';
        $path = parse_url($uri, PHP_URL_PATH);
        $query = [];
        parse_str((string) parse_url($uri, PHP_URL_QUERY), $query);
        $incoming = $headers['x-request-id'] ?? '';
        $id = preg_match('/^[A-Za-z0-9-]{8,64}$/', $incoming) === 1 ? $incoming : bin2hex(random_bytes(8));
        return new self(
            is_string($server['REQUEST_METHOD'] ?? null) ? $server['REQUEST_METHOD'] : 'GET',
            is_string($path) && $path !== '' ? $path : '/',
            $query,
            $headers,
            $body,
            is_string($server['REMOTE_ADDR'] ?? null) ? $server['REMOTE_ADDR'] : 'unknown',
            $id,
            $uri,
        );
    }

    public function header(string $name): string
    {
        return $this->headers[strtolower($name)] ?? '';
    }

    public function origin(): string
    {
        return $this->header('origin');
    }

    /** Decoded JSON body. Throws 400 if the body is not valid JSON. */
    public function json(): mixed
    {
        if ($this->body === '') {
            throw new HttpException(400, 'body must be JSON');
        }
        try {
            return json_decode($this->body, true, 32, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            throw new HttpException(400, 'body must be valid JSON');
        }
    }

    /** @return array<string, mixed> */
    public function jsonObject(): array
    {
        $data = $this->json();
        if (!is_array($data) || ($data !== [] && array_is_list($data))) {
            throw new HttpException(400, 'body must be a JSON object');
        }
        return $data;
    }

    public function queryString(string $key): ?string
    {
        $v = $this->query[$key] ?? null;
        return is_string($v) && $v !== '' ? $v : null;
    }
}
