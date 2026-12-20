<?php

declare(strict_types=1);

namespace App;

/** Placeholder: suggest blocking a source once it has N open alerts. The real engine replaces this class. */
final class RuleStubEngine implements PreventionEngine
{
    public const STEP = 'Block the source for 15 minutes';

    public function __construct(
        private readonly Config $config,
        private readonly AlertRepository $alerts,
        private readonly PreventionStore $store,
    ) {
    }

    public function onAlert(string $src): void
    {
        $n = $this->alerts->openCountForSource($src);
        if ($n >= $this->config->suggestAfter && !$this->store->hasPendingSuggestion($src, self::STEP)) {
            $this->store->addSuggestion($src, self::STEP, sprintf('%d open alerts from this source', $n), min(0.99, 0.5 + 0.05 * $n));
        }
    }
}
