/**
 * Build-time settings, default build (dev server and the compose `web` image).
 *
 * usePhpBackend: true  = Alerts, Prevention and sign-in talk to the PHP API (backend-php).
 *                false = in-browser mock services (no server needed).
 * apiBaseUrl:    origin of the PHP API as the BROWSER reaches it. Empty means "the same host
 *                as this page, port 8080" (so 127.0.0.1:4200 -> 127.0.0.1:8080 and the session
 *                cookie stays same-site). Set a full origin such as https://api.example.com to override.
 */
export const environment = {
  usePhpBackend: true,
  apiBaseUrl: '',
};
