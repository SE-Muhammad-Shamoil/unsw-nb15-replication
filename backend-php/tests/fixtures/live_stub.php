<?php
// Stand-in for the Flask live endpoints, used only by LiveGatewayTest.
// LIVE_STUB_MODE=disabled behaves like LIVE_ENABLED=0 (403 live_disabled); anything else echoes what it received,
// so the test can prove the gateway forwarded the request unchanged.
header('Content-Type: application/json');
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$disabled = getenv('LIVE_STUB_MODE') === 'disabled';
if ($path === '/live/status') {
    echo json_encode($disabled ? ['enabled' => false] : ['enabled' => true, 'model_version' => 'stub-live']);
    return;
}
if (in_array($path, ['/ingest/live', '/live/flows', '/live/reset'], true)) {
    if ($disabled) {
        http_response_code(403);
        echo '{"error":"live_disabled"}' . "\n";
        return;
    }
    $body = file_get_contents('php://input');
    echo json_encode(['received' => [
        'method' => $_SERVER['REQUEST_METHOD'],
        'path' => $path,
        'query' => $_SERVER['QUERY_STRING'] ?? '',
        'content_type' => $_SERVER['CONTENT_TYPE'] ?? '',
        'bytes' => strlen($body),
        'sha256' => hash('sha256', $body),
        'has_cookie' => isset($_SERVER['HTTP_COOKIE']),
        'has_authorization' => isset($_SERVER['HTTP_AUTHORIZATION']),
    ]]);
    return;
}
http_response_code(404);
echo json_encode(['error' => 'not found']);
