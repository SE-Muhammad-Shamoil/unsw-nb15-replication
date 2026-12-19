FROM php:8.3-apache

# Listen on 8080 (ports below 1024 need root) and send every path to index.php.
# Apache's own access log is turned off because index.php writes a richer JSON line per request.
RUN sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf \
 && sed -i -e 's/<VirtualHost \*:80>/<VirtualHost *:8080>/' \
           -e 's|^\s*CustomLog .*|\tFallbackResource /index.php|' /etc/apache2/sites-available/000-default.conf \
 && a2disconf -q other-vhosts-access-log \
 && echo 'ServerName localhost' > /etc/apache2/conf-enabled/servername.conf \
 && echo 'ServerTokens Prod' >> /etc/apache2/conf-enabled/servername.conf \
 && echo 'expose_php = Off' > /usr/local/etc/php/conf.d/gateway.ini

COPY index.php /var/www/html/index.php

# The official image already makes Apache's run, lock and log folders writable by any user,
# so the whole server can run as the unprivileged www-data user.
USER www-data
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD php -r 'exit(@file_get_contents("http://127.0.0.1:8080/gateway/health") === false ? 1 : 0);'
