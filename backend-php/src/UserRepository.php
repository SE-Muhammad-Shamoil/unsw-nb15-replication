<?php

declare(strict_types=1);

namespace App;

/** @phpstan-type UserRow array{id: int, username: string, name: string, role: string, password_hash: string} */
final class UserRepository
{
    public function __construct(private readonly Database $db)
    {
    }

    /** @return UserRow|null */
    public function findByUsername(string $username): ?array
    {
        $st = $this->db->pdo()->prepare('SELECT id, username, name, role, password_hash FROM users WHERE username = ?');
        $st->execute([$username]);
        $row = $st->fetch();
        return is_array($row) ? $this->cast($row) : null;
    }

    /** @return UserRow|null */
    public function find(int $id): ?array
    {
        $st = $this->db->pdo()->prepare('SELECT id, username, name, role, password_hash FROM users WHERE id = ?');
        $st->execute([$id]);
        $row = $st->fetch();
        return is_array($row) ? $this->cast($row) : null;
    }

    public function recentFailures(string $ip, int $sinceSeconds): int
    {
        $st = $this->db->pdo()->prepare('SELECT COUNT(*) FROM login_failures WHERE ip = ? AND at_s > ?');
        $st->execute([$ip, time() - $sinceSeconds]);
        return (int) $st->fetchColumn();
    }

    public function recordFailure(string $ip): void
    {
        $pdo = $this->db->pdo();
        $pdo->prepare('INSERT INTO login_failures (ip, at_s) VALUES (?, ?)')->execute([$ip, time()]);
        $pdo->prepare('DELETE FROM login_failures WHERE at_s < ?')->execute([time() - 3600]);
    }

    public function clearFailures(string $ip): void
    {
        $this->db->pdo()->prepare('DELETE FROM login_failures WHERE ip = ?')->execute([$ip]);
    }

    /**
     * @param array<string, mixed> $row
     * @return UserRow
     */
    private function cast(array $row): array
    {
        return [
            'id' => (int) $row['id'],
            'username' => (string) $row['username'],
            'name' => (string) $row['name'],
            'role' => (string) $row['role'],
            'password_hash' => (string) $row['password_hash'],
        ];
    }
}
