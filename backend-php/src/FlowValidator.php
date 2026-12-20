<?php

declare(strict_types=1);

namespace App;

/**
 * Cheap structural checks on a flow before it is sent to the ML service: a flat object of numbers and short strings.
 * Which features are required (and their ranges) is decided by the ML service, whose 400 answer is passed on.
 */
final class FlowValidator
{
    public const MAX_FIELDS = 100;

    /** @return array<string, int|float|string> */
    public static function check(mixed $flow, string $label = 'flow'): array
    {
        if (!is_array($flow) || ($flow !== [] && array_is_list($flow))) {
            throw new HttpException(400, "$label must be a JSON object");
        }
        if (count($flow) > self::MAX_FIELDS) {
            throw new HttpException(400, "$label has too many fields (max " . self::MAX_FIELDS . ')');
        }
        $clean = [];
        foreach ($flow as $k => $v) {
            if (!is_string($k) || preg_match('/^[A-Za-z0-9_]{1,40}$/', $k) !== 1) {
                throw new HttpException(400, "$label has an invalid field name");
            }
            if (is_string($v)) {
                if (strlen($v) > 64) {
                    throw new HttpException(400, "$label.$k is too long (max 64 characters)");
                }
            } elseif (is_float($v)) {
                if (!is_finite($v)) {
                    throw new HttpException(400, "$label.$k must be finite");
                }
            } elseif (!is_int($v)) {
                throw new HttpException(400, "$label.$k must be a number or a string");
            }
            $clean[$k] = $v;
        }
        if ($clean === []) {
            throw new HttpException(400, "$label is empty");
        }
        return $clean;
    }
}
