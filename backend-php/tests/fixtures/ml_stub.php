<?php
// Tiny stand-in for the Flask ML service, used only by the PHPUnit API tests.
// The probability of a flow is its "p" field, so tests control the outcome.
header('Content-Type: application/json');
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($path === '/health') {
    echo json_encode(['status' => 'ok', 'model_version' => 'stub-1']);
    return;
}
if ($path === '/predict' && $_SERVER['REQUEST_METHOD'] === 'POST') {
    $body = json_decode(file_get_contents('php://input'), true);
    $one = static fn (array $f): array => ['probability' => (float) $f['p'], 'label' => $f['p'] >= 0.5 ? 'Attack' : 'Normal', 'engine' => 'light'];
    if (isset($body['flows'])) {
        echo json_encode(['results' => array_map($one, $body['flows'])]);
        return;
    }
    if (!isset($body['p'])) {
        http_response_code(400);
        echo json_encode(['error' => 'invalid flow', 'fields' => ['p' => 'required']]);
        return;
    }
    echo json_encode($one($body) + ['warnings' => [], 'top_contributions' => [['feature' => 'sttl', 'contribution' => 1.25]]]);
    return;
}
http_response_code(404);
echo json_encode(['error' => 'not found']);
