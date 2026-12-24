# 1D · ACR Tasks and automated image builds

Azure builds SketchCart's image for you: on demand, on every commit to GitHub, when its base image changes and on a schedule. At the end you put a build made this way on the web app, on purpose. It is the same app (`app.py`), the same registry and the same web app as in [Azure Container Registry](../1B-container-registry/) and [App Service](../1C-app-service/), all in `rg-demo-ai200-m1-acr`.

![What you build in this section: a commit on GitHub starts an ACR task that builds SketchCart's image and pushes it to your registry, and you deploy the new tag to your web app](images/what-you-build.png)

## Starting state

You need the source in this folder (`app.py`, `requirements.txt`, `Dockerfile`, `.dockerignore`, `Dockerfile-base`, `acr-task.yaml`), a signed-in Azure CLI (`az login`), Docker only if your subscription is on Azure free credits, and a GitHub account for the labs from *Put our application code on GitHub* on. The labs start from a registry that holds `sketchcart-web`.

`setup.sh` is the same command whether you come from the sections before, skip ahead, or come back after deleting everything. It takes your registry when it still exists, makes only what is missing (the group, the registry, the images `1.0` and `1.1`, the identity `id-sketchcart-app` with `AcrPull`), and writes `.env` in this folder:

```bash
az login
./setup.sh
source .env
```

> **On an Azure free account?** Microsoft's docs say: "Azure Container Registry task runs are temporarily paused from Azure
> free credits." The labs from *Build an image in Azure using az acr build* onwards use ACR Tasks, so on free credits they
> are refused: watch them instead. `setup.sh` still works, because it builds with Docker when a task run is refused.

Run every command from this folder, in one Bash terminal, unless a lab says otherwise.

## What each lab starts from

| Lab | What it starts from |
|---|---|
| Build an image in Azure using az acr build | the registry (`./setup.sh`) |
| Run a container using az acr run | the registry with `sketchcart-web:1.0` (`./setup.sh`) |
| Build, test and push using multi-step ACR Tasks | the registry (`./setup.sh`) |
| Put our application code on GitHub | nothing in Azure: a GitHub account |
| Create a reusable ACR Task and run it manually | the registry, and your GitHub repository |
| Automatically rebuild an image when the code changes | the task from the lab before |
| Automatically rebuild when the base image changes | the registry, and your GitHub repository (public) |
| Schedule ACR Tasks using cron expressions | the task from the lab before |
| Combine triggers and verify automated builds | the base image and the two tasks of the labs before, your GitHub repository and its token |
| Deploy an automatically built image to Azure App Service | the task of the lab before, your GitHub repository, and the web app (`./start-at.sh webapp` if you deleted it or never made it) |

## Lectures

| Lecture | Files |
|---|---|
| Why build in Azure? Understanding the types of ACR Tasks | this README: the task kinds table |
| Build an image in Azure using az acr build | `Dockerfile`, `app.py` |
| Run a container using az acr run | this README |
| Build, test and push using multi-step ACR Tasks | `acr-task.yaml` |
| Source triggers, webhooks and pull requests | this README: the two webhooks |
| Put our application code on GitHub | `app.py`, `requirements.txt`, `Dockerfile`, `.dockerignore` |
| Create a reusable ACR Task and run it manually | `Dockerfile`, your GitHub repository |
| Automatically rebuild an image when the code changes | `app.py`, your GitHub repository |
| Base image updates and ACR Artifact Cache | this README: what starts a rebuild, and when |
| Automatically rebuild when the base image changes | `Dockerfile`, `Dockerfile-base` |
| Schedule ACR Tasks using cron expressions | this README |
| Combine triggers and verify automated builds | this README |
| Deploy an automatically built image to Azure App Service | `smoke-test.yaml`, `start-at.sh`, your GitHub repository |
| Wrap-up: Azure Container Registry and ACR Tasks | no files |

### Why build in Azure? Understanding the types of ACR Tasks

An **ACR Task** is a feature of the registry: you hand Azure the source code, and the registry builds and pushes the image on its own machines. Nothing runs on your computer, in GitHub Actions or in Azure DevOps. Tasks come in three kinds, and a triggered task can start in more than one way:

| Kind | What starts it | Command in this section |
|---|---|---|
| Quick task | You, once | `az acr build`, `az acr run` |
| Automatically triggered task | A **commit** (on by default) or a **pull request** (off by default) in a Git repository | `az acr task create --context <repo URL>` |
| | The **base image** changes (on by default) | the same task, no extra flag |
| | A **timer**: a cron schedule, in UTC | `az acr task timer add`, `--schedule` |
| Multi-step task | Any of the above: "multi-step" says what a run does, not what starts it | `acr-task.yaml` |

Three triggers rebuild an image on their own: a source code **commit**, a **base image** update and a **timer**. A pull request trigger builds the proposed change to check it before it is merged.

Some things sound like triggers or builders and are neither:

- A **registry event** and its **webhook** (`az acr webhook`): a push or a delete in the registry is only a notice, and the webhook sends it to a URL. It builds nothing.
- An **Artifact Cache rule** caches images from another registry. It builds nothing.
- **Docker Compose** runs several containers together on one machine. It is not a build service.

### Build an image in Azure using az acr build

`az acr build` is `docker build` and `docker push` with Azure as the machine. Your computer only uploads the folder: the build context. No Docker is needed locally, and the Dockerfile does not change.

```bash
source .env
az acr build \
  --registry "$REGISTRY" \
  --image sketchcart-web:2.0 \
  --build-arg IMAGE_TAG=2.0 \
  .
```

This is a **quick task**: an on-demand build and push in Azure, with no Docker engine on your computer and no trigger that starts it again. The log is the story: your folder is packed and uploaded, a run is queued with a **Run ID**, an agent signs in to your registry and runs your Dockerfile step by step, pushes the image, and ends with `Run ID: … was successful after …`. The `.` at the end is the context, the folder you hand over (`.dockerignore` is honoured). `--registry` takes the registry name; `--image` takes no login server, ACR adds it. By default ACR Tasks builds for Linux and AMD64, so an Apple-silicon Mac needs no `--platform` here.

Now find it in the portal: under **Repositories > `sketchcart-web`** there is a new tag, `2.0`, and under **Services > Tasks > Runs** there is a run with the same Run ID. Select the Run ID to read its log again. Open the tag `2.0`: its digest is the one the log lists near the end, so it is the image this run built.

Tag with the run's own ID so every build gets a name that is never reused, then list the runs:

```bash
az acr build \
  --registry "$REGISTRY" \
  --image "sketchcart-web:{{.Run.ID}}" \
  .
az acr task list-runs --registry "$REGISTRY" --output table
az acr repository show-tags --name "$REGISTRY" --repository sketchcart-web --output table
```

Each quick build is a row in the run list, and the tag list now has a tag equal to that Run ID; the portal shows both on the same two pages. Run logs are stored for 30 days: `az acr task logs --registry "$REGISTRY"` prints the last run's log. You can give `--image` twice in one command to get both a release number and the Run ID as tags.

That one command meets the three needs of a production build: a **unique version tag** (the Run ID, never reused), a sign-in handled by ACR Tasks (no registry password is typed or stored), and the image **stored in the registry**.

Notes: anything on the command line, `--build-arg` values included, may be logged by ACR, so never pass a secret that way (`--secret-build-arg` exists for that). On Azure free credits, task runs are paused (see the starting state). If your registry used the ABAC permissions mode, `az acr build` and `az acr run` would need `--source-acr-auth-id [caller]`; this registry does not.

### Run a container using az acr run

`az acr build` stops at the registry. `az acr run` goes on: it runs a container, in Azure, from an image in your registry. `$Registry` stands for your registry's login server; the single quotes keep your shell from expanding it. The last words are what the container runs, as in `docker run`, and `/dev/null` means there is no source folder to upload.

See first what your shell does with `$Registry`. These two lines run only in your own terminal:

```bash
source .env
echo "$Registry"    # an empty line: your shell has no variable with this name
echo '$Registry'    # the text itself
```

Without the single quotes your shell would remove the placeholder before Azure ever saw it. Now run the container:

```bash
az acr run \
  --registry "$REGISTRY" \
  --cmd '$Registry/sketchcart-web:1.0 python --version' \
  /dev/null
```

The log shows the agent signing in to your registry, starting the container, and its output: the Python version inside your image, then `Run ID: … was successful`. Nothing ran on your computer. In the portal the run is under **Services > Tasks > Runs**, and `sketchcart-web` has no new tag: this run used an image, it did not make one. Successful means that the command ended without an error; you decide whether the answer is right.

It suits a quick check or a short maintenance job. It does not host an app: a run has a time limit and gives you a log, not a website. `az acr run` is on demand too: you start it, and nothing starts it again. If you built `2.0` in the lab before, run the command again with `sketchcart-web:2.0`.

### Build, test and push using multi-step ACR Tasks

`az acr build` pushes as soon as the build succeeds, so a check afterwards comes too late: the image is already in the registry. A **multi-step task** puts the test in the middle. The steps are in `acr-task.yaml`:

| Step | What it does |
|---|---|
| `build` | builds the image and names it `$Registry/sketchcart-web:$ID`. In a task file this step does not push |
| `cmd` | starts a container from that image and asks the app for `/health`. Any answer but status 200 is an error |
| `push` | pushes the same image |

- `$Registry` is your registry's login server and `$ID` is the run's ID. Azure fills both in; they need `version: v1.1.0`. No quotes are needed around `$Registry` here: your shell does not read the file.
- The steps run from top to bottom. A failed test stops the run, so a broken image is never pushed.
- `disableWorkingDirectoryOverride: true` starts the test in the image's own folder. By default a step starts in the folder with the uploaded files, and the test would read that `app.py`, not the one inside the image.
- The test shows that the app loads with the image's packages and answers a request. It does not start Gunicorn or check the page.

The folder is uploaded this time, because there is something to build:

```bash
source .env
az acr run \
  --registry "$REGISTRY" \
  --file acr-task.yaml \
  .
```

The log shows the three steps in their order (Azure numbers them from 0), with `health check passed` before the push. In the portal the run is under **Services > Tasks > Runs**, and **Repositories > `sketchcart-web`** has one more tag, the Run ID: that image was built, tested and only then pushed.

Now see the test stop an image. In `app.py` in this folder, change `@app.get("/health")` to `@app.get("/status")`, save, and run the same `az acr run` command. The build succeeds, the test stops with `AssertionError`, and nothing is pushed: no tag has this Run ID. Then change the line back to `/health` and save, because the next labs use this file.

### Source triggers, webhooks and pull requests

A **source-triggered task** knows a Git repository and a branch. Two things can start it:

| Trigger | Starts when | Default | Use it to |
|---|---|---|---|
| Commit | a commit reaches the branch on GitHub | on | build a new image of the agreed code |
| Pull request | a pull request is opened or updated | off | check a proposed change before it is merged, with `--no-push true` so it pushes nothing |

`--no-push` belongs to the whole task, so the pull request check and the commit build are two tasks.

A **webhook** is a message one service sends to a web address when something happens. Two of them are easy to mix up:

| Webhook | Direction | When | What it does |
|---|---|---|---|
| In your **Git repository** (the task adds it) | GitHub to Azure | before the build, on a commit | starts the task |
| In your **registry** (`az acr webhook`, the portal's Webhooks page) | registry to any address you give | after a push or a delete | tells others; it builds nothing |

App Service's **Continuous deployment** switch in the Deployment Center uses a registry webhook: switched on, it adds one to your registry.

So "build on every commit" needs a source-triggered task, and "tell another system about a new image" needs a registry webhook. The task needs a repository Azure can reach (GitHub or Azure DevOps, not GitHub Enterprise) and a token that lets it add the webhook. None of GitHub Actions, Azure DevOps, Docker Compose or your laptop is part of an ACR Task: the build runs in the registry.

### Put our application code on GitHub

ACR Tasks can only watch code that Azure can reach, so your code needs a home on GitHub. You need a GitHub account and Git: `git --version` prints a version when it is installed (<https://git-scm.com/downloads> if not). Make a new folder outside this repository and copy the app into it, so your repository holds just the app. Check `app.py` first: `VERSION` is `"1.0"` and the health route is `/health`.

```bash
mkdir ~/sketchcart-web
cp app.py requirements.txt Dockerfile .dockerignore ~/sketchcart-web/
cd ~/sketchcart-web
```

Open the new folder in VS Code (**File > Open Folder**) and add a file named `.gitignore` with three lines. Git leaves these out of every commit:

```text
.venv/
__pycache__/
.env
```

On github.com, create a new **public** repository named `sketchcart-web`. Do not add a README, a `.gitignore` or a licence: the repository must be empty. Keep the other settings, also the hash algorithm, as GitHub suggests them. A new account must verify its email address first. Record the files on your computer first, in a terminal in the new folder:

```bash
git init -b main
ls -a
git status
git add .
git status
git commit -m "SketchCart web 1.0"
```

The page on GitHub is still empty: a **commit** is on your computer until you **push** it. Copy the repository's address from that page, then send the commit:

```bash
git remote add origin https://github.com/<your GitHub user name>/sketchcart-web.git
git push -u origin main
```

- `git add .` stages the files for the first commit; `.gitignore` keeps `.env` and the virtual environment out of it. The first `git status` lists five untracked files, the second the same five as "Changes to be committed". Never add passwords or keys to a repository.
- `git init -b main` names the first branch `main`, which is what an empty GitHub repository expects.
- `ls -a` also lists the names that begin with a dot. The new `.git` folder holds the history.
- `git remote add origin` saves the repository's address under the name `origin`. In `git push -u origin main`, `-u` makes later `git push` commands on this branch go to the same place.
- If `git commit` says "Author identity unknown", run `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`, then commit again. Both are visible in a public repository; GitHub can give you a no-reply address (**Settings > Emails**).
- GitHub no longer accepts your account password for Git. The first `git push` may sign you in through a browser window: that window comes with Git for Windows, or with Git Credential Manager if you installed it. On WSL, or when the terminal asks for a password, run `gh auth login` (GitHub CLI) first: choose GitHub.com, then **HTTPS**, and answer yes to signing in Git with your GitHub credentials. Or paste a personal access token as the password.

Reload the repository on GitHub: the files are there. The short identifier next to the commit message is the one `git commit` printed. This address, with the branch after `#`, is the **source repository context** the next lab hands to a task:

```text
https://github.com/<your GitHub user name>/sketchcart-web.git#main
```

### Create a reusable ACR Task and run it manually

A **task** is a standing order stored in the registry: build this repository's Dockerfile into this image name. Creating it builds nothing. Each time it is carried out is a **run**, with its own Run ID and log. Run it once by hand first: then you know that the build works before you wait for a commit to start it.

The task will listen for commits through a webhook on your repository, and to add it ACR Tasks needs a GitHub personal access token. Create a **classic** token at <https://github.com/settings/tokens/new>: a description such as `ACR Tasks demo`, a short expiry, and for a public repository the scopes `repo:status` and `public_repo` (not the whole `repo` box). GitHub also offers fine-grained tokens; Microsoft's instructions for ACR Tasks name the scopes of a classic one, so this lab uses that. Copy it at once and keep it in a password manager: *Combine triggers and verify automated builds* needs it again. In the terminal it goes into a variable, typed without echo, never into a file. In this section's folder:

```bash
source .env
echo "$REGISTRY"
GIT_USER=<your GitHub user name>
echo "$GIT_USER"
read -rs GIT_PAT
```

`read` waits for you to type and keeps it in `GIT_PAT`; `-s` shows nothing while you type, and `-r` keeps the text exactly as typed. Paste the token and press Enter. Then create the task. `{{.Run.ID}}` makes every build's tag unique, and the branch follows `#` in the repository address:

```bash
az acr task create \
  --registry "$REGISTRY" \
  --name sketchcart-web-commit \
  --image 'sketchcart-web:{{.Run.ID}}' \
  --context "https://github.com/$GIT_USER/sketchcart-web.git#main" \
  --file Dockerfile \
  --git-access-token "$GIT_PAT"
```

- `--name` names the task, and `--image` names what each run pushes.
- `--context` is the repository and branch to watch, `--file` is the Dockerfile in it.
- `--git-access-token` hands over your token; only the variable's name is on the command line you see. The token is still part of the command, and Microsoft warns that values on the command line may be logged, so give it the narrowest scope and a short expiry, and delete it when you are done.

The output shows the task as `Enabled`, with a source trigger for `commit`. Its `imageNames` still contains `{{.Run.ID}}`: nothing has run yet. This is a **source-triggered task**: its context is a Git repository, and a commit to that repository starts it. Creating it, with the repository as `--context`, is the one setup step; the `git push` of the next lab only exercises it. Read the triggers the task holds (`--query trigger` prints only that part of the task):

```bash
az acr task show --registry "$REGISTRY" --name sketchcart-web-commit --query trigger
```

It lists a base image trigger and a source trigger for `commit`, both `Enabled`. In the portal, **Services > Tasks** now lists `sketchcart-web-commit`, and there is no new run and no new tag yet. Run the task once by hand:

```bash
az acr task run \
  --registry "$REGISTRY" \
  --name sketchcart-web-commit
```

A manual run streams its log to your terminal: Azure takes the code from GitHub, nothing is uploaded from your computer. In the portal the run is under **Services > Tasks > Runs**, and `sketchcart-web` has a tag with its Run ID. The task stays in the registry, so you can run it again at any time. Near the end of the log, `git-head-revision` names the commit that was built. It begins with the short identifier GitHub shows next to your commit message.

### Automatically rebuild an image when the code changes

The task from the lab before is waiting for a commit. Note the newest Run ID under **Services > Tasks > Runs**, then change the code in `~/sketchcart-web` (not the copy in this folder) and push it:

```bash
cd ~/sketchcart-web
# edit app.py: change VERSION = "1.0" to VERSION = "1.1", then
git add app.py
git commit -m "Version 1.1"
git push
```

Note the short identifier `git commit` prints. Near the end of the run's log, `git-head-revision` begins with the same characters: that run was built from your commit.

Now start nothing yourself. In the portal, refresh **Services > Tasks > Runs**: a new run of the task appears, started by the commit. Open it for its log, then find its Run ID as a new tag under **Repositories > `sketchcart-web`**. With the CLI:

```bash
az acr task list-runs --registry "$REGISTRY" --output table
az acr task logs --registry "$REGISTRY" --run-id <the new Run ID>
```

A commit-triggered run does not stream its log to your terminal: read it with `az acr task logs`. Without `--run-id`, the command shows the newest run, which may be another one. The run list gets a row for the task with its trigger shown, and `az acr repository show-tags` has one more tag, the new Run ID. On GitHub the webhook is under the repository's **Settings > Webhooks**. That webhook belongs to the task. The registry's own webhooks are a separate list, and you have created none. In the portal: **Services > Webhooks**, an empty list. With the CLI:

```bash
az acr webhook list --registry "$REGISTRY"
```

No run? Check in this order: the commit is on `main` on GitHub; the webhook's **Recent deliveries** (GitHub keeps 3 days); the task is enabled and watches `main`. A run but no new image? Read the log of that run.

The build you just read ran in your registry. No GitHub Actions, no Azure DevOps, no Docker on your machine.

See your change in the image Azure built. In this section's folder:

```bash
source .env
echo "$LOGIN_SERVER"
az acr login --name "$REGISTRY"
docker run --rm \
  --publish 8000:8000 \
  --platform linux/amd64 \
  "$LOGIN_SERVER/sketchcart-web:<the new Run ID>"
```

<http://localhost:8000> says `Version: 1.1`. That is the version in the code; the image tag `1.1` of an earlier lab has nothing to do with it. `Image tag` says `dev`, the Dockerfile's default, because the task passes no `IMAGE_TAG`. Stop with Control C.

**Optional: a pull request.** A commit is not the only way to start a task from a repository. A **pull request trigger** builds the proposed change before it is merged. It is off by default, it needs the same token, and `--no-push true` makes it build to validate and push nothing. Create a second task for it, with the commit and base image triggers off:

```bash
az acr task create \
  --registry "$REGISTRY" \
  --name sketchcart-web-pr \
  --image 'sketchcart-web:{{.Run.ID}}' \
  --context "https://github.com/$GIT_USER/sketchcart-web.git#main" \
  --file Dockerfile \
  --arg IMAGE_TAG=pr-check \
  --commit-trigger-enabled false \
  --base-image-trigger-enabled false \
  --pull-request-trigger-enabled true \
  --no-push true \
  --git-access-token "$GIT_PAT"
```

Now propose a change: make a branch, change the code, push the branch and open a pull request on GitHub from `pr-check` into `main`:

```bash
cd ~/sketchcart-web
git switch -c pr-check
# edit app.py: change VERSION = "1.1" to VERSION = "1.2", then
git add app.py
git commit -m "Version 1.2"
git push -u origin pr-check
```

Read the run list again. The pull request starts a run of `sketchcart-web-pr`, which builds the image to check it and pushes nothing:

```bash
az acr task list-runs --registry "$REGISTRY" --output table
```

Close the pull request without merging it, go back to `main`, and delete the task:

```bash
git switch main
az acr task delete --registry "$REGISTRY" --name sketchcart-web-pr --yes
```

Remember the limits: ACR Tasks does not support commit triggers on GitHub Enterprise repositories; a rebuilt image only lands in the registry, and nothing redeploys an app that runs the old tag.

### Base image updates and ACR Artifact Cache

Your image's base can change while your code does not: a patch to `python`, for example. A task watches the base images it discovers while building, and rebuilds your image when one changes. A base in your own registry triggers a run immediately; a base on Docker Hub is only checked every 10 to 60 minutes, so Microsoft's advice is to keep your base images in your own registry. The next lab keeps its base there.

- **The task has to run once first.** It learns its base image while it builds. A task that never ran does not react.
- **The tag has to stay the same.** The task follows the tag in the `FROM` line. A fix under `3.13` starts it; a new tag, `3.14`, does not. So a base image keeps a stable tag, and your own builds get unique ones.
- **The result is a new image in the registry.** The app that is already running does not change.

`sketchcart-web-commit` already follows `python:3.13-slim` on Docker Hub, because it has run.

**Artifact Cache** does another job. A cache rule connects a repository of another registry, such as Docker Hub, to a repository name in yours. You pull through your registry, which fetches the image the first time and keeps a copy. That helps with Docker Hub's download limits and when Docker Hub cannot be reached. Your `FROM` line has to name your registry's address and the repository of the rule, or the build still downloads from Docker Hub. In the portal: **Services > Cache**. A rule for Docker Hub needs a Docker Hub sign-in. Check that your pricing plan includes Artifact Cache (Microsoft's pages disagree about Basic). It builds nothing: rebuilding your image when its base changes is the work of an ACR Task.

### Automatically rebuild when the base image changes

Go back to this section's folder, where `Dockerfile-base` is (not the copy in `~/sketchcart-web`). `Dockerfile-base` is a small base of its own. Build it in your registry, under a stable tag:

```bash
source .env
echo "$REGISTRY"
az acr build \
  --registry "$REGISTRY" \
  --image base/python:3.13 \
  --file Dockerfile-base \
  .
```

In the portal there is a second repository, `base/python`. Open its tag `3.13` and note the first characters of the digest.

Create a second task from the same repository. Its build argument points `FROM` at that base, and the commit trigger is off so only the base can start it (it needs no token because the repository is public):

```bash
GIT_USER=<your GitHub user name>
echo "$GIT_USER"
echo "$LOGIN_SERVER"
az acr task create \
  --registry "$REGISTRY" \
  --name sketchcart-web-base \
  --image 'sketchcart-web:{{.Run.ID}}' \
  --context "https://github.com/$GIT_USER/sketchcart-web.git#main" \
  --file Dockerfile \
  --arg BASE_IMAGE="$LOGIN_SERVER/base/python:3.13" \
  --commit-trigger-enabled false
```

In the output there is no source trigger, and the base image trigger is `Enabled`, although the command does not mention it.

Run the task once by hand. A task only learns its base image when it builds, so this first run is required:

```bash
az acr task run \
  --registry "$REGISTRY" \
  --name sketchcart-web-base
```

Near the end of the log, `runtime-dependency` names `base/python:3.13` with the digest you noted: the task now knows its base. Note the first characters of `git-head-revision` too.

Take its Run ID, from the log or from **Services > Tasks > Runs**, and read which release of the base is inside that image:

```bash
az acr run \
  --registry "$REGISTRY" \
  --cmd '$Registry/sketchcart-web:<run-id> printenv BASE_RELEASE' \
  /dev/null
```

It prints `1`.

Now patch the base: build it again under the same tag, with a new `BASE_RELEASE`. Then refresh **Services > Tasks > Runs** in the portal, or list the runs, again after a minute if no new row has appeared:

```bash
az acr build \
  --registry "$REGISTRY" \
  --image base/python:3.13 \
  --build-arg BASE_RELEASE=2 \
  --file Dockerfile-base \
  .
az acr task list-runs --registry "$REGISTRY" --output table
```

A new run of `sketchcart-web-base` appears by itself, and its TRIGGER column says `Image Update`: the base changed and ACR Tasks rebuilt the dependent image. In the log of that run, `git-head-revision` is the same as before and the digest of `runtime-dependency` is the new one: same code, new base. Run the new image in Azure to see the patched base inside it, using the Run ID of that row (not the one of the base build):

```bash
az acr run \
  --registry "$REGISTRY" \
  --cmd '$Registry/sketchcart-web:<run-id> printenv BASE_RELEASE' \
  /dev/null
```

It prints `2`. The code is the same, and the earlier image still has `1`: a rebuild makes a new image, it does not repair the old one. A new tag on the base does not trigger the task, only a changed image under the tag the Dockerfile uses, which is why base images keep stable tags.

The `sketchcart-web-base` task relies on the default: `--base-image-trigger-enabled` is on unless you turn it off. The trigger works for a base image in your registry, and for one on Docker Hub or the Microsoft Container Registry, which ACR checks every 10 to 60 minutes. It needs a stable tag and one manual run first, as in this lab.

No run? Check in this order: the base build succeeded and used the tag `3.13`; the digest behind the tag has changed; the task's last successful run names `base/python` in `runtime-dependency`.

### Schedule ACR Tasks using cron expressions

A **timer trigger** starts a task at set times, whether or not anything changed. The schedule is a cron expression: five fields, always read in **UTC**.

| Schedule | minute | hour | day of the month | month | day of the week | Means |
|---|---|---|---|---|---|---|
| `0 3 * * *` | 0 | 3 | every | every | every | 03:00 UTC, every day |
| `*/5 * * * *` | every 5th | every | every | every | every | every five minutes |
| `30 9 * * 1-5` | 30 | 9 | every | every | Monday to Friday | 09:30 UTC on weekdays |

`* 3 * * *` is not 03:00: a star in the minute field means every minute, so it runs 60 times. Convert your local time to UTC first, and the day of the week too: 03:00 in India is `30 21 * * *`, the day before.

Why build when nothing changed? `requirements.txt` fixes the versions of Flask and Gunicorn, but not of the packages Flask brings along. A scheduled build can pick up a newer one, if the versions allow it and the install step runs again instead of coming from a cache; the commit and base image triggers do not see it. It is no promise that everything is up to date: test the image as you would any other.

Give the task of the lab before a timer that fires every five minutes, so you do not have to wait for the night. The quotes matter: without them your shell reads `*` as file names.

```bash
source .env
echo "$REGISTRY"
az acr task timer add \
  --registry "$REGISTRY" \
  --name sketchcart-web-base \
  --timer-name every-five-minutes \
  --schedule "*/5 * * * *"
az acr task timer list --registry "$REGISTRY" --name sketchcart-web-base
```

After the next five-minute mark on the clock, refresh **Services > Tasks > Runs** in the portal: a new run of `sketchcart-web-base`, and a new tag with its Run ID. `az acr task list-runs --registry "$REGISTRY" --output table` shows its TRIGGER as `Timer`. At the end of its log, `git-head-revision` and the digest of `runtime-dependency` are the same as in the `Image Update` run: same code, same base, a new tag. Whether the content changed too, you see by comparing the digests of the two tags.

Now remove the timer. It does not check whether anything changed: every five minutes is 288 images a day. The second command must print an empty list:

```bash
az acr task timer remove \
  --registry "$REGISTRY" \
  --name sketchcart-web-base \
  --timer-name every-five-minutes
az acr task timer list --registry "$REGISTRY" --name sketchcart-web-base
```

Wait for the next five-minute mark and refresh **Runs**: no new `Timer` row. To switch a timer off and keep it instead of removing it: `az acr task timer update --registry "$REGISTRY" --name sketchcart-web-base --timer-name every-five-minutes --enabled False`.

`az acr task create --schedule` sets a timer when the task is created. A scheduled task is also how a registry cleans up old images, for example with `acr purge`.

### Combine triggers and verify automated builds

One task can hold all three rebuild triggers: a source code commit, a base image update and a timer. First delete the two old tasks, or one commit would start two builds. The old commit task also builds on Python from Docker Hub, because it has no `BASE_IMAGE` build argument, and the base task ignores commits: neither builds new code on your own base at once. The images they built stay:

```bash
source .env
echo "$REGISTRY"
az acr task delete --registry "$REGISTRY" --name sketchcart-web-commit
az acr task delete --registry "$REGISTRY" --name sketchcart-web-base
```

Each command asks for confirmation: answer `y`.

Then create the one task. The commit and base image triggers are on by default; `--schedule` adds the timer. In a new terminal, run `source .env` again. Set your GitHub user name and your token (*Create a reusable ACR Task and run it manually*):

```bash
GIT_USER=<your GitHub user name>
echo "$GIT_USER"
echo "$LOGIN_SERVER"
read -rs GIT_PAT
```

```bash
az acr task create \
  --registry "$REGISTRY" \
  --name sketchcart-web-all \
  --image 'sketchcart-web:{{.Run.ID}}' \
  --context "https://github.com/$GIT_USER/sketchcart-web.git#main" \
  --file Dockerfile \
  --arg BASE_IMAGE="$LOGIN_SERVER/base/python:3.13" \
  --schedule "0 3 * * *" \
  --git-access-token "$GIT_PAT"
```

Check what it will react to. The TRIGGERS column lists the base image, the source (the commit) and the timer; the second command shows the timer's schedule. A registry event or a webhook is not among them:

```bash
az acr task show --registry "$REGISTRY" --name sketchcart-web-all --output table
az acr task timer list --registry "$REGISTRY" --name sketchcart-web-all
```

The timer has the name `t1`, because `--schedule` gave it none. `Enabled` does not mean proven: the base image trigger works only after the first build.

Prove it with a commit first. This run also teaches the task its base image, so it has to succeed before you go on:

```bash
cd ~/sketchcart-web
# edit app.py: change VERSION to "1.2", then
git add app.py
git commit -m "Version 1.2"
git push
```

Refresh **Services > Tasks > Runs** until the run of `sketchcart-web-all` says it succeeded. Then go back to this section's folder and change the base, under the same tag:

```bash
source .env    # in this section's folder
echo "$REGISTRY"
az acr build \
  --registry "$REGISTRY" \
  --image base/python:3.13 \
  --build-arg BASE_RELEASE=3 \
  --file Dockerfile-base \
  .
```

Two new runs appear: the base build you started, and a run of `sketchcart-web-all` that the image update started. `sketchcart-web` has two new tags, one for each run of the task. Compare the end of the two logs of `sketchcart-web-all`: the same `git-head-revision`, another digest in `runtime-dependency`. The trigger decides when; the task decides what is built.

Every rebuild gets a tag of its own, and its content can differ from the build before, even for the same code: compare the digests. A rebuild never pins a deployment; only the digest does.

What none of the three sees: a new Python on Docker Hub. The task builds on `base/python`, so somebody (or one more task) has to build that base again.

### Deploy an automatically built image to Azure App Service

Your task puts a new image in the registry and stops there. The web app still runs the image you gave it in *Deploy a new container image version to App Service*. Building and testing every change is **continuous integration**; putting a build on the app that serves people is **deployment**, and here you do it on purpose. If every build went to the app by itself, that would be **continuous deployment**.

If you deleted the web app, or never made it, make it now. A web app that is still there is left as it is. If you deleted the whole resource group, the script does not make the base image and the task again: repeat *Automatically rebuild when the base image changes* and *Combine triggers and verify automated builds* before you go on.

```bash
./start-at.sh webapp
source .env
```

Open `https://$HOST` (`echo "https://$HOST"`) and note the version on the page. Then change one line of code, in `~/sketchcart-web` (not the copy in this folder): raise `VERSION` by one, from `"1.2"` to `"1.3"` if you did the lab before. Commit and push it:

```bash
cd ~/sketchcart-web
# edit app.py: change VERSION, then
git add app.py
git commit -m "Version 1.3"
git push
cd -
```

Note the short identifier that `git commit` prints: `git-head-revision` at the end of the run's log begins with it. Take that run, not simply the newest one, because the nightly timer builds too.

In the portal, the registry's **Services > Tasks > Runs**: the commit started a run of `sketchcart-web-all`. When it has succeeded, its Run ID is a new tag under **Repositories > `sketchcart-web`**. The web app has not changed yet: reload its page and see.

A successful build says that the image could be made, not that the app works. Test it first, in Azure, in this section's folder. `smoke-test.yaml` has one step: it starts a container from the image and asks the app for `/` and `/health`:

```bash
source .env
RUN_ID=<the Run ID of your build>
az acr run \
  --registry "$REGISTRY" \
  --file smoke-test.yaml \
  --set tag="$RUN_ID" \
  /dev/null
```

- `--file` is the task file, read from this folder. `--set` fills in `{{.Values.tag}}` in it, so the same file tests any image.
- `/dev/null` means that no code is sent: the image is already in the registry.

The log says `Smoke test passed`. If a check fails, the run fails: do not deploy that image. The test is a run of its own, with its own Run ID. **It is not the tag of an image**: deploy the Run ID of the build.

Now deploy that build. In the portal: the web app, **Deployment Center**, set **Tag** to the Run ID, **Save**. The same in the CLI:

```bash
az acr task list-runs --registry "$REGISTRY" --output table
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP" \
  --container-image-name "$LOGIN_SERVER/sketchcart-web:<run-id>" --output none
```

The app restarts and pulls the new image with its identity, `id-sketchcart-app`: give it a few minutes and reload. The page shows your new `Version`. `Image tag` now says `dev`, the Dockerfile's default, because the task passes no `IMAGE_TAG` build argument; the version line and the tag in **Deployment Center** tell you which build runs.

**Continuous deployment** in Deployment Center would not have deployed this build: it reacts to a push of the selected tag, and the task gives every build a new tag.

## Stop for today, or finish

The web app's plan is billed for every hour it exists, the Basic registry per day, and a task with a timer keeps building every night.

| You | Do this | What it costs |
|---|---|---|
| **Go on now** to the next lab | keep everything | the plan, the registry, the task runs |
| **Stop for a while** | switch the tasks off, delete the web app and its plan, keep the registry | the registry, billed per day |
| **Stop for long**, or finished with these three sections | delete the resource group, then clean up GitHub | nothing |

**Stop for a while.** List the tasks, then switch off each one you have (a disabled task runs on no trigger). Then delete the web app and its plan:

```bash
source .env
az acr task list --registry "$REGISTRY" --output table
az acr task update --registry "$REGISTRY" --name sketchcart-web-all --status Disabled
az webapp delete --resource-group "$RESOURCE_GROUP" --name "$APP" --keep-empty-plan
az appservice plan delete --resource-group "$RESOURCE_GROUP" --name "$PLAN" --yes
```

To come back: `./start-at.sh webapp` makes the web app again, and `az acr task update --registry "$REGISTRY" --name sketchcart-web-all --status Enabled` switches the task on.

**Stop for long, or finish.** The next module makes its own resources, so this is how you leave these three sections. In the portal: **Resource groups**, `rg-demo-ai200-m1-acr`, look through the list first, then **Delete resource group** and type its name. It removes the registry, its images, the tasks, the identity, the web app and its plan, and cannot be undone. With the CLI:

```bash
az group delete --name rg-demo-ai200-m1-acr --yes --no-wait
```

Azure does not clean up GitHub. In your repository, **Settings > Webhooks**, delete the webhooks ACR Tasks added, if they are still there. Delete the personal access token at <https://github.com/settings/tokens>. You can keep the repository.

On your computer, in this folder:

```bash
rm -f .env ../1B-container-registry/.env ../1C-app-service/.env
unset GIT_PAT
```

To come back: `./setup.sh` makes the group, the registry, the images and the identity again, and `./start-at.sh webapp` the web app. The base image and the task are not made by the scripts: make the base again in *Automatically rebuild when the base image changes*, then the task in *Combine triggers and verify automated builds*, with a new GitHub token.

**Cost:** a registry is billed per day while it exists, even when empty; an App Service plan for every hour, even when its app is stopped. The resource group is the thing to delete when you stop.
