# 1A · Docker foundations

SketchCart is our made-up online shop. Its small Python web app, `sketchcart-web`, runs on your machine, then inside a container built from a Dockerfile. Everything is local: no Azure account, no Azure resources, nothing to clean up in the cloud.

> **Already know Docker?** Skip this section and start at [1B · Azure Container Registry](../1B-container-registry/): it does not depend on this one.

![What you build in this section: SketchCart's web app built into an image and run as two containers on your computer](images/what-you-build.png)

The page shows what each step changes:

| On the page | Where it comes from |
|---|---|
| Version | the code itself (`VERSION` in `app.py`) |
| Image tag | the `IMAGE_TAG` value stored in the image: `dev`, unless the build sets another one |
| Message | the `APP_MESSAGE` environment variable |
| Secret set | `yes` when the `APP_SECRET` environment variable exists; its value is never shown |
| Answered by | the host name of whatever answered: your computer, or a container's ID |

`/health` answers `{"status": "ok"}`.

## Starting state

Nothing exists yet, and this section has no `setup.sh`: it runs on your machine and creates nothing in Azure. The labs list what to install when you need it. Run every command from this folder.

## Lectures

In the order of the videos:

| Lecture | Files |
|---|---|
| Why applications need their own environment | no files: a concept |
| Set up VS Code and Docker, and run your first container | this README, the first lab below |
| Servers, virtual machines and the kernel | no files: a concept |
| Understanding containers, images and Docker Engine | no files: a concept |
| Explore the lifecycle of a container | this README |
| Keeping data with Docker volumes | this README |
| Prepare our Python development environment | this README |
| Run SketchCart locally | `app.py`, `requirements.txt` |
| Understanding our Python web application | `app.py`, `requirements.txt` |
| Application settings and the health endpoint | `app.py` |
| Change settings without changing the code | `app.py` |
| The Dockerfile, line by line | `Dockerfile`, and the table below |
| Build our first container image | `Dockerfile`, `.dockerignore`, `app.py`, `requirements.txt`, `setup_script.py` |
| Run SketchCart and publish its port | the image you built |
| Understanding build time and start time | `Dockerfile`, `setup_script.py`, and the ASP.NET Core example below |
| Configure and run multiple containers | the image you built |
| Rebuild the image and understand the build cache | `Dockerfile`, `app.py` |
| Registries, repositories, image names and tags | no files: a concept |
| Pull, tag and inspect container images | this README |
| Tags, digests and base image updates | no files: a concept |
| What containers don't solve | no files: a concept |
| Understanding and using Docker Compose | `compose.yaml`, `compose.two.yaml` |

### Set up VS Code and Docker, and run your first container

| Tool | Install | Check |
|---|---|---|
| VS Code | [code.visualstudio.com](https://code.visualstudio.com/) | open it, then open this folder |
| Docker Desktop | [docs.docker.com/get-docker](https://docs.docker.com/get-docker/) | the three commands below |
| The Container Tools extension | in VS Code, the Extensions view: search for `Container Tools` | with Docker running, the Container Explorer view lists your images and containers; after the commands below, `hello-world` is among the images |

Container Tools needs Docker to be installed first; it is a window onto Docker, not a copy of it.

Start Docker Desktop, then check it:

```bash
docker --version
docker version
docker run --rm hello-world
```

`docker version` prints a **Client** block and a **Server** block. When Docker Desktop is not running, the client answers and the server part is an error: the `docker` command has no engine to talk to. Start Docker Desktop and run it again. The first `docker run` pulls the `hello-world` image from Docker Hub, then prints a confirmation message and exits (`--rm` removes the container afterwards).

A Docker error about the daemon means Docker Desktop is not running.

Docker Desktop is free for personal use and education; larger organisations need a paid subscription. If this is a work laptop, check Docker's subscription terms first.

### Explore the lifecycle of a container

Containers can be listed, looked into, stopped, started again and removed. This lab uses the public `nginx` web server image, not our application yet.

```bash
docker run --detach --name web nginx
docker ps
docker logs web
docker exec web ls
docker exec web touch note.txt
docker exec web ls
```

`--name` gives the container a name you choose. `docker exec` runs a command inside the running container, so `note.txt` is now in this container's own files. It is not in the image, and a second container from the same image does not have it.

Stop the container and start it again:

```bash
docker stop web
docker ps -a
docker start web
docker exec web ls
```

The note is still there: a stopped container keeps its files. Now remove the container and create a new one with the same name:

```bash
docker stop web
docker rm web
docker run --detach --name web nginx
docker exec web ls
```

The note is gone. `docker rm` removed the container and its files, and the new container starts from the image. The next lab shows how to keep data. Remove the container first:

```bash
docker stop web
docker rm web
```

### Keeping data with Docker volumes

A volume is storage that Docker keeps outside the container. Give the container a volume called `notes`, and make it appear as the folder `/notes`:

```bash
docker run --detach --name web --volume notes:/notes nginx
docker exec web touch /notes/note.txt
docker exec web ls /notes
```

The left side of `--volume` is the volume's name, the right side is the folder inside the container. Docker creates the volume if it does not exist yet.

Remove the container, create a new one with the same volume, and look again:

```bash
docker stop web
docker rm web
docker run --detach --name web --volume notes:/notes nginx
docker exec web ls /notes
```

`note.txt` is still there: it was in the volume, not in the container that you removed. `docker volume ls` lists your volumes.

Remove the container, then the volume. This deletes the note for good:

```bash
docker stop web
docker rm web
docker volume rm notes
```

Docker refuses to remove a volume while a container still uses it.

### Prepare our Python development environment

VS Code is already here from the first lab. Python is a separate tool: install it, then run the check beside each.

| Tool | Install | Check |
|---|---|---|
| Python 3.13 | [python.org/downloads](https://www.python.org/downloads/) | `python3 --version` prints `Python 3.13.x` (on Windows without WSL: `py -3 --version`) |
| The Python extension | in VS Code, the Extensions view: search for `Python` (Microsoft) | with `app.py` open, the status bar names a Python interpreter. **Python: Select Interpreter** in the Command Palette lists the interpreters it found. |

Python is not part of VS Code, and the Python extension does not include Python itself: install the interpreter on its own.

If something fails, the message tells you which tool to blame: no `python3` means Python is missing or not on your PATH; no interpreter in the VS Code status bar means pick one with **Python: Select Interpreter**.

### Run SketchCart locally

A virtual environment gives this project its own packages, so installing Flask here changes nothing else on your machine. The folder is disposable: delete `.venv` and create it again whenever you like.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run --port 8000
```

`flask --app app run` starts Flask's built-in server for the app in `app.py`. It listens on port 5000 unless you choose another; `--port 8000` is the port the container will use later, so both runs match.

Open <http://localhost:8000>, then <http://localhost:8000/health>, which answers:

```text
{"status":"ok"}
```

The page says `Image tag: not built as an image`, `Message: not set` and `Secret set: no`, because nothing set those variables yet. Leave the server running for the next lab.

### Change settings without changing the code

Stop the server with Ctrl+C. Set two environment variables and start it again (in a new terminal, run `source .venv/bin/activate` first):

```bash
export APP_MESSAGE="Hello from my machine"
export APP_SECRET=demo-value
flask --app app run --port 8000
```

Reload the page: the message appears and `Secret set` says `yes`. The value of `APP_SECRET` is never printed. `Answered by` is your computer's host name.

Flask prints a warning that this is a development server. That is why the Dockerfile starts the app with `gunicorn`, a production server, instead. Stop the server with Ctrl+C and leave the virtual environment with `deactivate`. The `.venv` folder stays; `deactivate` only changes the terminal you are in.

On native Windows (PowerShell, without WSL) the steps of these two labs read: `py -3 -m venv .venv`, then `.venv\Scripts\Activate.ps1`, then `pip install -r requirements.txt` and `flask --app app run --port 8000`. Set the two variables first with `$env:APP_MESSAGE="Hello from my machine"` and `$env:APP_SECRET="demo-value"`.

### The Dockerfile, line by line

Read the `Dockerfile` top to bottom: it is a recipe for an image. Five instructions do the main work, in this order:

| Instruction | What it does | When |
|---|---|---|
| `FROM` | picks the base image: here Python 3.13, which Docker pulls from Docker Hub (the tag says which version) | build |
| `WORKDIR` | sets the folder inside the image; the instructions after it work there | build |
| `COPY` | copies files from the build context into the image | build |
| `RUN` | runs a command while the image is built | build |
| `CMD` | the command a container runs when it starts | start |

In this Dockerfile, `COPY requirements.txt` and `RUN pip install` come before `COPY app.py`: Docker keeps the result of each step that changes the image's files as a layer and reuses that layer until something above it changes, so editing `app.py` does not reinstall the packages. After `app.py` comes a small setup step, `COPY setup_script.py .` and `RUN python setup_script.py`: the script checks that the packages installed and prints the versions this build uses. If it failed, the build would fail. `ARG IMAGE_TAG` and `ENV IMAGE_TAG` carry the tag into the page. `EXPOSE 8000` is a note that the app listens on port 8000; it does not open the port. `CMD` starts gunicorn.

`COPY . .` is the one-line form of copying: it copies the whole build context (this folder, minus what `.dockerignore` lists) into `WORKDIR`. This Dockerfile copies files by name instead, only to keep the package layer cached.

### Build our first container image

`.dockerignore` keeps `.venv`, caches and `.env` out of the files Docker sends to the build.

Build the image:

```bash
docker build --progress=plain --tag sketchcart-web:1.0 .
```

`--tag` names the image: `sketchcart-web` is the name, `1.0` is the tag. The dot at the end is the build context: this folder. `--progress=plain` prints the full output of every step; it changes nothing in the image.

The build lists one step per Dockerfile instruction. The last one, `RUN python setup_script.py`, ran the script while the image was built. Look for its line in the output: `setup_script: Python 3.13.x, Flask 3.1.3, gunicorn 27.0.1`.

Find the image, then check that no SketchCart container is running: building an image does not start one.

```bash
docker image ls sketchcart-web
docker ps
```

`docker image ls` shows `sketchcart-web` with the tag `1.0`.

If you built the image before, some steps say `CACHED` and the script does not run again. Only if you want to see every step run again, build without the cached results:

```bash
docker build --no-cache --progress=plain --tag sketchcart-web:1.0 .
```

`ENV` lines are stored in the image. Look at what Docker keeps about the image, and find `Env`:

```bash
docker image inspect sketchcart-web:1.0
```

`Env` lists `IMAGE_TAG=dev`, the default from the Dockerfile, next to the entries of the base image. Anyone who can pull the image can read it, so a secret never goes in an `ENV` line: a value like that is given when the container starts, as a later lab does with a message.

### Run SketchCart and publish its port

Run the image you built. `--publish 8000:8000` forwards port 8000 of your computer to port 8000 of the container:

```bash
docker run --rm --publish 8000:8000 sketchcart-web:1.0
```

Open <http://localhost:8000>: `Image tag: dev`, and `Answered by` is now the container's ID, not your computer's name. The terminal shows gunicorn starting, and no `setup_script:` line: the script ran once, while the image was built. In this Dockerfile, only `CMD` runs when a container starts. <http://localhost:8000/health> still answers `{"status":"ok"}`. Stop the container with Ctrl+C.

The left number of `--publish` is the port on your computer, the right number is the port the app listens on inside the container.

Published this way, the port can also be reached through your computer's other network addresses. To accept connections from your own computer only, put `127.0.0.1` in front:

```bash
docker run --rm --publish 127.0.0.1:8000:8000 sketchcart-web:1.0
```

### Understanding build time and start time

`RUN` is build time and `CMD` is start time. Keep those two apart: a `RUN` result is stored in the image once, and a `CMD` runs again every time a container starts.

The same five instructions work for any language. This one is text to read, not something to run here. A Dockerfile for an ASP.NET Core app named SketchCartApp, with a setup script `setupScript.ps1`, uses the same five instructions in the same order. The Dockerfile sits in the same folder as `SketchCartApp.dll` and `setupScript.ps1`:

```dockerfile
FROM mcr.microsoft.com/dotnet/aspnet:<tag that matches your app>
WORKDIR /apps/SketchCartApp
COPY . .
RUN pwsh -File ./setupScript.ps1
CMD ["dotnet", "SketchCartApp.dll"]
```

`COPY . .` copies the whole build context, the app and the script, into `/apps/SketchCartApp`. `RUN` calls the script while the image is built, and `CMD` runs `SketchCartApp.dll` when a container starts. Two things to check when you write one. The name `microsoft/aspnetcore:latest` is an old name: .NET images are published as `mcr.microsoft.com/dotnet/aspnet`, and the tag should match the .NET version your app targets. And `pwsh` is the PowerShell command on Linux. This example assumes that PowerShell is already installed in the image: choosing an ASP.NET Core base image does not guarantee it, so check that the image has the shell your script needs.

### Configure and run multiple containers

Run the image again and give it a message with `--env`:

```bash
docker run --rm --publish 8000:8000 --env APP_MESSAGE="Hello from Docker" sketchcart-web:1.0
```

Reload the page: your message is there, and the image did not change. Stop it with Ctrl+C.

Run two containers from the same image, in the background, each with its own port and its own message:

```bash
docker run --rm --detach --name web-a --publish 8000:8000 --env APP_MESSAGE="Hello from A" sketchcart-web:1.0
docker run --rm --detach --name web-b --publish 8001:8000 --env APP_MESSAGE="Hello from B" sketchcart-web:1.0
docker ps
```

Open <http://localhost:8000> and <http://localhost:8001> in two tabs and compare `Message` and `Answered by`. Then stop both:

```bash
docker stop web-a web-b
```

Two containers, one image: the left number of `--publish` is the port on your computer, the right number is the port the app listens on inside, and `Answered by` shows two different IDs. `--rm` removes each container when it stops.

### Rebuild the image and understand the build cache

Two experiments show which build steps Docker reuses.

**1. Change only a build argument.** `--build-arg` gives the Dockerfile's `ARG IMAGE_TAG` a value:

```bash
docker build --progress=plain --build-arg IMAGE_TAG=1.1 --tag sketchcart-web:1.1 .
docker run --rm --publish 8000:8000 sketchcart-web:1.1
```

The package step and the setup step say `CACHED`: no file changed, and `IMAGE_TAG` is only used after them. The setup script does not run again. The page says `Version: 1.0` and `Image tag: 1.1`. Stop the container with Ctrl+C.

If nothing says `CACHED`, Docker no longer has the earlier results: build the `1.0` image again, then repeat this step.

**2. Change the application code.** In `app.py`, change the version and save the file:

```python
VERSION = "1.1"
```

Then build and run again:

```bash
docker build --progress=plain --build-arg IMAGE_TAG=1.2 --tag sketchcart-web:1.2 .
docker run --rm --publish 8000:8000 sketchcart-web:1.2
```

The package step is still `CACHED`, because `requirements.txt` did not change. `COPY app.py` runs again, and so does every step that changes files after it, the setup script too. The page says `Version: 1.1` and `Image tag: 1.2`.

Stop the container with Ctrl+C, change the line back to `VERSION = "1.0"` and save. The images you built do not change. Then remove the extra image, and keep `sketchcart-web:1.0`:

```bash
docker image rm sketchcart-web:1.2
```

### Pull, tag and inspect container images

Download an image without running it:

```bash
docker pull python:3.13-slim
docker image ls python
```

Give it a second name. `sketchcart.example` is a made-up registry address, and nothing is uploaded:

```bash
docker tag python:3.13-slim sketchcart.example/python:3.13-slim
docker image ls
```

Both names show the same ID: `docker tag` copies nothing, it adds another name to the same image.

`docker image inspect` prints everything Docker knows about an image; `--format` prints only the part you ask for. First the digest, then the operating system and the processor type:

```bash
docker image inspect --format '{{json .RepoDigests}}' python:3.13-slim
docker image inspect --format '{{.Os}}/{{.Architecture}}' python:3.13-slim
```

Your platform may be `linux/amd64` or `linux/arm64`, depending on your computer.

Remove the second name. The image stays, because its first name still points to it:

```bash
docker image rm sketchcart.example/python:3.13-slim
docker image ls python
```

### Understanding and using Docker Compose

[`compose.yaml`](compose.yaml) holds the same settings as the `docker run` command, written down once. Check that Compose is there, start the application, look at it, and stop it:

```bash
docker compose version
docker compose up --detach
docker compose ps
docker compose down
```

While it runs, <http://localhost:8000> says `Message: Hello from Compose`. `docker compose down` removes the container and the network that Compose created.

[`compose.two.yaml`](compose.two.yaml) describes two services that use the image you already built. `--file` names the file to read:

```bash
docker compose --file compose.two.yaml up --detach
docker compose --file compose.two.yaml ps
```

Open <http://localhost:8000> and <http://localhost:8001>: one says `Hello from A`, the other `Hello from B`. Stop both with one command:

```bash
docker compose --file compose.two.yaml down
```

## Clean up

Nothing exists in Azure. To remove what this section left on your machine:

```bash
docker image rm sketchcart-web:1.0 sketchcart-web:1.1
rm -rf .venv
```
