<?php

declare(strict_types=1);

namespace Tests;

use PHPUnit\Framework\TestCase;

/**
 * Black-box tests for the live-capture endpoints: the gateway has no route for them, so they must pass through
 * to the ML service unchanged (body bytes, method, query, content type), cookies must not leak, and a 403
 * "live_disabled" answer must reach the client untouched (the public deployment relies on it).
 */
final class LiveGatewayTest extends TestCase
{
    /** @var list<resource> */
    private static array $procs = [];
    private static int $enabledGateway = 0;
    private static int $disabledGateway = 0;

    private static function freePort(): int
    {
        $sock = stream_socket_server('tcp://127.0.0.1:0');
        self::assertNotFalse($sock);
        $port = (int) explode(':', (string) stream_socket_get_name($sock, false))[1];
        fclose($sock);
        return $port;
    }

    /** @param array<string, string> $env */
    private static function spawn(int $port, string $script, array $env): void
    {
        $env += ['PATH' => (string) getenv('PATH')];
        $proc = proc_open([PHP_BINARY, '-S', "127.0.0.1:$port", $script], [0 => ['pipe', 'r'], 1 => ['file', '/dev/null', 'w'], 2 => ['file', '/dev/null', 'w']], $pipes, dirname($script), $env);
        self::assertIsResource($proc);
        self::$procs[] = $proc;
        for ($i = 0; $i < 50; $i++) {
            $c = @fsockopen('127.0.0.1', $port, $errno, $err, 0.1);
            if ($c !== false) {
                fclose($c);
                return;
            }
            usleep(100000);
        }
        self::fail('built-in server did not start');
    }

    private static function stack(string $mode): int
    {
        $ml = self::freePort();
        $gw = self::freePort();
        $tmp = sys_get_temp_dir() . '/live-gw-' . bin2hex(random_bytes(4));
        mkdir($tmp, 0700, true);
        self::spawn($ml, __DIR__ . '/fixtures/live_stub.php', ['LIVE_STUB_MODE' => $mode]);
        self::spawn($gw, dirname(__DIR__) . '/index.php', ['ML_URL' => "http://127.0.0.1:$ml", 'RATE_LIMIT' => '0', 'TMPDIR' => $tmp, 'DB_PATH' => "$tmp/t.sqlite", 'SESSION_PATH' => "$tmp/s"]);
        return $gw;
    }

    public static function setUpBeforeClass(): void
    {
        self::$enabledGateway = self::stack('enabled');
        self::$disabledGateway = self::stack('disabled');
    }

    public static function tearDownAfterClass(): void
    {
        foreach (self::$procs as $p) {
            proc_terminate($p);
            proc_close($p);
        }
        self::$procs = [];
    }

    /** @param list<string> $headers @return array{0: int, 1: string} */
    private function call(int $port, string $method, string $path, ?string $body = null, array $headers = []): array
    {
        $ch = curl_init("http://127.0.0.1:$port$path");
        curl_setopt_array($ch, [CURLOPT_CUSTOMREQUEST => $method, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 10, CURLOPT_HTTPHEADER => $headers]);
        if ($body !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
        }
        $out = (string) curl_exec($ch);
        $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        return [$code, $out];
    }

    public function testIngestLiveBodyIsForwardedByteForByte(): void
    {
        // odd spacing, unicode and a trailing newline: any re-encoding by the gateway would change the hash
        $body = "{ \"schema\" : \"flowwatch.flows/1\",\n \"flows\":[ ], \"note\": \"h\u{e9}llo \\u00e9\" }\n";
        [$code, $out] = $this->call(self::$enabledGateway, 'POST', '/ingest/live', $body, ['Content-Type: application/json', 'Cookie: ids_session=secret', 'Authorization: Bearer x']);
        self::assertSame(200, $code);
        $r = json_decode($out, true)['received'];
        self::assertSame('POST', $r['method']);
        self::assertSame('/ingest/live', $r['path']);
        self::assertSame(hash('sha256', $body), $r['sha256']);
        self::assertSame(strlen($body), $r['bytes']);
        self::assertSame('application/json', $r['content_type']);
        self::assertFalse($r['has_cookie'], 'session cookie must not reach the ML service');
        self::assertFalse($r['has_authorization']);
    }

    public function testLiveReadEndpointsPassThroughWithQuery(): void
    {
        [$code, $out] = $this->call(self::$enabledGateway, 'GET', '/live/flows?since=42');
        self::assertSame(200, $code);
        $r = json_decode($out, true)['received'];
        self::assertSame('/live/flows', $r['path']);
        self::assertSame('since=42', $r['query']);
        [$code2, $out2] = $this->call(self::$enabledGateway, 'GET', '/live/status');
        self::assertSame(200, $code2);
        self::assertTrue(json_decode($out2, true)['enabled']);
        [$code3, $out3] = $this->call(self::$enabledGateway, 'POST', '/live/reset', '{}', ['Content-Type: application/json']);
        self::assertSame(200, $code3);
        self::assertSame('/live/reset', json_decode($out3, true)['received']['path']);
    }

    public function testDisabledAnswerIsPassedThroughUnchanged(): void
    {
        foreach ([['POST', '/ingest/live'], ['GET', '/live/flows?since=0'], ['POST', '/live/reset']] as [$method, $path]) {
            [$code, $out] = $this->call(self::$disabledGateway, $method, $path, $method === 'POST' ? '{}' : null, ['Content-Type: application/json']);
            self::assertSame(403, $code, "$method $path");
            self::assertSame('{"error":"live_disabled"}' . "\n", $out);
        }
        [$code, $out] = $this->call(self::$disabledGateway, 'GET', '/live/status');
        self::assertSame(200, $code);
        self::assertSame(['enabled' => false], json_decode($out, true));
    }

    /** CI guard for the public deployment: with the service disabled, no live endpoint may ever answer 2xx to a POST. */
    public function testDisabledServiceNeverAccepts(): void
    {
        $body = (string) json_encode(['schema' => 'flowwatch.flows/1', 'flows' => []]);
        foreach (['/ingest/live', '/live/reset'] as $path) {
            [$code] = $this->call(self::$disabledGateway, 'POST', $path, $body, ['Content-Type: application/json']);
            self::assertGreaterThanOrEqual(400, $code, $path);
        }
    }

    public function testIngestLiveOverOneMegabyteIsRefusedByTheGateway(): void
    {
        [$code] = $this->call(self::$enabledGateway, 'POST', '/ingest/live', str_repeat('a', 1024 * 1024 + 10), ['Content-Type: application/json']);
        self::assertSame(413, $code);
    }
}
