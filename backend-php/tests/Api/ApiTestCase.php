<?php

declare(strict_types=1);

namespace Tests\Api;

use PHPUnit\Framework\TestCase;

/**
 * Black-box API tests: starts a stub ML service and the real index.php on PHP's built-in server,
 * with a fresh SQLite file and the two demo users, then talks to it over HTTP like the browser does.
 */
abstract class ApiTestCase extends TestCase
{
    protected const ORIGIN = 'http://localhost:4200';
    private const VIEWER_PW = 'test-viewer-pw';
    private const ANALYST_PW = 'test-analyst-pw';

    /** @var list<resource> */
    private static array $procs = [];
    protected static string $base = '';
    private static string $tmp = '';
    /** @var array<string, string> */
    private array $cookies = [];

    public static function setUpBeforeClass(): void
    {
        self::$tmp = sys_get_temp_dir() . '/api-test-' . bin2hex(random_bytes(4));
        mkdir(self::$tmp, 0700, true);
        $mlPort = self::freePort();
        $apiPort = self::freePort();
        self::spawn($mlPort, __DIR__ . '/../fixtures/ml_stub.php', []);
        $env = [
            'ML_URL' => "http://127.0.0.1:$mlPort", 'RATE_LIMIT' => '0', 'DB_PATH' => self::$tmp . '/t.sqlite',
            'SESSION_PATH' => self::$tmp . '/sessions', 'TMPDIR' => self::$tmp, 'INGEST_API_KEY' => 'test-ingest-key',
            'ALLOWED_ORIGINS' => self::ORIGIN, 'DEMO_VIEWER_PASSWORD' => self::VIEWER_PW, 'DEMO_ANALYST_PASSWORD' => self::ANALYST_PW,
            'SUGGEST_AFTER_ALERTS' => '3', 'PATH' => (string) getenv('PATH'),
        ];
        // create the schema and the demo users with the same script the container runs
        foreach ($env as $k => $v) {
            putenv("$k=$v");
        }
        exec(sprintf('%s %s 2>&1', escapeshellarg(PHP_BINARY), escapeshellarg(dirname(__DIR__, 2) . '/bin/migrate.php')), $out2, $code2);
        self::assertSame(0, $code2, implode("\n", $out2));
        self::spawn($apiPort, dirname(__DIR__, 2) . '/index.php', $env);
        self::$base = "http://127.0.0.1:$apiPort";
    }

    public static function tearDownAfterClass(): void
    {
        foreach (self::$procs as $p) {
            proc_terminate($p);
            proc_close($p);
        }
        self::$procs = [];
    }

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
        self::fail('server did not start');
    }

    /**
     * @param array<string, mixed>|null $json
     * @param list<string> $headers
     * @return array{0: int, 1: array<string, string>, 2: array<string, mixed>}
     */
    protected function call(string $method, string $path, ?array $json = null, array $headers = [], bool $withOrigin = true): array
    {
        $ch = curl_init(self::$base . $path);
        $resp = [];
        if ($withOrigin) {
            $headers[] = 'Origin: ' . self::ORIGIN;
        }
        if ($this->cookies !== []) {
            $headers[] = 'Cookie: ' . implode('; ', array_map(static fn ($k, $v) => "$k=$v", array_keys($this->cookies), $this->cookies));
        }
        if ($json !== null) {
            $headers[] = 'Content-Type: application/json';
        }
        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST => $method, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 15, CURLOPT_HTTPHEADER => $headers,
            CURLOPT_HEADERFUNCTION => function ($c, string $line) use (&$resp): int {
                $p = explode(':', $line, 2);
                if (count($p) === 2) {
                    $name = strtolower(trim($p[0]));
                    $value = trim($p[1]);
                    if ($name === 'set-cookie') {
                        $resp['set-cookie'] = ($resp['set-cookie'] ?? '') . $value . "\n";
                        [$kv] = explode(';', $value);
                        [$k, $v] = array_pad(explode('=', $kv, 2), 2, '');
                        $this->cookies[$k] = $v;
                    } else {
                        $resp[$name] = $value;
                    }
                }
                return strlen($line);
            },
        ]);
        if ($json !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($json));
        }
        $out = (string) curl_exec($ch);
        $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        $data = json_decode($out, true);
        return [$code, $resp, is_array($data) ? $data : []];
    }

    /** Sign in and return the CSRF token. */
    protected function login(string $who): string
    {
        $this->cookies = [];
        [$code, , $data] = $this->call('POST', '/api/auth/login', ['username' => $who, 'password' => $who === 'viewer' ? self::VIEWER_PW : self::ANALYST_PW]);
        self::assertSame(200, $code, json_encode($data) ?: '');
        return (string) $data['csrf_token'];
    }

    protected function signOutLocally(): void
    {
        $this->cookies = [];
    }

    /** @return array<string, float|int|string> a flow the stub scores as $p */
    protected static function flow(float $p): array
    {
        return ['p' => $p, 'proto' => 'tcp', 'service' => 'http', 'sbytes' => 1200, 'dbytes' => 80, 'dur' => 0.5];
    }
}
