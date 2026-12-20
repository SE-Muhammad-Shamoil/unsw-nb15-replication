<?php

declare(strict_types=1);

namespace Tests\Api;

final class AlertsTest extends ApiTestCase
{
    /** @return list<int> alert ids */
    private function ingest(string $csrf, float ...$probabilities): array
    {
        $flows = array_map(static fn (float $p): array => ['flow' => self::flow($p), 'src' => '198.51.100.7', 'dst' => '203.0.113.9', 'port' => 443, 'label' => 'DoS'], array_values($probabilities));
        [$code, , $d] = $this->call('POST', '/api/ingest', ['source' => 'test', 'flows' => $flows], ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(201, $code, json_encode($d) ?: '');
        return array_values(array_filter(array_column($d['results'], 'alert_id')));
    }

    public function testPredictIsPublicAndReturnsTheMlResult(): void
    {
        [$code, , $d] = $this->call('POST', '/api/predict', self::flow(0.83));
        self::assertSame(200, $code);
        self::assertEqualsWithDelta(0.83, $d['probability'], 1e-9);
        self::assertSame('Attack', $d['label']);
    }

    public function testPredictPassesOnMlValidationErrorsAndRejectsBadShapes(): void
    {
        [$c1, , $d1] = $this->call('POST', '/api/predict', ['sttl' => 1]);
        self::assertSame(400, $c1);
        self::assertArrayHasKey('fields', $d1);
        [$c2] = $this->call('POST', '/api/predict', ['nested' => ['a' => 1]]);
        self::assertSame(400, $c2);
        [$c3] = $this->call('POST', '/api/predict?engine=bogus', self::flow(0.5));
        self::assertSame(400, $c3);
    }

    public function testIngestRequiresAnalystOrKeyAndStoresOnlyFlaggedFlows(): void
    {
        [$anon] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9)]);
        self::assertSame(401, $anon);

        $this->login('viewer');
        [$viewer] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9)]);
        self::assertSame(403, $viewer);

        $csrf = $this->login('analyst');
        [$noCsrf] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9)]);
        self::assertSame(403, $noCsrf);

        [$code, , $d] = $this->call('POST', '/api/ingest', ['flows' => [
            ['flow' => self::flow(0.95), 'src' => '198.51.100.20'],
            ['flow' => self::flow(0.5), 'src' => '198.51.100.21'],
            ['flow' => self::flow(0.05), 'src' => '198.51.100.22'],
        ]], ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(201, $code);
        self::assertSame(2, $d['stored']);
        self::assertSame(['attack', 'review', 'normal'], array_column($d['results'], 'verdict'));
        self::assertNull($d['results'][2]['alert_id']);
    }

    public function testIngestWithApiKeyNeedsNoSession(): void
    {
        $this->signOutLocally();
        [$bad] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9)], ['X-Ingest-Key: wrong']);
        self::assertSame(401, $bad);
        [$code, , $d] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9), 'src' => '198.51.100.30'], ['X-Ingest-Key: test-ingest-key']);
        self::assertSame(201, $code);
        self::assertSame(1, $d['stored']);
    }

    public function testIngestValidatesInput(): void
    {
        $csrf = $this->login('analyst');
        $h = ['X-CSRF-Token: ' . $csrf];
        [$a] = $this->call('POST', '/api/ingest', ['flows' => []], $h);
        [$b] = $this->call('POST', '/api/ingest', ['flows' => [['nope' => 1]]], $h);
        [$c] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9), 'port' => 70000], $h);
        [$d] = $this->call('POST', '/api/ingest', ['flow' => self::flow(0.9), 'src' => 'bad address!'], $h);
        self::assertSame([400, 400, 400, 400], [$a, $b, $c, $d]);
    }

    public function testAlertListDetailFiltersAndHistory(): void
    {
        $csrf = $this->login('analyst');
        $ids = $this->ingest($csrf, 0.97, 0.45);
        self::assertCount(2, $ids);
        [$code, , $list] = $this->call('GET', '/api/alerts?verdict=review&src=198.51.100.7');
        self::assertSame(200, $code);
        self::assertGreaterThanOrEqual(1, $list['total']);
        foreach ($list['alerts'] as $a) {
            self::assertSame('review', $a['verdict']);
        }
        [, , $detail] = $this->call('GET', '/api/alerts/' . $ids[0]);
        self::assertSame('attack', $detail['verdict']);
        self::assertSame('Open', $detail['status']);
        self::assertSame('DoS', $detail['type']);
        self::assertSame('sttl', $detail['top'][0]['feature']);
        self::assertSame('Flow observed', $detail['history'][0]['title']);
        [$bad] = $this->call('GET', '/api/alerts?status=Nope');
        self::assertSame(400, $bad);
        [$missing] = $this->call('GET', '/api/alerts/99999999');
        self::assertSame(404, $missing);
    }

    public function testOnlyAnalystCanChangeStatusAndEveryChangeIsRecorded(): void
    {
        $csrf = $this->login('analyst');
        [$id] = $this->ingest($csrf, 0.99);
        // viewer: forbidden
        $viewerCsrf = $this->login('viewer');
        [$v] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Confirmed'], ['X-CSRF-Token: ' . $viewerCsrf]);
        self::assertSame(403, $v);
        // analyst without CSRF token: forbidden
        $csrf = $this->login('analyst');
        [$n] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Confirmed']);
        self::assertSame(403, $n);
        // foreign origin: forbidden even with a valid token
        [$o] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Confirmed'], ['X-CSRF-Token: ' . $csrf, 'Origin: http://evil.example'], false);
        self::assertSame(403, $o);
        // analyst: works
        [$code, , $d] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Confirmed', 'notes' => 'checked'], ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(200, $code);
        self::assertSame('Confirmed', $d['status']);
        self::assertSame('analyst', $d['assignee']);
        self::assertSame('checked', $d['notes']);
        $titles = array_column($d['history'], 'title');
        self::assertContains('Marked confirmed', $titles);
        self::assertContains('Notes updated', $titles);
        [, , $again] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Dismissed'], ['X-CSRF-Token: ' . $csrf]);
        self::assertSame('Dismissed', $again['status']);
        self::assertContains('Marked dismissed', array_column($again['history'], 'title'));
        [$bad] = $this->call('PATCH', "/api/alerts/$id", ['status' => 'Weird'], ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(400, $bad);
    }

    public function testSuggestionApprovalCreatesAnActionThatCanBeUndone(): void
    {
        $csrf = $this->login('analyst');
        $this->ingest($csrf, 0.9, 0.91, 0.92); // 3 open alerts from one source
        [, , $sug] = $this->call('GET', '/api/suggestions');
        $mine = array_values(array_filter($sug['suggestions'], static fn (array $s): bool => $s['src'] === '198.51.100.7'));
        self::assertCount(1, $mine);
        [, , $inc] = $this->call('GET', '/api/incidents');
        self::assertContains('198.51.100.7', array_column($inc['incidents'], 'src'));

        $sid = $mine[0]['id'];
        $viewerCsrf = $this->login('viewer');
        [$v] = $this->call('POST', "/api/suggestions/$sid/approve", null, ['X-CSRF-Token: ' . $viewerCsrf]);
        self::assertSame(403, $v);

        $csrf = $this->login('analyst');
        [$code, , $action] = $this->call('POST', "/api/suggestions/$sid/approve", null, ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(201, $code);
        self::assertSame('Simulated', $action['status']);
        self::assertSame(900_000, $action['ttlMs']);
        [$again] = $this->call('POST', "/api/suggestions/$sid/approve", null, ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(409, $again);

        [$u, , $undone] = $this->call('POST', "/api/actions/{$action['id']}/undo", null, ['X-CSRF-Token: ' . $csrf]);
        self::assertSame(200, $u);
        self::assertSame('Undone', $undone['status']);
        [, , $list] = $this->call('GET', '/api/actions');
        self::assertContains($action['id'], array_column($list['actions'], 'id'));
        self::assertFalse($list['connected']);
    }

    public function testCorsPreflightAndForeignOrigin(): void
    {
        [$code, $h] = $this->call('OPTIONS', '/api/alerts/1', null, ['Access-Control-Request-Method: PATCH']);
        self::assertSame(204, $code);
        self::assertSame(self::ORIGIN, $h['access-control-allow-origin']);
        self::assertStringContainsString('X-CSRF-Token', $h['access-control-allow-headers']);
        [$c2, $h2] = $this->call('OPTIONS', '/api/alerts/1', null, ['Origin: http://evil.example'], false);
        self::assertSame(204, $c2);
        self::assertArrayNotHasKey('access-control-allow-origin', $h2);
    }

    public function testUnknownRoutesAndMethods(): void
    {
        [$a] = $this->call('GET', '/api/nothing');
        self::assertSame(404, $a);
        [$b, $h] = $this->call('DELETE', '/api/alerts');
        self::assertSame(405, $b);
        self::assertArrayHasKey('allow', $h);
    }
}
