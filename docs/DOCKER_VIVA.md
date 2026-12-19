# Docker viva guide

Everything below was run and checked on this machine on 2026-12-11 (images build, both containers start, backend turns healthy, the site answers).

## 0. Before sir asks (1 minute)

1. Open a terminal and go to the folder:
   ```bash
   cd "/home/shamoil/University/devops/Research Project"
   ```
2. Check Docker is running (if this errors, start it with `sudo systemctl start docker`):
   ```bash
   docker ps
   ```
3. Make sure nothing else uses the ports (4200 and 5000). If `./start.sh` is running in another terminal, stop it with Ctrl+C.

## 1. What to open and explain first (2 minutes): the three files

Open these in the editor or with `cat`. **Say one sentence per file.**

**`backend/Dockerfile`** (the recipe for the Flask server image)
```
FROM python:3.11-slim        # start from a small official Python image
WORKDIR /app                  # work inside /app
RUN useradd --create-home appuser   # a normal user, so the app does not run as root
COPY requirements.txt .       # copy the list of packages first (so Docker can cache the install)
RUN pip install --no-cache-dir -r requirements.txt
COPY . .                      # then copy the code
USER appuser                  # run as that user
EXPOSE 5000                   # documents the port
HEALTHCHECK ...               # Docker asks /health every 15 s to see if the app is alive
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]   # the command that starts the server
```
Say: "I copy `requirements.txt` before the code so that when I only change code, Docker reuses the cached install layer and builds fast."

**`frontend/Dockerfile`** (two stages, called a multi-stage build)
- Stage 1 `node:26-alpine`: `npm ci` then `ng build` produces plain HTML/JS/CSS files.
- Stage 2 `nginx:alpine`: copies only those built files into nginx.
Say: "The final image contains only nginx and the built files, not Node or the source code, so it is small (about 104 MB; the backend is about 309 MB)."

**`compose.yaml`** (starts both together)
- Three services: `backend` (port 5000), `gateway` (PHP, port 8080) and `frontend` (host port 4200 mapped to container port 80).
- `depends_on: backend: condition: service_healthy` means the site container starts only after the backend reports healthy.
Say: "Left number in `4200:80` is the port on my computer, right number is the port inside the container."

**`php-gateway/Dockerfile`** (the PHP API gateway): starts from `php:8.3-apache`, moves Apache to port 8080 so it can run as the unprivileged `www-data` user, and routes every path to `index.php`. `index.php` forwards each request to `http://backend:5000` (the service name works because both containers share Compose's network), adds an `X-Request-Id`, writes one JSON log line per request, and returns 429 once one IP sends more than `RATE_LIMIT` requests in a minute (600 by default).
Say: "The gateway is a reverse proxy: the browser talks to PHP on 8080, PHP talks to Flask over the internal Docker network."

**`backend/.dockerignore` and `frontend/.dockerignore`**: keep `node_modules`, the virtual environment, datasets (`*.csv`, `*.parquet`) and `.git` out of the image.

## 2. The live demo: commands in this order

```bash
# 1. Build both images (first time downloads base images; later it uses the cache)
docker compose build

# 2. Start both containers in the background
docker compose up -d

# 3. Show they are running and healthy
docker compose ps
```
Expected: `ids-backend ... Up ... (healthy)`, `ids-gateway ... Up ... (healthy)` and `ids-frontend ... Up`, with ports `5000->5000`, `8080->8080` and `4200->80`.

```bash
# 4. Prove the backend answers
curl localhost:5000/health
```
Expected: `{"heavy_available":false,"model_version":"light-xgb-b0-v1","status":"ok"}`

```bash
# 4b. The same request through the PHP gateway, then its log
curl -i localhost:8080/health          # note the X-Gateway: php and X-Request-Id headers
curl localhost:8080/gateway/health     # gateway status and whether Flask answers
docker compose logs gateway --tail 5   # one JSON line per request
```

**5. Open the website** at http://localhost:4200 → click **Try it** → choose an example → under "The answer" click **Flask server** → **Analyse on server**.
Say: "The page in the nginx container just called the Flask container. Same answer as the in-browser model."
(Optional: **Live** page → engine **Flask server** → Start traffic.)
 
```bash
# 6. Show useful inspection commands
docker images                       # the two images and their sizes
docker compose logs backend         # the server's log output
docker exec ids-backend whoami      # prints: appuser  (not root)
docker inspect -f '{{.State.Health.Status}}' ids-backend    # healthy

# 7. Stop and remove everything
docker compose down
```

**Also show:** GitHub → **Actions** tab → the job **"Build Docker images (Lab 13)"** is green. Say: "On every push GitHub builds both images on a clean machine."

### The same thing without Compose (if he asks "run it manually")
```bash
docker build -t ids-backend backend
docker run -d --name ids-backend-test -p 5000:5000 ids-backend
docker ps
curl localhost:5000/health
docker logs ids-backend-test
docker stop ids-backend-test && docker rm ids-backend-test
```
 
## 3. If something goes wrong

**This machine has two Docker setups:** the system Docker (context `default`) and Docker Desktop (context `desktop-linux`).
Commands and the Docker Desktop app only see the **active** context. Check it with `docker context show` (it should print `desktop-linux`).
If port 5000 or 4200 is "already allocated" while the Docker Desktop app shows nothing running, an old copy is probably running in the other context:
```bash
docker --context default compose down     # removes only this app's containers from the system Docker
docker compose up -d                      # starts them in the active context
```
**Slow network:** the build downloads Python and Node packages. Both Dockerfiles now use long timeouts and retries, but the first build can still take several minutes; later builds reuse the cache. If you never ran a build on this context, do it before the viva: `docker compose build`.

| Problem | Fix |
|---|---|
| `Cannot connect to the Docker daemon` | `sudo systemctl start docker` (then retry) |
| `port is already allocated` / `address already in use` | Something else uses 4200 or 5000. Run `docker compose down`, stop `./start.sh` (Ctrl+C), retry. See what uses it: `ss -ltnp | grep -E ':4200|:5000'` |
| Build is slow | First build downloads base images; say that is normal, later builds use the cache |
| `permission denied` on the docker socket | use `sudo docker ...` |
| Site loads but "Flask server" says not reachable | `docker compose ps` must show the backend healthy; wait 15 seconds and press **Check** |

## 4. Basic Docker viva questions and short answers

**Concepts**
1. **What is Docker?** A tool that packages an application with everything it needs into a container so it runs the same on any machine.
2. **What is a container?** A running, isolated process created from an image. It shares the host's kernel but has its own filesystem, network and processes.
3. **Image vs container?** An image is a read-only template (the recipe result); a container is a running instance of it. Like a class and an object.
4. **Container vs virtual machine?** A VM includes a whole operating system and is heavy and slow to start. A container shares the host kernel, so it is light and starts in seconds.
5. **What is a Dockerfile?** A text file of instructions for building an image.
6. **What is Docker Hub / a registry?** A place where images are stored and pulled from (we pull `python`, `node`, `nginx` from it).
7. **What is a layer?** Each Dockerfile instruction creates a cached layer. Unchanged layers are reused, which makes rebuilds fast.
8. **What is Docker Compose?** A tool to define and run several containers together from one YAML file.
9. **What is a volume?** Storage that lives outside the container so data survives when the container is removed. (We do not need one: the app keeps no data.)
10. **What is a Docker network?** Containers on the same Compose network can reach each other by service name; Compose creates one automatically.

**Dockerfile instructions**
11. **`FROM`** sets the base image. **`WORKDIR`** sets the working folder. **`COPY`** copies files in. **`RUN`** runs a command while building. **`CMD`** is the command that runs when the container starts. **`EXPOSE`** documents the port. **`USER`** sets who runs the app. **`HEALTHCHECK`** tells Docker how to test the app.
12. **`RUN` vs `CMD`?** `RUN` happens once at build time; `CMD` happens each time the container starts.
13. **`COPY` vs `ADD`?** `ADD` can also unpack archives and fetch URLs; `COPY` is simpler and preferred.
14. **Does `EXPOSE` publish the port?** No. It only documents it. Publishing is done with `-p` or `ports:` in Compose.
15. **What is `.dockerignore`?** Lists files not to send to the build (like `.gitignore`): keeps images small and secrets/datasets out.
16. **What is a multi-stage build and why use it?** Several `FROM` stages; later stages copy only what they need from earlier ones. Our frontend builds with Node, then ships only the built files in nginx: much smaller image.
17. **Why copy `requirements.txt` before the code?** So the slow install layer is cached and only rebuilt when the requirements change.

**Commands**
18. `docker build -t name .` builds an image; `docker images` lists images.
19. `docker run -d -p 5000:5000 name` starts a container in the background and maps host port 5000 to container port 5000.
20. `docker ps` shows running containers; `docker ps -a` shows all.
21. `docker logs <name>` shows output; `docker exec -it <name> sh` opens a shell inside.
22. `docker stop`, `docker rm`, `docker rmi` stop a container, delete a container, delete an image.
23. `docker compose up -d`, `docker compose ps`, `docker compose logs`, `docker compose down`: start in background, status, logs, stop and remove.
24. **`-p 4200:80`: which number is which?** Left is the host (my computer), right is inside the container.
25. **`up` vs `up --build`?** `--build` rebuilds the images first; plain `up` uses existing images.

**Questions about this work**
26. **Why two containers?** Frontend and backend are separate programs with different tools (Node vs Python); separating them lets each change and scale on its own.
27. **How do they talk?** The browser loads the site from nginx (port 4200) and calls the Flask API at `localhost:5000` over HTTP and JSON. CORS on Flask allows the site's origin.
28. **Why does the browser use `localhost:5000` and not `backend:5000`?** The service name only works inside Docker's network. JavaScript runs in the browser, outside it, so it must use the published host port.
29. **What does `depends_on` with `service_healthy` do?** Starts the frontend only after the backend's health check passes. Plain `depends_on` only controls start order, not readiness.
30. **Why gunicorn and not `flask run`?** Flask's built-in server is for development; gunicorn is a production-grade server.
31. **Why run as a non-root user?** If the app were hacked, the attacker would not be root inside the container.
32. **How did you keep the dataset out of the image?** It is in `.dockerignore` and `.gitignore`, and only the 48 KB model file is copied in.
33. **What does CI do with Docker?** The GitHub Actions job runs `docker compose build` on a clean runner on every push. It proves the images build, not that the model is accurate.
34. **Is the Flask API deployed publicly?** No. GitHub Pages hosts only the static site. The API runs locally or in Compose.
35. **What would you add for production?** Push images to a registry, pin versions, add HTTPS and logging, and host the API on a server or cloud service.

**PHP gateway questions**
- **What does the gateway do?** It sits between the browser and Flask: it forwards every request, logs it, gives it an ID, limits each IP to 600 requests a minute, and answers 502 in JSON when Flask is down.
- **Why does it use `backend:5000` but the browser uses `localhost:8080`?** PHP runs inside Docker's network, where service names resolve; the browser is outside it and uses published ports.
- **How is the rate limit shared between Apache's worker processes?** A small counter file per IP, locked with `flock` while it is updated.
- **How is it tested?** CI starts the stack with a limit of 20 and runs `scripts/gateway_smoke.py`: a prediction through the gateway must equal the golden probability, CORS must work, and request 21 must get 429.

**Short answers if you blank:** "A container is a running instance of an image; the Dockerfile is the recipe; Compose starts several containers together; the health check makes the frontend wait for the backend."
