<?php

declare(strict_types=1);

namespace App;

/** Calls the Python ML service (Flask). Network failures become 502/504 HttpExceptions. */
final class MlClient
{
    public function __construct(private readonly Config $config, private readonly string $requestId = '')
    {
    }

    /**
     * @param array<string, mixed>|null $body
     * @return array{status: int, data: mixed}
     */
    public function request(string $method, string $path, ?array $body = null, int $timeout = 30): array
    {
        $ch = curl_init($this->config->mlUrl . $path);
        $headers = ['Accept: application/json', 'Expect:'];
        if ($this->requestId !== '') {
            $headers[] = 'X-Request-Id: ' . $this->requestId;
        }
        $opts = [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 3,
            CURLOPT_TIMEOUT => $timeout,
            CURLOPT_FOLLOWLOCATION => false,
        ];
        if ($body !== null) {
            $headers[] = 'Content-Type: application/json';
            $opts[CURLOPT_POSTFIELDS] = json_encode($body, JSON_THROW_ON_ERROR);
        }
        $opts[CURLOPT_HTTPHEADER] = $headers;
        curl_setopt_array($ch, $opts);
        $raw = curl_exec($ch);
        $errno = curl_errno($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        if ($raw === false || !is_string($raw)) {
            throw new HttpException($errno === CURLE_OPERATION_TIMEDOUT ? 504 : 502, $errno === CURLE_OPERATION_TIMEDOUT ? 'backend timed out' : 'backend unavailable');
        }
        $data = json_decode($raw, true);
        return ['status' => $status, 'data' => $data];
    }
}
