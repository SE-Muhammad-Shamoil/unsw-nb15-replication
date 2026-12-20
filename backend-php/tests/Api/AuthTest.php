<?php

declare(strict_types=1);

namespace Tests\Api;

final class AuthTest extends ApiTestCase
{
    public function testHealthReportsDatabaseAndMlService(): void
    {
        [$code, , $d] = $this->call('GET', '/api/health');
        self::assertSame(200, $code);
        self::assertSame('ok', $d['status']);
        self::assertSame('ok', $d['ml_service']);
        self::assertSame('stub-1', $d['model_version']);
    }

    public function testProtectedRoutesAnswer401WithoutSession(): void
    {
        foreach (['/api/auth/me', '/api/alerts', '/api/alerts/1', '/api/incidents', '/api/actions', '/api/suggestions'] as $path) {
            [$code] = $this->call('GET', $path);
            self::assertSame(401, $code, $path);
        }
    }

    public function testLoginSetsHttpOnlySameSiteCookieAndReturnsUserAndCsrf(): void
    {
        $this->signOutLocally();
        [$code, $h, $d] = $this->call('POST', '/api/auth/login', ['username' => 'analyst', 'password' => 'test-analyst-pw']);
        self::assertSame(200, $code);
        self::assertSame('analyst', $d['user']['role']);
        self::assertSame('MS', $d['user']['initials']);
        self::assertArrayNotHasKey('password_hash', $d['user']);
        self::assertNotSame('', $d['csrf_token']);
        self::assertStringContainsString('HttpOnly', $h['set-cookie']);
        self::assertStringContainsString('SameSite=Lax', $h['set-cookie']);
        self::assertSame(self::ORIGIN, $h['access-control-allow-origin']);
        self::assertSame('true', $h['access-control-allow-credentials']);
        [$mc, , $me] = $this->call('GET', '/api/auth/me');
        self::assertSame(200, $mc);
        self::assertSame('analyst', $me['user']['username']);
        self::assertSame($d['csrf_token'], $me['csrf_token']);
    }

    public function testWrongPasswordAndUnknownUserGiveTheSame401(): void
    {
        $this->signOutLocally();
        [$c1, , $d1] = $this->call('POST', '/api/auth/login', ['username' => 'analyst', 'password' => 'wrong']);
        [$c2, , $d2] = $this->call('POST', '/api/auth/login', ['username' => 'nobody', 'password' => 'wrong']);
        self::assertSame(401, $c1);
        self::assertSame(401, $c2);
        self::assertSame($d1, $d2);
    }

    public function testLoginValidatesTheBody(): void
    {
        [$code] = $this->call('POST', '/api/auth/login', ['username' => 'analyst']);
        self::assertSame(400, $code);
    }

    public function testLogoutEndsTheSession(): void
    {
        $this->login('viewer');
        [$code] = $this->call('POST', '/api/auth/logout');
        self::assertSame(204, $code);
        // the old cookie must be dead server-side, not just deleted in the browser
        [$me] = $this->call('GET', '/api/auth/me');
        self::assertSame(401, $me);
    }

    public function testRepeatedFailuresAreThrottled(): void
    {
        $this->signOutLocally();
        $last = 0;
        for ($i = 0; $i < 12; $i++) {
            [$last] = $this->call('POST', '/api/auth/login', ['username' => 'viewer', 'password' => 'bad' . $i]);
        }
        self::assertSame(429, $last);
    }
}
