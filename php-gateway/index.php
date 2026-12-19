<?php
/**
 * PHP API gateway in front of the Flask backend.
 *
 * Every request is forwarded to Flask unchanged (method, path, query, JSON body). On the way the gateway:
 *   - gives each request an ID (X-Request-Id) and writes one JSON log line per request (docker compose logs gateway)
 *   - limits each client IP to RATE_LIMIT requests per minute (429 + Retry-After when exceeded)
 *   - rejects bodies over 1 MB before they reach Flask
 *   - answers 502/504 in JSON when Flask is down or too slow
 *
 * Own endpoint: GET /gateway/health  (gateway status + whether Flask answers)
 *
 * Settings (environment variables):
 *   BACKEND_URL      where Flask listens            default http://backend:5000
 *   RATE_LIMIT       requests per IP per minute     default 600 (0 turns the limit off)
 *   ALLOWED_ORIGINS  comma-separated CORS origins   default: same list as Flask
 */

declare(strict_types=1);

const MAX_BODY = 1024 * 1024;
const WINDOW = 60;

$started = microtime(true);
$backend = rtrim(getenv('BACKEND_URL') ?: 'http://backend:5000', '/');
$limit = (int) (getenv('RATE_LIMIT') === false ? 600 : getenv('RATE_LIMIT'));
$origins = array_filter(array_map('trim', explode(',', getenv('ALLOWED_ORIGINS')
    ?: 'http://localhost:4200,http://127.0.0.1:4200,https://se-muhammad-shamoil.github.io')));

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$uri = $_SERVER['REQUEST_URI'] ?? '/';
$path = parse_url($uri, PHP_URL_PATH) ?: '/';
$ip = $_SERVER['REMOTE_ADDR'] ?? 'unknown';
$origin = $_SERVER['HTTP_ORIGIN'] ?? '';

$incomingId = $_SERVER['HTTP_X_REQUEST_ID'] ?? '';
$requestId = preg_match('/^[A-Za-z0-9-]{8,64}$/', $incomingId) ? $incomingId : bin2hex(random_bytes(8));

$log = ['id' => $requestId, 'ip' => $ip, 'method' => $method, 'path' => $path];

header('X-Gateway: php');
header('X-Request-Id: ' . $requestId);

/** Send a JSON response made by the gateway itself (not by Flask), log it and stop. */
function reply(int $status, array $body, array $extraHeaders = []): never
{
    global $origin, $origins, $log, $started;
    http_response_code($status);
    header('Content-Type: application/json');
    // Flask normally adds CORS headers; for answers the gateway makes itself, add them here so the
    // browser can still read the error (otherwise a 429 shows up as an opaque "network error").
    if ($origin !== '' && in_array($origin, $origins, true)) {
        header('Access-Control-Allow-Origin: ' . $origin);
        header('Vary: Origin');
    }
    foreach ($extraHeaders as $h) {
        header($h);
    }
    $out = json_encode($body);
    echo $out;
    write_log($log + ['status' => $status, 'ms' => elapsed($started), 'bytes_out' => strlen($out), 'by' => 'gateway']);
    exit;
}

function elapsed(float $since): float
{
    return round((microtime(true) - $since) * 1000, 1);
}

function write_log(array $entry): void
{
    $entry = ['time' => gmdate('Y-m-d\TH:i:s\Z')] + $entry;
    file_put_contents('php://stderr', json_encode($entry, JSON_UNESCAPED_SLASHES) . PHP_EOL);
}

/**
 * Fixed-window counter per IP, stored in small files so every Apache worker process shares it.
 * Returns [allowed, remaining, seconds until the window resets].
 */
function rate_check(string $ip, int $limit): array
{
    $now = time();
    $window = intdiv($now, WINDOW);
    $reset = WINDOW - ($now % WINDOW);
    $dir = sys_get_temp_dir() . '/gateway-ratelimit';
    if (!is_dir($dir)) {
        @mkdir($dir, 0700, true);
    }
    $fh = fopen($dir . '/' . sha1($ip), 'c+');
    if ($fh === false) {
        return [true, $limit, $reset]; // storage problem: fail open rather than block everyone
    }
    flock($fh, LOCK_EX);
    [$savedWindow, $count] = array_map('intval', explode(' ', trim((string) stream_get_contents($fh)) ?: '0 0') + [0, 0]);
    $count = $savedWindow === $window ? $count + 1 : 1;
    ftruncate($fh, 0);
    rewind($fh);
    fwrite($fh, "$window $count");
    fflush($fh);
    flock($fh, LOCK_UN);
    fclose($fh);
    return [$count <= $limit, max(0, $limit - $count), $reset];
}

// ---------------------------------------------------------------- gateway's own endpoint
if ($path === '/gateway/health') {
    $ch = curl_init($backend . '/health');
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_TIMEOUT => 3]);
    $raw = curl_exec($ch);
    $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
    curl_close($ch);
    $up = $raw !== false && $code === 200;
    reply($up ? 200 : 503, [
        'status' => $up ? 'ok' : 'degraded',
        'gateway' => 'php ' . PHP_VERSION,
        'backend' => $up ? json_decode((string) $raw, true) : 'unreachable',
        'rate_limit_per_minute' => $limit,
    ]);
}

// ---------------------------------------------------------------- rate limit (preflights are not counted)
if ($limit > 0 && $method !== 'OPTIONS') {
    [$allowed, $remaining, $reset] = rate_check($ip, $limit);
    header('X-RateLimit-Limit: ' . $limit);
    header('X-RateLimit-Remaining: ' . $remaining);
    if (!$allowed) {
        $log['limited'] = true;
        reply(429, ['error' => 'too many requests', 'limit_per_minute' => $limit, 'retry_after' => $reset],
            ['Retry-After: ' . $reset]);
    }
}

// ---------------------------------------------------------------- body size
if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > MAX_BODY) {
    reply(413, ['error' => 'payload too large (limit 1 MB)']);
}
$body = file_get_contents('php://input');
if ($body === false || strlen($body) > MAX_BODY) {
    reply(413, ['error' => 'payload too large (limit 1 MB)']);
}

// ---------------------------------------------------------------- forward to Flask
// Only headers Flask needs are passed on (no cookies, no Host).
$forward = [
    'CONTENT_TYPE' => 'Content-Type',
    'HTTP_ACCEPT' => 'Accept',
    'HTTP_ORIGIN' => 'Origin',
    'HTTP_ACCESS_CONTROL_REQUEST_METHOD' => 'Access-Control-Request-Method',
    'HTTP_ACCESS_CONTROL_REQUEST_HEADERS' => 'Access-Control-Request-Headers',
];
$headers = [
    'X-Forwarded-For: ' . $ip,
    'X-Forwarded-Proto: ' . (!empty($_SERVER['HTTPS']) ? 'https' : 'http'),
    'X-Request-Id: ' . $requestId,
    'Expect:', // stop curl from sending "Expect: 100-continue" on larger bodies
];
foreach ($forward as $key => $name) {
    if (isset($_SERVER[$key]) && $_SERVER[$key] !== '') {
        $headers[] = $name . ': ' . $_SERVER[$key];
    }
}

// Response headers from Flask that are passed back to the browser.
$passBack = ['content-type', 'vary', 'allow'];
$ch = curl_init($backend . $uri);
curl_setopt_array($ch, [
    CURLOPT_CUSTOMREQUEST => $method,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_HTTPHEADER => $headers,
    CURLOPT_CONNECTTIMEOUT => 3,
    CURLOPT_TIMEOUT => 30,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_HEADERFUNCTION => function ($ch, string $line) use ($passBack): int {
        $parts = explode(':', $line, 2);
        if (count($parts) === 2) {
            $name = strtolower(trim($parts[0]));
            if (in_array($name, $passBack, true) || str_starts_with($name, 'access-control-')) {
                header(trim($parts[0]) . ': ' . trim($parts[1]), false);
            }
        }
        return strlen($line);
    },
]);
if ($body !== '') {
    curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
}
if ($method === 'HEAD') {
    curl_setopt($ch, CURLOPT_NOBODY, true);
}

$response = curl_exec($ch);
$errno = curl_errno($ch);
$status = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
curl_close($ch);

if ($response === false) {
    $log['curl_error'] = $errno;
    if ($errno === CURLE_OPERATION_TIMEDOUT) {
        reply(504, ['error' => 'backend timed out']);
    }
    reply(502, ['error' => 'backend unavailable']);
}

http_response_code($status);
echo $response;
write_log($log + [
    'status' => $status,
    'ms' => elapsed($started),
    'bytes_in' => strlen($body),
    'bytes_out' => strlen((string) $response),
    'by' => 'backend',
]);
