<?php

declare(strict_types=1);

namespace App;

/**
 * Handlers for /api/*. Every method takes the Request, the matched path parameters and the signed-in user
 * (null for public routes and for ingest by API key) and returns a Response or throws HttpException.
 *
 * @phpstan-import-type SessionUser from Auth
 */
final class Controllers
{
    public function __construct(
        private readonly Config $config,
        private readonly Database $db,
        private readonly Auth $auth,
        private readonly UserRepository $users,
        private readonly AlertRepository $alerts,
        private readonly PreventionStore $prevention,
        private readonly PreventionEngine $engine,
        private readonly MlClient $ml,
    ) {
    }

    // ------------------------------------------------------------------ health
    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function health(Request $r, array $p, ?array $u): Response
    {
        $dbOk = $this->db->ping();
        $mlStatus = 'unreachable';
        $model = null;
        try {
            $res = $this->ml->request('GET', '/health', null, 3);
            if ($res['status'] === 200 && is_array($res['data'])) {
                $mlStatus = 'ok';
                $model = $res['data']['model_version'] ?? null;
            }
        } catch (HttpException) {
        }
        $ok = $dbOk && $mlStatus === 'ok';
        return Response::json([
            'status' => $ok ? 'ok' : 'degraded',
            'php' => PHP_VERSION,
            'database' => $dbOk ? 'ok' : 'down',
            'ml_service' => $mlStatus,
            'model_version' => $model,
        ], $dbOk ? 200 : 503);
    }

    // ------------------------------------------------------------------ auth
    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function login(Request $r, array $p, ?array $u): Response
    {
        if ($this->users->recentFailures($r->ip, 300) >= 8) {
            throw new HttpException(429, 'too many failed sign-in attempts, try again in a few minutes', ['retry_after' => 300], ['Retry-After: 300']);
        }
        $body = $r->jsonObject();
        $username = $body['username'] ?? null;
        $password = $body['password'] ?? null;
        if (!is_string($username) || !is_string($password) || $username === '' || $password === '' || strlen($username) > 64 || strlen($password) > 256) {
            throw new HttpException(400, 'username and password are required');
        }
        $row = $this->users->findByUsername(trim($username));
        // verify against a dummy hash for unknown users so both cases take about the same time
        $hash = $row !== null ? $row['password_hash'] : '$2y$12$CwTycUXWue0Thq9StjUM0uJ8gXcQZ6N2pI8mE5mXvKq7y3u9Z0Qe2';
        $valid = password_verify($password, $hash);
        if ($row === null || !$valid) {
            $this->users->recordFailure($r->ip);
            throw new HttpException(401, 'The username or password is wrong.');
        }
        $this->users->clearFailures($r->ip);
        $user = $this->auth->login($row);
        return Response::json(['user' => $user, 'csrf_token' => $this->auth->csrfToken()]);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function logout(Request $r, array $p, ?array $u): Response
    {
        $this->auth->logout();
        return new Response(204);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function me(Request $r, array $p, ?array $u): Response
    {
        return Response::json(['user' => $u, 'csrf_token' => $this->auth->csrfToken()]);
    }

    // ------------------------------------------------------------------ predict / ingest
    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function predict(Request $r, array $p, ?array $u): Response
    {
        $body = $r->jsonObject();
        $engine = $r->queryString('engine') ?? 'light';
        if (!in_array($engine, ['light', 'heavy'], true)) {
            throw new HttpException(400, "engine must be 'light' or 'heavy'");
        }
        if (array_key_exists('flows', $body)) {
            $flows = $body['flows'];
            if (!is_array($flows) || $flows === [] || !array_is_list($flows)) {
                throw new HttpException(400, 'flows must be a non-empty list');
            }
            if (count($flows) > 500) {
                throw new HttpException(400, 'at most 500 flows per request');
            }
            $payload = ['flows' => array_map(static fn (mixed $f): array => FlowValidator::check($f), $flows)];
        } else {
            $payload = FlowValidator::check($body);
        }
        $res = $this->ml->request('POST', '/predict?engine=' . $engine, $payload);
        $data = is_array($res['data']) ? $res['data'] : ['error' => 'unexpected answer from the ML service'];
        return Response::json($data, $res['status'] >= 100 ? $res['status'] : 502);
    }

    /**
     * Body: {"source": "agent-1", "flows": [{"flow": {...41 features...}, "src": "10.0.0.5", "dst": "10.0.0.9", "port": 443, "time": ms, "label": "DoS"}]}
     * or a single item without the list. Items scoring at or above the review band become alerts.
     *
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function ingest(Request $r, array $p, ?array $u): Response
    {
        $body = $r->jsonObject();
        $reporter = $u['username'] ?? 'agent';
        $source = $body['source'] ?? $reporter;
        if (!is_string($source) || preg_match('/^[0-9A-Za-z.:_-]{1,64}$/', $source) !== 1) {
            throw new HttpException(400, 'source must be 1-64 characters: letters, digits, . : _ -');
        }
        $items = array_key_exists('flows', $body) ? $body['flows'] : [$body];
        if (!is_array($items) || $items === [] || !array_is_list($items)) {
            throw new HttpException(400, 'flows must be a non-empty list');
        }
        if (count($items) > 100) {
            throw new HttpException(400, 'at most 100 flows per request');
        }
        $parsed = [];
        foreach ($items as $i => $item) {
            if (!is_array($item) || !array_key_exists('flow', $item)) {
                throw new HttpException(400, "flows[$i] needs a \"flow\" object");
            }
            $parsed[] = [
                'flow' => FlowValidator::check($item['flow'], "flows[$i].flow"),
                'src' => self::address($item['src'] ?? $source, "flows[$i].src"),
                'dst' => self::address($item['dst'] ?? 'unknown', "flows[$i].dst"),
                'port' => self::port($item['port'] ?? 0, "flows[$i].port"),
                'time' => is_int($item['time'] ?? null) && $item['time'] > 0 ? $item['time'] : (int) (microtime(true) * 1000),
                'label' => is_string($item['label'] ?? null) && $item['label'] !== '' ? substr($item['label'], 0, 32) : 'Not classified',
            ];
        }
        $batch = $this->ml->request('POST', '/predict', ['flows' => array_column($parsed, 'flow')]);
        $results = is_array($batch['data']) ? ($batch['data']['results'] ?? null) : null;
        if ($batch['status'] !== 200 || !is_array($results) || count($results) !== count($parsed)) {
            $data = is_array($batch['data']) ? $batch['data'] : ['error' => 'unexpected answer from the ML service'];
            return Response::json($data, $batch['status'] >= 400 ? $batch['status'] : 502);
        }
        $out = [];
        $stored = 0;
        foreach ($parsed as $i => $item) {
            $prob = (float) ($results[$i]['probability'] ?? 0.0);
            $verdict = $prob >= $this->config->bandHigh ? 'attack' : ($prob >= $this->config->bandLow ? 'review' : 'normal');
            $alertId = null;
            if ($verdict !== 'normal') {
                $alertId = $this->alerts->create([
                    'time' => $item['time'], 'verdict' => $verdict, 'type' => $item['label'],
                    'src' => $item['src'], 'dst' => $item['dst'], 'port' => $item['port'],
                    'proto' => (string) ($item['flow']['proto'] ?? '-'), 'service' => (string) ($item['flow']['service'] ?? '-'),
                    'p' => $prob, 'sbytes' => (float) ($item['flow']['sbytes'] ?? 0), 'dbytes' => (float) ($item['flow']['dbytes'] ?? 0),
                    'dur' => (float) ($item['flow']['dur'] ?? 0), 'top' => $this->contributions($item['flow']), 'reporter' => $reporter,
                ]);
                $this->engine->onAlert($item['src']);
                $stored++;
            }
            $out[] = ['probability' => $prob, 'verdict' => $verdict, 'alert_id' => $alertId];
        }
        return Response::json(['results' => $out, 'stored' => $stored], 201);
    }

    /**
     * @param array<string, int|float|string> $flow
     * @return list<array<string, mixed>>
     */
    private function contributions(array $flow): array
    {
        try {
            $res = $this->ml->request('POST', '/predict?engine=light', $flow, 10);
        } catch (HttpException) {
            return []; // an alert without explanations is better than losing the alert
        }
        $top = is_array($res['data']) ? ($res['data']['top_contributions'] ?? []) : [];
        return is_array($top) ? array_values(array_filter($top, 'is_array')) : [];
    }

    private static function address(mixed $v, string $label): string
    {
        if (!is_string($v) || preg_match('/^[0-9A-Za-z.:_-]{1,64}$/', $v) !== 1) {
            throw new HttpException(400, "$label must be 1-64 characters: letters, digits, . : _ -");
        }
        return $v;
    }

    private static function port(mixed $v, string $label): int
    {
        if (!is_int($v) || $v < 0 || $v > 65535) {
            throw new HttpException(400, "$label must be an integer from 0 to 65535");
        }
        return $v;
    }

    // ------------------------------------------------------------------ alerts
    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function alertList(Request $r, array $p, ?array $u): Response
    {
        $f = [];
        foreach (['status' => AlertRepository::STATUSES, 'verdict' => ['attack', 'review']] as $key => $allowed) {
            $v = $r->queryString($key);
            if ($v !== null) {
                if (!in_array($v, $allowed, true)) {
                    throw new HttpException(400, "$key must be one of: " . implode(', ', $allowed));
                }
                $f[$key] = $v;
            }
        }
        foreach (['type', 'src', 'q'] as $key) {
            $v = $r->queryString($key);
            if ($v !== null) {
                $f[$key] = substr($v, 0, 64);
            }
        }
        $minP = $r->queryString('min_p');
        if ($minP !== null) {
            if (!is_numeric($minP) || (float) $minP < 0 || (float) $minP > 1) {
                throw new HttpException(400, 'min_p must be a number from 0 to 1');
            }
            $f['min_p'] = (float) $minP;
        }
        $since = $r->queryString('since');
        if ($since !== null) {
            if (ctype_digit($since) === false) {
                throw new HttpException(400, 'since must be a time in milliseconds');
            }
            $f['since'] = (int) $since;
        }
        $limit = self::intParam($r, 'limit', 50, 1, 200);
        $offset = self::intParam($r, 'offset', 0, 0, 1_000_000);
        $res = $this->alerts->search($f, $limit, $offset);
        return Response::json($res + ['limit' => $limit, 'offset' => $offset, 'open_count' => $this->alerts->openCount()]);
    }

    private static function intParam(Request $r, string $key, int $default, int $min, int $max): int
    {
        $v = $r->queryString($key);
        if ($v === null) {
            return $default;
        }
        if (!ctype_digit($v) || (int) $v < $min || (int) $v > $max) {
            throw new HttpException(400, "$key must be an integer from $min to $max");
        }
        return (int) $v;
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function alertGet(Request $r, array $p, ?array $u): Response
    {
        $alert = $this->alerts->find((int) $p['id']);
        if ($alert === null) {
            throw new HttpException(404, 'alert not found');
        }
        return Response::json($alert);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function alertPatch(Request $r, array $p, ?array $u): Response
    {
        $id = (int) $p['id'];
        $body = $r->jsonObject();
        $unknown = array_diff(array_keys($body), ['status', 'notes']);
        if ($unknown !== [] || $body === []) {
            throw new HttpException(400, 'body may contain only "status" and/or "notes"');
        }
        if (array_key_exists('status', $body) && (!is_string($body['status']) || !in_array($body['status'], AlertRepository::STATUSES, true))) {
            throw new HttpException(400, 'status must be one of: ' . implode(', ', AlertRepository::STATUSES));
        }
        if (array_key_exists('notes', $body) && (!is_string($body['notes']) || strlen($body['notes']) > 4000)) {
            throw new HttpException(400, 'notes must be text of at most 4000 characters');
        }
        $current = $this->alerts->find($id);
        if ($current === null) {
            throw new HttpException(404, 'alert not found');
        }
        $actor = $u['username'] ?? 'unknown';
        if (isset($body['status']) && $body['status'] !== $current['status']) {
            $this->alerts->setStatus($id, (string) $body['status'], $actor);
        }
        if (isset($body['notes']) && $body['notes'] !== $current['notes']) {
            $this->alerts->setNotes($id, (string) $body['notes'], $actor);
        }
        return Response::json((array) $this->alerts->find($id));
    }

    // ------------------------------------------------------------------ prevention (thin records, no engine yet)
    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function incidents(Request $r, array $p, ?array $u): Response
    {
        return Response::json(['incidents' => $this->prevention->incidents()]);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function actions(Request $r, array $p, ?array $u): Response
    {
        return Response::json(['actions' => $this->prevention->actions(), 'enforcement' => $this->prevention->mode(), 'connected' => false]);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function suggestions(Request $r, array $p, ?array $u): Response
    {
        return Response::json(['suggestions' => $this->prevention->pendingSuggestions()]);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function setMode(Request $r, array $p, ?array $u): Response
    {
        $mode = $r->jsonObject()['enforcement'] ?? null;
        if ($mode !== 'dry' && $mode !== 'enforce') {
            throw new HttpException(400, 'enforcement must be "dry" or "enforce"');
        }
        $this->prevention->setMode($mode);
        return Response::json(['enforcement' => $mode, 'connected' => false]);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function undo(Request $r, array $p, ?array $u): Response
    {
        return $this->toggle((int) $p['id'], true, $u);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function redo(Request $r, array $p, ?array $u): Response
    {
        return $this->toggle((int) $p['id'], false, $u);
    }

    /** @param SessionUser|null $u */
    private function toggle(int $id, bool $undone, ?array $u): Response
    {
        if ($this->prevention->action($id) === null) {
            throw new HttpException(404, 'action not found');
        }
        $this->prevention->setUndone($id, $undone, $u['username'] ?? 'unknown');
        return Response::json((array) $this->prevention->action($id));
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function approve(Request $r, array $p, ?array $u): Response
    {
        $s = $this->pendingSuggestion((int) $p['id']);
        $actor = $u['username'] ?? 'unknown';
        $this->prevention->decideSuggestion($s['id'], 'approved', $actor);
        $action = $this->prevention->createAction($s['id'], $s['src'], $s['step'], $this->config->actionTtlSeconds, $actor);
        return Response::json($action, 201);
    }

    /**
     * @param array<string, string> $p
     * @param SessionUser|null $u
     */
    public function dismiss(Request $r, array $p, ?array $u): Response
    {
        $s = $this->pendingSuggestion((int) $p['id']);
        $this->prevention->decideSuggestion($s['id'], 'dismissed', $u['username'] ?? 'unknown');
        return Response::json(['id' => $s['id'], 'status' => 'dismissed']);
    }

    /** @return array{id: int, src: string, step: string, status: string} */
    private function pendingSuggestion(int $id): array
    {
        $s = $this->prevention->suggestion($id);
        if ($s === null) {
            throw new HttpException(404, 'suggestion not found');
        }
        if ($s['status'] !== 'pending') {
            throw new HttpException(409, 'suggestion was already ' . $s['status']);
        }
        return $s;
    }
}
