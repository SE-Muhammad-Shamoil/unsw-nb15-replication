<?php

declare(strict_types=1);

namespace App;

/**
 * Thin storage for the Prevention console: suggestions, response actions (with TTL), incidents and the
 * enforcement mode. There is NO engine behind it yet: nothing is blocked anywhere. The real prevention
 * engine (Phase 5) will implement {@see PreventionEngine} and decide what to suggest; this class only
 * stores and serves records. Output keys match the frontend's ResponseAction / Suggestion / Incident.
 */
final class PreventionStore
{
    public function __construct(private readonly Database $db)
    {
    }

    public function mode(): string
    {
        $v = $this->db->pdo()->query("SELECT value FROM settings WHERE key = 'enforcement'")->fetchColumn();
        return $v === 'enforce' ? 'enforce' : 'dry';
    }

    public function setMode(string $mode): void
    {
        $this->db->pdo()->prepare("INSERT INTO settings (key, value) VALUES ('enforcement', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
            ->execute([$mode]);
    }

    public function addSuggestion(string $src, string $step, string $reason, float $confidence): int
    {
        $pdo = $this->db->pdo();
        $pdo->prepare('INSERT INTO suggestions (src, step, reason, confidence, created_ms) VALUES (?, ?, ?, ?, ?)')
            ->execute([$src, $step, $reason, $confidence, (int) (microtime(true) * 1000)]);
        return (int) $pdo->lastInsertId();
    }

    public function hasPendingSuggestion(string $src, string $step): bool
    {
        $st = $this->db->pdo()->prepare("SELECT COUNT(*) FROM suggestions WHERE src = ? AND step = ? AND status = 'pending'");
        $st->execute([$src, $step]);
        return (int) $st->fetchColumn() > 0;
    }

    /** @return list<array{id: int, src: string, step: string, reason: string, confidence: float}> */
    public function pendingSuggestions(): array
    {
        $rows = $this->db->pdo()->query("SELECT id, src, step, reason, confidence FROM suggestions WHERE status = 'pending' ORDER BY confidence DESC, id")->fetchAll();
        return array_map(static fn (array $r): array => [
            'id' => (int) $r['id'], 'src' => (string) $r['src'], 'step' => (string) $r['step'],
            'reason' => (string) $r['reason'], 'confidence' => (float) $r['confidence'],
        ], $rows);
    }

    /** @return array{id: int, src: string, step: string, status: string}|null */
    public function suggestion(int $id): ?array
    {
        $st = $this->db->pdo()->prepare('SELECT id, src, step, status FROM suggestions WHERE id = ?');
        $st->execute([$id]);
        $r = $st->fetch();
        return is_array($r) ? ['id' => (int) $r['id'], 'src' => (string) $r['src'], 'step' => (string) $r['step'], 'status' => (string) $r['status']] : null;
    }

    public function decideSuggestion(int $id, string $status, string $actor): void
    {
        $this->db->pdo()->prepare('UPDATE suggestions SET status = ?, decided_ms = ?, decided_by = ? WHERE id = ?')
            ->execute([$status, (int) (microtime(true) * 1000), $actor, $id]);
    }

    /** @return array<string, mixed> */
    public function createAction(int $suggestionId, string $src, string $action, int $ttlSeconds, string $actor): array
    {
        $pdo = $this->db->pdo();
        $pdo->prepare('INSERT INTO actions (suggestion_id, src, action, target, mode, started_ms, ttl_ms, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
            ->execute([$suggestionId, $src, $action, $src, $this->mode(), (int) (microtime(true) * 1000), $ttlSeconds * 1000, $actor]);
        $action = $this->action((int) $pdo->lastInsertId());
        assert($action !== null);
        return $action;
    }

    /** @return list<array<string, mixed>> */
    public function actions(): array
    {
        $rows = $this->db->pdo()->query('SELECT * FROM actions ORDER BY started_ms DESC, id DESC LIMIT 200')->fetchAll();
        return array_map(fn (array $r): array => $this->actionView($r), $rows);
    }

    /** @return array<string, mixed>|null */
    public function action(int $id): ?array
    {
        $st = $this->db->pdo()->prepare('SELECT * FROM actions WHERE id = ?');
        $st->execute([$id]);
        $r = $st->fetch();
        return is_array($r) ? $this->actionView($r) : null;
    }

    public function setUndone(int $id, bool $undone, string $actor): void
    {
        if ($undone) {
            $this->db->pdo()->prepare('UPDATE actions SET undone = 1, undone_by = ? WHERE id = ?')->execute([$actor, $id]);
        } else {
            $this->db->pdo()->prepare('UPDATE actions SET undone = 0, undone_by = NULL, started_ms = ? WHERE id = ?')
                ->execute([(int) (microtime(true) * 1000), $id]);
        }
    }

    /**
     * Incidents are derived from alerts: one per source with at least one non-dismissed alert.
     *
     * @return list<array<string, mixed>>
     */
    public function incidents(): array
    {
        $pdo = $this->db->pdo();
        $rows = $pdo->query("SELECT src, COUNT(*) AS n, MIN(created_ms) AS first_ms, MAX(created_ms) AS last_ms,
                SUM(verdict = 'attack') AS attacks, MAX(dst || ':' || port) AS target
            FROM alerts WHERE status != 'Dismissed' GROUP BY src ORDER BY last_ms DESC LIMIT 100")->fetchAll();
        $typeSt = $pdo->prepare("SELECT type FROM alerts WHERE src = ? AND status != 'Dismissed' ORDER BY created_ms DESC, id DESC LIMIT 1");
        $out = [];
        foreach ($rows as $r) {
            $typeSt->execute([$r['src']]);
            $n = (int) $r['n'];
            $first = (int) $r['first_ms'];
            $out[] = [
                'src' => (string) $r['src'],
                'verdict' => (int) $r['attacks'] > 0 ? 'attack' : 'review',
                'type' => (string) ($typeSt->fetchColumn() ?: 'Not classified'),
                'flows' => $n,
                'lastSeen' => (int) $r['last_ms'],
                'timeline' => [
                    ['time' => $first, 'title' => 'Flow observed', 'desc' => sprintf('%s to %s, first flagged flow', $r['src'], $r['target'])],
                    ['time' => $first + 1, 'title' => 'Scored by the model', 'desc' => sprintf('%d flagged flow%s from this source', $n, $n === 1 ? '' : 's')],
                    ['time' => (int) $r['last_ms'], 'title' => 'Waiting for an analyst', 'desc' => 'Approve or dismiss the suggested steps.'],
                ],
            ];
        }
        return $out;
    }

    /**
     * @param array<string, mixed> $r
     * @return array<string, mixed>
     */
    private function actionView(array $r): array
    {
        $started = (int) $r['started_ms'];
        $ttl = (int) $r['ttl_ms'];
        $undone = (int) $r['undone'] === 1;
        $status = $undone ? 'Undone' : ((int) (microtime(true) * 1000) >= $started + $ttl ? 'Expired' : ($r['mode'] === 'enforce' ? 'Active' : 'Simulated'));
        return [
            'id' => (int) $r['id'], 'src' => (string) $r['src'], 'action' => (string) $r['action'], 'target' => (string) $r['target'],
            'status' => $status, 'startedAt' => $started, 'ttlMs' => $ttl, 'undone' => $undone,
        ];
    }
}
