<?php

declare(strict_types=1);

namespace App;

/**
 * Seam for the real prevention engine (Phase 5, separate design). It is told about every stored alert and may
 * create suggestions in the {@see PreventionStore}. {@see RuleStubEngine} is a placeholder, not the research policy.
 */
interface PreventionEngine
{
    public function onAlert(string $src): void;
}
