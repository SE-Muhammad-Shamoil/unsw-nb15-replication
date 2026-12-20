<?php

declare(strict_types=1);

namespace App;

/**
 * Front controller logic.
 *
 *   /gateway/health        own health endpoint (PHP + ML service), unchanged from the first gateway
 *   /api/...               the PHP API (sessions, alerts, prevention records, predict/ingest orchestration)
 *   anything else          forwarded unchanged to the Flask ML service (the old gateway behaviour, kept until
 *                          the frontend uses /api/predict)
 *
 * For every request: X-Request-Id, one JSON log line, per-IP rate limit, 1 MB body limit, CORS for configured origins.
 *
 * @phpstan-import-type SessionUser from Auth
 */
final class Kernel
{
    public const MAX_BODY = 1024 * 1024;
    private const PUBLIC = 'public';
    private const USER = 'user';
    private const ANALYST = 'analyst';
    private const INGEST = 'ingest';

    private float $started;
    /** @var array<string, mixed> */
    private array $log = [];

    public function __construct(private readonly Config $config)
    {
        $this->started = microtime(true);
    }

    public function run(): void
    {
        $server = $_SERVER;
        $request = Request::fromGlobals($server, '');
        $this->log = ['id' => $request->id, 'ip' => $request->ip, 'method' => $request->method, 'path' => $request->path];
        header('X-Gateway: php');
        header('X-Request-Id: ' . $request->id);
        try {
            $this->handle($request);
        } catch (HttpException $e) {
            $this->emit($request, $this->errorResponse($e), 'gateway');
        } catch (\Throwable $e) {
            Logger::write($this->log + ['error' => get_class($e), 'message' => $e->getMessage(), 'file' => basename($e->getFile()) . ':' . $e->getLine()]);
            $this->emit($request, Response::json(['error' => 'internal error', 'request_id' => $request->id], 500), 'gateway');
        }
    }

    private function errorResponse(HttpException $e): Response
    {
        $r = Response::json(['error' => $e->getMessage()] + $e->extra, $e->status);
        $r->headers = $e->headers;
        return $r;
    }

    private function handle(Request $request): void
    {
        $path = $request->path;
        if ($path === '/gateway/health') {
            $this->gatewayHealth($request);
            return;
        }
        $isApi = $path === '/api' || str_starts_with($path, '/api/');
        if ($request->method === 'OPTIONS' && $isApi) {
            $this->emit($request, $this->preflight($request), 'api');
            return;
        }
        if ($this->config->rateLimit > 0 && $request->method !== 'OPTIONS' && $path !== '/api/health') {
            [$allowed, $remaining, $reset] = RateLimiter::check($request->ip, $this->config->rateLimit);
            header('X-RateLimit-Limit: ' . $this->config->rateLimit);
            header('X-RateLimit-Remaining: ' . $remaining);
            if (!$allowed) {
                $this->log['limited'] = true;
                throw new HttpException(429, 'too many requests', ['limit_per_minute' => $this->config->rateLimit, 'retry_after' => $reset], ['Retry-After: ' . $reset]);
            }
        }
        if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > self::MAX_BODY) {
            throw new HttpException(413, 'payload too large (limit 1 MB)');
        }
        $body = file_get_contents('php://input');
        if ($body === false || strlen($body) > self::MAX_BODY) {
            throw new HttpException(413, 'payload too large (limit 1 MB)');
        }
        $request = new Request($request->method, $request->path, $request->query, $request->headers, $body, $request->ip, $request->id, $request->uri);
        if ($isApi) {
            $this->emit($request, $this->dispatch($request), 'api');
            return;
        }
        $this->proxy($request);
    }

    // ---------------------------------------------------------------- API
    /** @return list<array{0: string, 1: string, 2: string, 3: string}> method, pattern, level, handler method */
    private function routes(): array
    {
        return [
            ['GET', '/api/health', self::PUBLIC, 'health'],
            ['POST', '/api/auth/login', self::PUBLIC, 'login'],
            ['POST', '/api/auth/logout', self::PUBLIC, 'logout'],
            ['GET', '/api/auth/me', self::USER, 'me'],
            ['POST', '/api/predict', self::PUBLIC, 'predict'],
            ['POST', '/api/ingest', self::INGEST, 'ingest'],
            ['GET', '/api/alerts', self::USER, 'alertList'],
            ['GET', '/api/alerts/{id}', self::USER, 'alertGet'],
            ['PATCH', '/api/alerts/{id}', self::ANALYST, 'alertPatch'],
            ['GET', '/api/incidents', self::USER, 'incidents'],
            ['GET', '/api/actions', self::USER, 'actions'],
            ['GET', '/api/suggestions', self::USER, 'suggestions'],
            ['PUT', '/api/prevention/mode', self::ANALYST, 'setMode'],
            ['POST', '/api/actions/{id}/undo', self::ANALYST, 'undo'],
            ['POST', '/api/actions/{id}/redo', self::ANALYST, 'redo'],
            ['POST', '/api/suggestions/{id}/approve', self::ANALYST, 'approve'],
            ['POST', '/api/suggestions/{id}/dismiss', self::ANALYST, 'dismiss'],
        ];
    }

    private function dispatch(Request $request): Response
    {
        $allow = [];
        foreach ($this->routes() as [$method, $pattern, $level, $handler]) {
            $regex = '#^' . preg_replace('#\{(\w+)\}#', '(?P<$1>\d+)', $pattern) . '$#';
            if (preg_match($regex, $request->path, $m) !== 1) {
                continue;
            }
            if ($method !== $request->method && !($method === 'GET' && $request->method === 'HEAD')) {
                $allow[] = $method;
                continue;
            }
            /** @var array<string, string> $params */
            $params = array_filter($m, 'is_string', ARRAY_FILTER_USE_KEY);
            $db = new Database($this->config);
            $users = new UserRepository($db);
            $auth = new Auth($this->config, $users);
            $user = $this->authorise($request, $level, $auth);
            $alerts = new AlertRepository($db);
            $store = new PreventionStore($db);
            $controllers = new Controllers(
                $this->config, $db, $auth, $users, $alerts, $store,
                new RuleStubEngine($this->config, $alerts, $store), new MlClient($this->config, $request->id)
            );
            $this->log['route'] = $pattern;
            if ($user !== null) {
                $this->log['user'] = $user['username'];
            }
            /** @var callable(Request, array<string, string>, SessionUser|null): Response $call */
            $call = [$controllers, $handler];
            return $call($request, $params, $user);
        }
        if ($allow !== []) {
            throw new HttpException(405, 'method not allowed', [], ['Allow: ' . implode(', ', array_unique($allow))]);
        }
        throw new HttpException(404, 'not found');
    }

    /**
     * Sign-in, role and CSRF checks for a route.
     *
     * @return SessionUser|null
     */
    private function authorise(Request $request, string $level, Auth $auth): ?array
    {
        $changes = !in_array($request->method, ['GET', 'HEAD'], true);
        $origin = $request->origin();
        if ($changes && $origin !== '' && !in_array($origin, $this->config->origins, true)) {
            throw new HttpException(403, 'origin not allowed');
        }
        if ($level === self::PUBLIC) {
            return null;
        }
        if ($level === self::INGEST && $request->header('x-ingest-key') !== '') {
            if ($this->config->ingestKey === '' || !hash_equals($this->config->ingestKey, $request->header('x-ingest-key'))) {
                throw new HttpException(401, 'invalid ingest key');
            }
            return null; // capture agent: no session, no CSRF
        }
        $user = $auth->user();
        if ($user === null) {
            throw new HttpException(401, 'sign in required');
        }
        if (($level === self::ANALYST || $level === self::INGEST) && $user['role'] !== 'analyst') {
            throw new HttpException(403, 'analyst role required');
        }
        if ($changes && !$auth->csrfValid($request)) {
            throw new HttpException(403, 'missing or wrong CSRF token (send the csrf_token from /api/auth/me in X-CSRF-Token)');
        }
        return $user;
    }

    private function preflight(Request $request): Response
    {
        $r = new Response(204);
        $r->headers[] = 'Access-Control-Allow-Methods: GET, POST, PUT, PATCH, OPTIONS';
        $r->headers[] = 'Access-Control-Allow-Headers: Content-Type, X-CSRF-Token, X-Request-Id, X-Ingest-Key';
        $r->headers[] = 'Access-Control-Max-Age: 600';
        return $r;
    }

    // ---------------------------------------------------------------- output
    private function emit(Request $request, Response $response, string $by): void
    {
        http_response_code($response->status);
        $origin = $request->origin();
        if ($origin !== '' && in_array($origin, $this->config->origins, true)) {
            header('Access-Control-Allow-Origin: ' . $origin);
            header('Access-Control-Allow-Credentials: true');
            header('Access-Control-Expose-Headers: X-Request-Id, Retry-After, X-RateLimit-Remaining');
            header('Vary: Origin');
        }
        foreach ($response->headers as $line) {
            header($line);
        }
        $out = '';
        if ($response->data !== null) {
            header('Content-Type: application/json');
            header('Cache-Control: no-store');
            $out = (string) json_encode($response->data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
            if ($request->method !== 'HEAD') {
                echo $out;
            }
        }
        Logger::write($this->log + ['status' => $response->status, 'ms' => round((microtime(true) - $this->started) * 1000, 1), 'bytes_out' => strlen($out), 'by' => $by]);
    }

    private function gatewayHealth(Request $request): void
    {
        $up = false;
        $info = null;
        try {
            $res = (new MlClient($this->config, $request->id))->request('GET', '/health', null, 3);
            $up = $res['status'] === 200;
            $info = $res['data'];
        } catch (HttpException) {
        }
        $this->emit($request, Response::json([
            'status' => $up ? 'ok' : 'degraded',
            'gateway' => 'php ' . PHP_VERSION,
            'backend' => $up ? $info : 'unreachable',
            'rate_limit_per_minute' => $this->config->rateLimit,
        ], $up ? 200 : 503), 'gateway');
    }

    /** Forward everything else to Flask unchanged (method, path, query, JSON body). No cookies and no Host are passed on. */
    private function proxy(Request $request): void
    {
        $forward = [
            'content-type' => 'Content-Type',
            'accept' => 'Accept',
            'origin' => 'Origin',
            'access-control-request-method' => 'Access-Control-Request-Method',
            'access-control-request-headers' => 'Access-Control-Request-Headers',
        ];
        $headers = [
            'X-Forwarded-For: ' . $request->ip,
            'X-Forwarded-Proto: ' . (!empty($_SERVER['HTTPS']) ? 'https' : 'http'),
            'X-Request-Id: ' . $request->id,
            'Expect:',
        ];
        foreach ($forward as $key => $name) {
            if ($request->header($key) !== '') {
                $headers[] = $name . ': ' . $request->header($key);
            }
        }
        $passBack = ['content-type', 'vary', 'allow'];
        $ch = curl_init($this->config->mlUrl . $request->uri);
        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST => $request->method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_HTTPHEADER => $headers,
            CURLOPT_CONNECTTIMEOUT => 3,
            CURLOPT_TIMEOUT => 30,
            CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_HEADERFUNCTION => static function ($c, string $line) use ($passBack): int {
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
        if ($request->body !== '') {
            curl_setopt($ch, CURLOPT_POSTFIELDS, $request->body);
        }
        if ($request->method === 'HEAD') {
            curl_setopt($ch, CURLOPT_NOBODY, true);
        }
        $response = curl_exec($ch);
        $errno = curl_errno($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
        if (!is_string($response)) {
            $this->log['curl_error'] = $errno;
            throw new HttpException($errno === CURLE_OPERATION_TIMEDOUT ? 504 : 502, $errno === CURLE_OPERATION_TIMEDOUT ? 'backend timed out' : 'backend unavailable');
        }
        http_response_code($status);
        echo $response;
        Logger::write($this->log + [
            'status' => $status, 'ms' => round((microtime(true) - $this->started) * 1000, 1),
            'bytes_in' => strlen($request->body), 'bytes_out' => strlen($response), 'by' => 'backend',
        ]);
    }
}
