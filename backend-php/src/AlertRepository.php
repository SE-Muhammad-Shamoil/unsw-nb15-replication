<?php

declare(strict_types=1);

namespace App;

/**
 * Alerts and their status history. Output keys match the frontend's AlertItem so the Angular app can bind to it.
 *
 * @phpstan-type AlertView array<string, mixed>
 */
final class AlertRepository
{
    public const STATUSES = ['Open', 'Confirmed', 'Dismissed'];

    public function __construct(private readonly Database $db)
    {
    }

    /**
     * @param array{time: int, verdict: string, type: string, src: string, dst: string, port: int, proto: string, service: string, p: float, sbytes: float, dbytes: float, dur: float, top: list<array<string, mixed>>, reporter: string} $a
     */
    public function create(array $a): int
    {
        $pdo = $this->db->pdo();
        $pdo->beginTransaction();
        $st = $pdo->prepare('INSERT INTO alerts (created_ms, verdict, type, src, dst, port, proto, service, p, sbytes, dbytes, dur, top_json, reporter)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)');
        $st->execute([$a['time'], $a['verdict'], $a['type'], $a['src'], $a['dst'], $a['port'], $a['proto'], $a['service'],
            $a['p'], $a['sbytes'], $a['dbytes'], $a['dur'], json_encode($a['top']), $a['reporter']]);
        $id = (int) $pdo->lastInsertId();
        $h = $pdo->prepare('INSERT INTO alert_history (alert_id, at_ms, title, detail, actor) VALUES (?, ?, ?, ?, ?)');
        $h->execute([$id, $a['time'], 'Flow observed', sprintf('%s to %s:%d', $a['src'], $a['dst'], $a['port']), $a['reporter']]);
        $h->execute([$id, $a['time'] + 1, 'Scored by the model', sprintf('%.1f%% attack', $a['p'] * 100), 'model']);
        $pdo->commit();
        return $id;
    }

    /** @return AlertView|null */
    public function find(int $id): ?array
    {
        $st = $this->db->pdo()->prepare('SELECT * FROM alerts WHERE id = ?');
        $st->execute([$id]);
        $row = $st->fetch();
        if (!is_array($row)) {
            return null;
        }
        $view = $this->view($row);
        $h = $this->db->pdo()->prepare('SELECT at_ms, title, detail FROM alert_history WHERE alert_id = ? ORDER BY at_ms, id');
        $h->execute([$id]);
        $view['history'] = array_map(
            static fn (array $r): array => ['time' => (int) $r['at_ms'], 'title' => (string) $r['title'], 'desc' => (string) $r['detail']],
            $h->fetchAll()
        );
        return $view;
    }

    /**
     * @param array{status?: string, verdict?: string, type?: string, src?: string, min_p?: float, since?: int, q?: string} $f
     * @return array{alerts: list<AlertView>, total: int}
     */
    public function search(array $f, int $limit, int $offset): array
    {
        $where = [];
        $args = [];
        foreach (['status', 'verdict', 'type', 'src'] as $col) {
            if (isset($f[$col])) {
                $where[] = "$col = ?";
                $args[] = $f[$col];
            }
        }
        if (isset($f['min_p'])) {
            $where[] = 'p >= ?';
            $args[] = $f['min_p'];
        }
        if (isset($f['since'])) {
            $where[] = 'created_ms >= ?';
            $args[] = $f['since'];
        }
        if (isset($f['q'])) {
            $where[] = '(src LIKE ? ESCAPE \'\\\' OR dst LIKE ? ESCAPE \'\\\' OR type LIKE ? ESCAPE \'\\\')';
            $like = '%' . addcslashes($f['q'], '%_\\') . '%';
            array_push($args, $like, $like, $like);
        }
        $sql = $where === [] ? '' : ' WHERE ' . implode(' AND ', $where);
        $pdo = $this->db->pdo();
        $count = $pdo->prepare('SELECT COUNT(*) FROM alerts' . $sql);
        $count->execute($args);
        $total = (int) $count->fetchColumn();
        $st = $pdo->prepare('SELECT * FROM alerts' . $sql . ' ORDER BY created_ms DESC, id DESC LIMIT ' . $limit . ' OFFSET ' . $offset);
        $st->execute($args);
        $rows = array_map(fn (array $r): array => $this->view($r), $st->fetchAll());
        return ['alerts' => $rows, 'total' => $total];
    }

    public function openCount(): int
    {
        return (int) $this->db->pdo()->query("SELECT COUNT(*) FROM alerts WHERE status = 'Open'")->fetchColumn();
    }

    /** Status change plus one history row, in one transaction. */
    public function setStatus(int $id, string $status, string $actor): void
    {
        $pdo = $this->db->pdo();
        $pdo->beginTransaction();
        $pdo->prepare('UPDATE alerts SET status = ?, assignee = ? WHERE id = ?')->execute([$status, $actor, $id]);
        $pdo->prepare('INSERT INTO alert_history (alert_id, at_ms, title, detail, actor) VALUES (?, ?, ?, ?, ?)')
            ->execute([$id, (int) (microtime(true) * 1000), 'Marked ' . strtolower($status), 'By ' . $actor . '.', $actor]);
        $pdo->commit();
    }

    public function setNotes(int $id, string $notes, string $actor): void
    {
        $pdo = $this->db->pdo();
        $pdo->beginTransaction();
        $pdo->prepare('UPDATE alerts SET notes = ? WHERE id = ?')->execute([$notes, $id]);
        $pdo->prepare('INSERT INTO alert_history (alert_id, at_ms, title, detail, actor) VALUES (?, ?, ?, ?, ?)')
            ->execute([$id, (int) (microtime(true) * 1000), 'Notes updated', 'By ' . $actor . '.', $actor]);
        $pdo->commit();
    }

    /** @return int number of Open alerts for this source */
    public function openCountForSource(string $src): int
    {
        $st = $this->db->pdo()->prepare("SELECT COUNT(*) FROM alerts WHERE src = ? AND status = 'Open'");
        $st->execute([$src]);
        return (int) $st->fetchColumn();
    }

    /**
     * @param array<string, mixed> $r
     * @return AlertView
     */
    private function view(array $r): array
    {
        $top = json_decode((string) $r['top_json'], true);
        return [
            'id' => (int) $r['id'],
            'time' => (int) $r['created_ms'],
            'verdict' => (string) $r['verdict'],
            'type' => (string) $r['type'],
            'src' => (string) $r['src'],
            'dst' => (string) $r['dst'],
            'port' => (int) $r['port'],
            'proto' => (string) $r['proto'],
            'service' => (string) $r['service'],
            'p' => (float) $r['p'],
            'sbytes' => (float) $r['sbytes'],
            'dbytes' => (float) $r['dbytes'],
            'dur' => (float) $r['dur'],
            'status' => (string) $r['status'],
            'assignee' => $r['assignee'] === null ? null : (string) $r['assignee'],
            'top' => is_array($top) ? $top : [],
            'history' => [],
            'notes' => (string) $r['notes'],
        ];
    }
}
