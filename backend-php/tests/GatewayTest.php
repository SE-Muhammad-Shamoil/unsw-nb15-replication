<?php

declare(strict_types=1);

namespace Tests;

use PHPUnit\Framework\TestCase;

/**
 * Black-box tests: start PHP's built-in web server on index.php with the ML service
 * pointed at a closed port, then call it over HTTP. They check what the PHP tier does
 * by itself (health, request IDs, size limit, rate limit, error mapping).
 */
final class GatewayTest extends TestCase
{
    /** @var array<int, array{proc: resource, port: int, tmp: string}> */
    private static array $servers = [];

    private static function start(array $env): int
    {
        $sock = stream_socket_server('tcp://127.0.0.1:0');
        self::assertNotFalse($sock);
        $port = (int) explode(':', (string) stream_socket_get_name($sock, false))[1];
        fclose($sock);

        $tmp = sys_get_temp_dir() . '/gw-test-' . bin2hex(random_bytes(4));
        mkdir($tmp, 0700, true);
        $env = $env + ['BACKEND_URL' => 'http://127.0.0.1:1', 'TMPDIR' => $tmp, 'PATH' => (string) getenv('PATH')];
        $proc = proc_open(
            [PHP_BINARY, '-S', "127.0.0.1:$port", dirname(__DIR__) . '/index.php'],
            [0 => ['pipe', 'r'], 1 => ['file', '/dev/null', 'w'], 2 => ['file', '/dev/null', 'w']],
            $pipes,
            dirname(__DIR__),
            $env
        );
        self::assertIsResource($proc);
        for ($i = 0; $i < 50; $i++) {
            $c = @fsockopen('127.0.0.1', $port, $errno, $err, 0.1);
            if ($c !== false) {
                fclose($c);
                self::$servers[$port] = ['proc' => $proc, 'port' => $port, 'tmp' => $tmp];
                return $port;
            }
            usleep(100000);
        }
        self::fail('built-in server did not start');
    }

    public static function tearDownAfterClass(): void
    {
        foreach (self::$servers as $s) {
            proc_terminate($s['proc']);
            proc_close($s['proc']);
        }
        self::$servers = [];
    }

    /** @return array{0: int, 1: array<string, string>, 2: string} */
    private function call(int $port, string $method, string $path, ?string $body = null, array $headers = []): array
    {
        $ch = curl_init("http://127.0.0.1:$port$path");
        $resp = [];
        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 10,
            CURLOPT_HTTPHEADER => $headers,
            CURLOPT_HEADERFUNCTION => function ($c, string $line) use (&$resp): int {
                $p = explode(':', $line, 2);
                if (count($p) === 2) {
                    $resp[strtolower(trim($p[0]))] = trim($p[1]);
                }
                return strlen($line);
            },
        ]);
        if ($body !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
        }
        $out = (string) curl_exec($ch);
        $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        return [$code, $resp, $out];
    }

    public function testHealthReportsDegradedWhenMlServiceIsDown(): void
    {
        $port = self::start(['RATE_LIMIT' => '0']);
        [$code, $headers, $body] = $this->call($port, 'GET', '/gateway/health');
        $data = json_decode($body, true);
        self::assertSame(503, $code);
        self::assertSame('degraded', $data['status']);
        self::assertSame('unreachable', $data['backend']);
        self::assertSame('php', $headers['x-gateway']);
    }

    public function testRequestIdIsEchoedWhenValidAndGeneratedOtherwise(): void
    {
        $port = self::start(['RATE_LIMIT' => '0']);
        [, $h1] = $this->call($port, 'GET', '/gateway/health', null, ['X-Request-Id: abcd1234efgh']);
        self::assertSame('abcd1234efgh', $h1['x-request-id']);
        [, $h2] = $this->call($port, 'GET', '/gateway/health', null, ['X-Request-Id: bad id!']);
        self::assertMatchesRegularExpression('/^[a-f0-9]{16}$/', $h2['x-request-id']);
    }

    public function testForwardingFailureBecomesJsonBadGateway(): void
    {
        $port = self::start(['RATE_LIMIT' => '0']);
        [$code, $headers, $body] = $this->call($port, 'GET', '/health');
        self::assertSame(502, $code);
        self::assertStringContainsString('application/json', $headers['content-type']);
        self::assertArrayHasKey('error', json_decode($body, true));
    }

    public function testBodiesOverOneMegabyteAreRejected(): void
    {
        $port = self::start(['RATE_LIMIT' => '0']);
        [$code] = $this->call($port, 'POST', '/predict', str_repeat('a', 1024 * 1024 + 10), ['Content-Type: application/json']);
        self::assertSame(413, $code);
    }

    public function testRateLimitAnswers429WithRetryAfter(): void
    {
        $port = self::start(['RATE_LIMIT' => '2']);
        [$c1] = $this->call($port, 'GET', '/x');
        [$c2] = $this->call($port, 'GET', '/x');
        [$c3, $h3, $b3] = $this->call($port, 'GET', '/x');
        self::assertSame(502, $c1);
        self::assertSame(502, $c2);
        self::assertSame(429, $c3);
        self::assertArrayHasKey('retry-after', $h3);
        self::assertSame(2, json_decode($b3, true)['limit_per_minute']);
    }
}
