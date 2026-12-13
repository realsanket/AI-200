# 1A · Containers and Docker

A small Python web app, the **version page**, runs on your machine, then inside a container built from a Dockerfile. Everything is local: no Azure account, no Azure resources, nothing to clean up in the cloud.

The page shows what each step changes:

| On the page | Where it comes from |
|---|---|
| Version | the code itself (`VERSION` in `app.py`) |
| Image tag | the tag the image was built with (`--build-arg IMAGE_TAG=…`) |
| Message | the `APP_MESSAGE` environment variable |
| Secret set | `yes` when the `APP_SECRET` environment variable exists; its value is never shown |
| Answered by | the host name of whatever answered: your computer, or a container's ID |

`/health` answers `{"status": "ok"}`.

## Starting state

Nothing exists yet, and this section has no `setup.sh`: it runs on your machine and creates nothing in Azure. The first lab lists what to install. Run every command from this folder.

## Lectures

| Lecture | Files |
|---|---|
| Why containers solve environment problems | no files: a concept |
| Container images and registries | no files: a concept |
| What Docker does | no files: a concept |
| Set up Python, VS Code and Docker | this README, the first lab below |
| Build and run a simple Python web app | `app.py`, `requirements.txt` |
| Write a Dockerfile, build and run the container | `Dockerfile`, `.dockerignore`, `app.py` |

### Set up Python, VS Code and Docker

Three separate tools, and each one can be installed while another is missing. Install them, then run the check beside each.

| Tool | Install | Check |
|---|---|---|
| Python 3.13 | [python.org/downloads](https://www.python.org/downloads/) | `python3 --version` prints `Python 3.13.x` (on Windows without WSL: `py -3 --version`) |
| VS Code | [code.visualstudio.com](https://code.visualstudio.com/) | open it, then open `app.py` |
| The Python extension | in VS Code, the Extensions view: search for `Python` (Microsoft) | with `app.py` open, the status bar names a Python interpreter. **Python: Select Interpreter** in the Command Palette lists the interpreters it found. |
| The Container Tools extension | in VS Code, the Extensions view: search for `Container Tools` | with Docker running, the Container Explorer view lists your images and containers; after the commands below, `hello-world` is among the images |
| Docker Desktop | [docs.docker.com/get-docker](https://docs.docker.com/get-docker/) | the three commands below |

Python is not part of VS Code, and the Python extension does not include Python itself: install the interpreter on its own. Container Tools needs Docker to be installed first; it is a window onto Docker, not a copy of it.

Start Docker Desktop, then check Python and Docker:

```bash
python3 --version
docker --version
docker version
docker run --rm hello-world
```

`docker version` prints a **Client** block and a **Server** block. When Docker Desktop is not running, the client answers and the server part is an error: the `docker` command has no engine to talk to. Start Docker Desktop and run it again. The first `docker run` pulls the `hello-world` image from Docker Hub, then prints a confirmation message and exits (`--rm` removes the container afterwards).

If something fails, the message tells you which tool to blame: no `python3` means Python is missing or not on your PATH; no interpreter in the VS Code status bar means pick one with **Python: Select Interpreter**; a Docker error about the daemon means Docker Desktop is not running.

Docker Desktop is free for personal use and education; larger organisations need a paid subscription. If this is a work laptop, check Docker's subscription terms first.

### Build and run a simple Python web app

A virtual environment gives this project its own packages, so installing Flask here changes nothing else on your machine. The folder is disposable: delete `.venv` and create it again whenever you like.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run --port 8000
```

`flask --app app run` starts Flask's built-in server for the app in `app.py`. It listens on port 5000 unless you choose another; `--port 8000` is the port the container will use later, so both runs match.

Open <http://localhost:8000>. In a second terminal:

```bash
curl http://localhost:8000/health
```

```text
{"status":"ok"}
```

The page says `Image tag: not built as an image`, `Message: not set` and `Secret set: no`, because nothing set those variables yet. Stop the server with Ctrl+C and start it again with them:

```bash
APP_MESSAGE="Hello from my machine" APP_SECRET=demo-value flask --app app run --port 8000
```

Reload the page: the message appears and `Secret set` says `yes`. The value of `APP_SECRET` is never printed. `Answered by` is your computer's host name.

Flask prints a warning that this is a development server. That is why the Dockerfile starts the app with `gunicorn`, a production server, instead. Stop the server with Ctrl+C and leave the virtual environment with `deactivate`.

### Write a Dockerfile, build and run the container

Read the `Dockerfile` top to bottom: it is a recipe for an image. `FROM` picks the base image (Python 3.13). `WORKDIR` sets the folder inside the image. `COPY requirements.txt` and `RUN pip install` come before `COPY app.py`: Docker keeps each instruction's result as a layer and reuses a layer until something above it changes, so editing `app.py` does not reinstall the packages. `ARG IMAGE_TAG` and `ENV IMAGE_TAG` carry the tag into the page. `EXPOSE 8000` is a note that the app listens on port 8000; it does not open the port. `CMD` is what the container runs when it starts.

`.dockerignore` keeps `.venv`, caches and `.env` out of the files Docker sends to the build.

Build the image. The dot at the end is the build context: this folder.

```bash
docker build --build-arg IMAGE_TAG=1.0 --tag version-page:1.0 .
docker image ls version-page
```

The build prints one step per Dockerfile instruction. `docker image ls` shows `version-page` with the tag `1.0`.

Run it. `--publish 8000:8000` forwards port 8000 of your computer to port 8000 of the container:

```bash
docker run --rm --publish 8000:8000 --env APP_MESSAGE="Hello from Docker" --env APP_SECRET=demo-value version-page:1.0
```

Open <http://localhost:8000>: `Image tag: 1.0`, your message, `Secret set: yes`, and `Answered by` is now the container's ID, not your computer's name. Stop it with Ctrl+C.

Run a second container from the same image on another port, in the background, and compare the two:

```bash
docker run --rm --detach --name vp-a --publish 8000:8000 version-page:1.0
docker run --rm --detach --name vp-b --publish 8001:8000 version-page:1.0
docker ps
curl http://localhost:8000/
curl http://localhost:8001/
docker stop vp-a vp-b
```

Two containers, one image: the left number of `--publish` is the port on your computer, the right number is the port the app listens on inside, and `Answered by` shows two different IDs. `--rm` removes each container when it stops.

Build a second image with a different tag and watch the build reuse its layers:

```bash
docker build --build-arg IMAGE_TAG=1.1 --tag version-page:1.1 .
```

The step that installs the packages reports `CACHED`, because `requirements.txt` did not change; only the last steps run again. Run it the same way as before and the page says `Image tag: 1.1`.

## Clean up

Nothing exists in Azure. To remove what this section left on your machine:

```bash
docker image rm version-page:1.0 version-page:1.1
rm -rf .venv
```
