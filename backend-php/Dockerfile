# ---- build stage: install PHP dependencies (production only) and build the optimised autoloader
FROM composer:2 AS deps
WORKDIR /app
COPY composer.json composer.lock* ./
RUN composer install --no-dev --no-scripts --no-autoloader --prefer-dist --no-interaction --no-progress
COPY src ./src
RUN composer dump-autoload --no-dev --classmap-authoritative --no-interaction

# ---- runtime stage
FROM php:8.3-apache

# Listen on 8080 (ports below 1024 need root) and send every path to index.php.
# Apache's own access log is turned off because the app writes a richer JSON line per request.
RUN sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf \
 && sed -i -e 's/<VirtualHost \*:80>/<VirtualHost *:8080>/' \
           -e 's|^\s*CustomLog .*|\tFallbackResource /index.php|' /etc/apache2/sites-available/000-default.conf \
 && a2disconf -q other-vhosts-access-log \
 && echo 'ServerName localhost' > /etc/apache2/conf-enabled/servername.conf \
 && echo 'ServerTokens Prod' >> /etc/apache2/conf-enabled/servername.conf \
 && printf 'expose_php = Off\nmemory_limit = 128M\n' > /usr/local/etc/php/conf.d/app.ini

# The application lives in /app (outside the web root); the web root only holds a stub, so
# composer.json, src/ and vendor/ can never be downloaded.
WORKDIR /app
COPY --from=deps /app/vendor ./vendor
COPY composer.json index.php docker-entrypoint.sh ./
COPY src ./src
COPY bin ./bin
RUN echo "<?php require '/app/index.php';" > /var/www/html/index.php \
 && chmod +x docker-entrypoint.sh \
 && mkdir -p /data && chown www-data:www-data /data

ENV DB_PATH=/data/ids.sqlite
VOLUME /data

# The official image already makes Apache's run, lock and log folders writable by any user,
# so the whole server runs as the unprivileged www-data user.
USER www-data
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD php -r 'exit(@file_get_contents("http://127.0.0.1:8080/api/health") === false ? 1 : 0);'
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["apache2-foreground"]
