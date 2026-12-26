# 5B · Azure Kubernetes Service

Azure Kubernetes Service (AKS) gives you a Kubernetes cluster whose control plane Azure runs for you, on nodes that are virtual
machines in your subscription. In this section you create a cluster, deploy a highly available Python API to it from YAML
manifests (the web app of our made-up online shop SketchCart: three pods behind one public address, a second Service that only
the cluster can reach, and an autoscaler that adds pods when the CPU is busy), roll out a new version by changing the manifest
and roll it back, give the pods settings and a secret, and troubleshoot a pod that will not start, a container that restarts
again and again, a pod that is never ready, and a Service that reaches nothing. The page shows the version, the image tag, the
message, whether a secret arrived, and which pod answered, so you can see every step.

![What you build in this section: an AKS cluster that pulls SketchCart's web app from your registry and runs it as a Deployment of three pods behind a public Service, an internal Service and an autoscaler](images/what-you-build.png)

**An AKS cluster costs money for as long as it exists, even when nothing is running on it.** The nodes are virtual machines billed by
the time they exist, and the Service gets a public IP address. Delete the resource group as soon as you finish (see
[Clean up](#clean-up)).

## Starting state

This section starts from a registry that already holds the image, because Azure Container Registry is taught in its own
section. `setup.sh` makes it, off camera:

- a resource group, `rg-demo-ai200-aks`
- a container registry with two images built from [`sketchcart-web/`](sketchcart-web/): `sketchcart-web:1.0` and `sketchcart-web:2.0`
- the `Microsoft.ContainerService` resource provider, registered in your subscription

The cluster is not made by the script: creating it is the first lab. Both images come from the same folder. In a real project
a new version means changed code; here the build argument `APP_VERSION` stands in for that, so one folder gives you the page as
version 1.0 and as version 2.0. The build argument `IMAGE_TAG` is the tag, shown on the page too.

```bash
az login
./setup.sh
```

`setup.sh` takes an optional resource group and location (`./setup.sh <resource-group> <location>`; the defaults are
`rg-demo-ai200-aks` and `eastus2`) and writes the names the labs use into `.env`. Run `source .env` in every new terminal.
You also need `kubectl`; if you do not have it, `az aks install-cli` installs it.

## Lectures

| Lecture | What it uses |
|---|---|
| Overview: Azure Kubernetes Service | no files: a concept |
| Kubernetes fundamentals: nodes, pods, deployments and services | no files: a concept |
| Create an AKS cluster and connect using kubectl | README section below |
| Deploy a Python API using Kubernetes YAML manifests | [`deployment.yaml`](deployment.yaml), [`service.yaml`](service.yaml), [`service-internal.yaml`](service-internal.yaml), [`load.py`](load.py) |
| Scale pods with the Horizontal Pod Autoscaler and run a Job | [`hpa.yaml`](hpa.yaml), [`job.yaml`](job.yaml), [`load.py`](load.py) |
| Perform a rolling update and inspect deployment rollout status | [`deployment.yaml`](deployment.yaml) (the rendered copy of it is the file you edit), README section below |
| Configure Kubernetes ConfigMaps and Secrets | [`configmap.yaml`](configmap.yaml), README section below |
| Troubleshoot failed pods using events, logs and probes | [`broken/deployment-bad-tag.yaml`](broken/deployment-bad-tag.yaml), [`broken/deployment-bad-liveness.yaml`](broken/deployment-bad-liveness.yaml), [`broken/deployment-bad-readiness.yaml`](broken/deployment-bad-readiness.yaml), [`sketchcart-web/Dockerfile`](sketchcart-web/Dockerfile) (the request lines of the log) |
| Troubleshoot service connectivity in AKS | [`broken/service-wrong-selector.yaml`](broken/service-wrong-selector.yaml), [`broken/service-wrong-targetport.yaml`](broken/service-wrong-targetport.yaml), [`service.yaml`](service.yaml), [`sketchcart-web/Dockerfile`](sketchcart-web/Dockerfile) (the port the app listens on) |

The labs continue from one another: each starts from what the one before it left running. In a new terminal, run `source .env` and
set `IP` again (the command is in the lab that deploys the API).

**Starting later in the section?** `start-at.sh` makes everything the labs before yours make, with the same commands, and writes the
names into `.env`:

| Lab | What it starts from |
|---|---|
| Create an AKS cluster and connect using kubectl | `./setup.sh` |
| Deploy a Python API using Kubernetes YAML manifests | the empty cluster, or `./start-at.sh deploy` |
| Scale pods with the Horizontal Pod Autoscaler and run a Job | version 1.0 with its two Services and no autoscaler, or `./start-at.sh scale` |
| Perform a rolling update and inspect deployment rollout status | version 1.0 with its Services and its autoscaler, or `./start-at.sh update` |
| Configure Kubernetes ConfigMaps and Secrets | version 1.0 again, after the rollback, or `./start-at.sh config` |
| Troubleshoot failed pods using events, logs and probes | the same, with its settings and its secret, or `./start-at.sh troubleshoot` |
| Troubleshoot service connectivity in AKS | the same, or `./start-at.sh troubleshoot` |

### Create an AKS cluster and connect using kubectl

```bash
source .env
az aks create --resource-group "$RESOURCE_GROUP" --name aks-sketchcart \
  --node-count 2 --generate-ssh-keys --attach-acr "$REGISTRY" --output none
```

In the portal: **Kubernetes services** > **Create** > **Kubernetes cluster**. Choose the resource group, the preset **Dev/Test**
and the name `aks-sketchcart`; under **Node pools** set the scale method to **Manual** and the node count to 2; under
**Integrations** choose your container registry (that is `--attach-acr`); then **Review + create**. With **Dev/Test** the portal
suggests nodes with four vCPUs, so two nodes need a quota of eight vCPUs in the region.

The command takes several minutes. What the flags do:

- `--node-count 2`: two nodes, so the three pods of the next lab can spread over more than one machine. Microsoft Learn says
  a system node pool needs at least two nodes (its quickstart uses one, "to save time and resources"; without the flag you
  get three).
- no VM size: AKS picks a default from capacity and quota in your region. If creation fails because of quota, choose a size
  you have quota for with `--node-vm-size`.
- `--generate-ssh-keys`: creates SSH keys in `~/.ssh` if you have none. If you already have keys and get an error about
  `linuxProfile.ssh.publicKeys.keyData`, run the command again without this flag.
- `--attach-acr "$REGISTRY"`: gives the identity the cluster's nodes pull images with the `AcrPull` role on your registry, so pods
  can pull the image with no password anywhere. You need a role that can create role assignments, such as Owner.

AKS also creates a second resource group, whose name begins with `MC_`, for the cluster's own resources (the node scale set,
disks, the network).

To see the role that `--attach-acr` gave, open your registry in the portal, then **Access control (IAM)** > **Role assignments**
and search for `aks-sketchcart`: `aks-sketchcart-agentpool`, the identity of the nodes, has `AcrPull`.

Check that the cluster is ready, then connect `kubectl` to it:

```bash
az aks show --resource-group "$RESOURCE_GROUP" --name aks-sketchcart --query provisioningState --output tsv
az aks nodepool list --resource-group "$RESOURCE_GROUP" --cluster-name aks-sketchcart \
  --query "[].{Count:count, Mode:mode, NodePool:name}" --output table

kubectl config current-context
az aks get-credentials --resource-group "$RESOURCE_GROUP" --name aks-sketchcart
kubectl config current-context
kubectl get nodes
az aks check-acr --resource-group "$RESOURCE_GROUP" --name aks-sketchcart --acr "$REGISTRY.azurecr.io"
```

`provisioningState` says `Succeeded`. The node pool list shows one system pool with two nodes. `get-credentials` downloads the
cluster's connection details into your `kubectl` configuration (`~/.kube/config`), and from then on `kubectl` talks to the
cluster directly. The first `current-context` says that no context is set (or names another cluster you use); the second says
`aks-sketchcart`. `kubectl get nodes` lists the two nodes, `Ready`. `Ready` only proves the nodes are up: `az aks check-acr`
proves they can reach the registry. These `az aks` commands manage the cluster in Azure; from the next lab on, the app goes in
as YAML.

If the role is missing, you do not have to delete the cluster. Attach the registry to the cluster you have:

```bash
az aks update --resource-group "$RESOURCE_GROUP" --name aks-sketchcart --attach-acr "$REGISTRY"
```

### Deploy a Python API using Kubernetes YAML manifests

Open [`deployment.yaml`](deployment.yaml): a Deployment that asks for three pods (`replicas: 3`) of SketchCart's web app, each
with two probes on `/health`. The `readinessProbe` decides when a pod may get traffic, and the `livenessProbe` decides when
Kubernetes restarts the container; its `initialDelaySeconds: 5` gives the app five seconds to start before the first check. (A
third kind, the startup probe, protects an app that is slow to start.) Open [`service.yaml`](service.yaml): a Service of type
`LoadBalancer`, which gives the pods one public IP address (port 80 outside, 8000 in the container). Its `selector` is how it
finds its pods: it must match the pods' `app` label.

The Deployment has a placeholder for your registry, so make a copy with your registry filled in, and apply the copy:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" deployment.yaml > deployment.rendered.yaml
kubectl get pods
kubectl apply -f deployment.rendered.yaml
kubectl rollout status deployment/sketchcart-web
kubectl get pods --output wide
```

`deployment.rendered.yaml` is `deployment.yaml` with your registry filled in (git ignores it). It is the file you edit and apply
from now on: a workload is a manifest kept in a file, not a string of `kubectl run` and `kubectl create` commands. In a real
project the manifests live in Git and a pipeline applies them. `az aks` manages the cluster, not the workload.

The first `get pods` finds no resources in the `default` namespace. `kubectl apply` returns at once; the pods take a few seconds
to pull the image and start. `rollout status` waits until all three are ready. `get pods --output wide` lists three pods, and its
`NODE` column shows which node each one landed on. In the portal, open the cluster, then **Kubernetes resources** >
**Workloads**: the Deployment `sketchcart-web` has its three pods ready.

Apply the same file again:

```bash
kubectl apply -f deployment.rendered.yaml
kubectl get pods
```

It says `unchanged`, and there are still the same three pods. The file says what should be there, and that is already the case.

The pods have no address for your customers yet. Apply the Service and wait for its public address:

```bash
kubectl apply -f service.yaml
kubectl get service sketchcart-web --watch
```

`EXTERNAL-IP` says `<pending>` until Azure has made the address; press `Ctrl+C` when it shows an IP. Open `http://` followed by
that address in your browser. The page shows version 1.0, image tag 1.0, `Message: not set`, `Secret set: no` and the pod that
answered. Then store the address in `IP` (this command reads it for you) and let [`load.py`](load.py) send requests for ten
seconds:

```bash
IP=$(kubectl get service sketchcart-web --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
python load.py "http://$IP" --seconds 10 --workers 2
kubectl get pods
```

`load.py` counts the requests by the `Answered by` line: three different names, one per pod, each answering some of the requests.
They are the names `kubectl get pods` lists.

To see a lost pod being replaced, delete one of them, with a name from your list:

```bash
kubectl delete pod <pod-name>
kubectl get pods --output wide
```

There are three pods again. One of them is new, with a new name and a new address.

**A Service that only the cluster can reach.** `service.yaml` made a `LoadBalancer`, which has a public address.
[`service-internal.yaml`](service-internal.yaml) puts a second Service over the same pods with the type `ClusterIP`, which has
none:

```bash
kubectl apply -f service-internal.yaml
kubectl get service
```

`sketchcart-web-internal` is type `ClusterIP` and its `EXTERNAL-IP` is `<none>`, while `sketchcart-web` has the public address. Your
workstation cannot call it, so test it from a pod inside the cluster. The `kubectl run` here is a throwaway test client that is
removed when it ends; the app itself is deployed from the manifest:

```bash
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/sketchcart-web:1.0" --command -- \
  python -c "import time, urllib.request; time.sleep(3); print(urllib.request.urlopen('http://sketchcart-web-internal').read().decode())"
```

The three seconds of waiting give your terminal time to connect to the pod: a pod that ends sooner can be gone before you see its
output. It prints the page's HTML, answered by one of the pods. In the portal, **Kubernetes resources** > **Services and ingresses**
lists both Services, and only one of them has an external IP. An Ingress would not be the answer for "only inside the cluster":
an Ingress routes HTTP traffic from outside the cluster in.

### Scale pods with the Horizontal Pod Autoscaler and run a Job

This lab continues with version 1.0, its three pods and its two Services. If you are starting here, run `./start-at.sh scale`.
Load the names, check the pods and set `IP`:

```bash
source .env
kubectl get pods
IP=$(kubectl get service sketchcart-web --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
echo "http://$IP"
```

Open the address in your browser once, so you know the shop answers.

**More pods when the CPU is busy.** A Deployment holds a number of pods and does not react to load. A HorizontalPodAutoscaler
changes that number: [`hpa.yaml`](hpa.yaml) keeps between 3 and 6 pods and adds pods when the average CPU use passes 50 percent
of what the pods request (`requests.cpu: 100m` in `deployment.yaml`). It reads the pods' CPU from the metrics server, which AKS
runs in `kube-system`. Apply it:

```bash
kubectl apply -f hpa.yaml
kubectl get hpa sketchcart-web
```

`TARGETS` shows the pods' CPU use against the 50 percent target. It may say `<unknown>` until the first measurement arrives. Open
a second terminal and leave this running there:

```bash
kubectl get hpa sketchcart-web --watch
```

In the first terminal, send load from your workstation for two minutes:

```bash
python load.py "http://$IP" --seconds 120 --workers 20
kubectl get pods
```

When the average CPU use passes the target, the replica count climbs above 3, up to 6, and `get pods` lists the new pods. If the
CPU use stays below 50 percent, run `load.py` again with `--workers 40`. When the load is gone, the autoscaler brings the count
back down, which takes about five minutes; then press `Ctrl+C` in the second terminal. A VerticalPodAutoscaler would change the
size of each pod (its CPU and memory) and not the number of pods. One caution from the Kubernetes documentation: once an
autoscaler manages a Deployment, remove `replicas` from its manifest, because applying the file again sets the count back to
that number. This lab keeps `replicas: 3` so the first deploy gives three pods, and `minReplicas: 3` is the same number, so
applying the file again only sets the count back to the floor.

**A batch workload is a manifest too.** A Job starts a container that runs to the end and stops. [`job.yaml`](job.yaml) is applied
the same way as the Deployment:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" job.yaml | kubectl apply -f -
kubectl wait --for=condition=complete job/sketchcart-batch --timeout=60s
kubectl get jobs
kubectl logs job/sketchcart-batch
kubectl delete job sketchcart-batch
```

`get jobs` lists it with `COMPLETIONS` of `1/1` once it has finished, and the log is the line the container printed, `batch run
finished`. A Job is for work that ends; a Deployment is for work that keeps running.

### Perform a rolling update and inspect deployment rollout status

Image `sketchcart-web:2.0` is already in the registry. In a second terminal, start [`load.py`](load.py). It asks for the page
again and again for two minutes and counts the answers by their `Version` line:

```bash
IP=$(kubectl get service sketchcart-web --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
python load.py "http://$IP" --seconds 120 --workers 2 --count "Version"
```

In the first terminal, do the three steps of a rollout by manifest: change the image tag in the file, apply the file, and check the
rollout. Open `deployment.rendered.yaml` in VS Code and change the image line from `sketchcart-web:1.0` to `sketchcart-web:2.0`. The
same edit, typed:

```bash
kubectl get replicasets
sed -i.bak 's|sketchcart-web:1.0|sketchcart-web:2.0|' deployment.rendered.yaml
kubectl apply -f deployment.rendered.yaml
kubectl rollout status deployment/sketchcart-web
kubectl get replicasets
kubectl rollout history deployment/sketchcart-web
```

Changing the image changes the pod template, so the Deployment creates a second ReplicaSet and moves pods over a few at a time
(by default, `maxSurge` and `maxUnavailable` of 25%): new pods start, and old pods are only removed once the new ones are
ready. `rollout status` follows it until it finishes and then prints that the Deployment was successfully rolled out. `get
replicasets` shows the old ReplicaSet at 0 pods and the new one at 3. `rollout history` lists the two revisions. In the portal,
**Kubernetes resources** > **Workloads** > **Replica sets** shows both.

Refresh the page in your browser: `Version: 2.0`. When `load.py` has finished, it shows how many requests version 1.0 answered
and how many version 2.0 answered. A request that fails is counted on its own line, which begins with `failed`. If there is no
such line, every request was answered. One or two can fail when a pod is stopped while a request is on its way to it.

Now go back:

```bash
kubectl rollout undo deployment/sketchcart-web
kubectl rollout status deployment/sketchcart-web
kubectl get replicasets
kubectl rollout history deployment/sketchcart-web
```

`rollout undo` puts the previous revision's pod template back, and Kubernetes rolls that out the same way. The two ReplicaSets
have swapped their numbers. Refresh the page in your browser: it says `Version: 1.0` again, and the history gains a new revision
number: an undo is a new rollout, not a step back in time.

The file is the source of truth: you changed it, applied it and checked the rollout. `kubectl set image` can change the live
Deployment too, but then the file no longer says what runs. Deleting the Deployment and creating it again, or scaling it to zero
first, would interrupt the traffic: a rolling update needs neither. Now that the cluster runs 1.0 again, put the file back so it
says what the cluster runs:

```bash
sed -i.bak 's|sketchcart-web:2.0|sketchcart-web:1.0|' deployment.rendered.yaml
```

### Configure Kubernetes ConfigMaps and Secrets

A ConfigMap and a Secret keep settings out of the image. The Deployment already refers to both by name
(`envFrom` the ConfigMap `sketchcart-settings`; `APP_SECRET` from the key `app-secret` of the Secret `sketchcart-secret`),
marked `optional` so that the pods could start before either existed. Create the ConfigMap, then refresh the page in your browser.
In the portal, **Kubernetes resources** > **Configuration** lists the ConfigMaps and Secrets; look there before and after.

```bash
kubectl apply -f configmap.yaml
kubectl get configmap sketchcart-settings --output yaml
kubectl get pods
```

[`configmap.yaml`](configmap.yaml) holds `APP_MESSAGE: "Hello from AKS"`, but the page still says `Message: not set`: a pod reads
its environment variables when its container starts, so the running pods, still under the same three names, have not seen the new
object. Create the Secret too
(there is no secret file in this repository: the value comes from the command), then start new pods:

```bash
kubectl create secret generic sketchcart-secret --from-literal=app-secret=made-up-value
kubectl rollout restart deployment/sketchcart-web
kubectl rollout status deployment/sketchcart-web
kubectl get pods
```

`rollout restart` writes the time into the pod template, so a normal rolling update starts: the pods are replaced one by one and
get new names. Refresh the page: it now shows `Message: Hello from AKS` and
`Secret set: yes`, never the secret's value. A value on the command line stays in your shell history, so for a real secret use
`--from-file` or keep it in a vault. A Secret is not encrypted by being a Secret: its data is only base64-encoded, and anyone
who can read the object can decode it:

```bash
kubectl get secret sketchcart-secret
kubectl get secret sketchcart-secret --output jsonpath='{.data.app-secret}'
kubectl get secret sketchcart-secret --output jsonpath='{.data.app-secret}' | base64 --decode
```

`get secret` lists its name, type and number of keys. The second command prints the encoded value, the third the original text.
That is why a Secret manifest with values never goes into git, and why who may read Secrets in the cluster matters.

### Troubleshoot failed pods using events, logs and probes

If you are starting here, run `./start-at.sh troubleshoot`, then `source .env`.

Ask in this order: which pod is unhealthy and what word does it show (`kubectl get pods`), what the cluster says about it
(`kubectl describe`, the Events at the bottom, and `kubectl get events`), and what the app itself says (`kubectl logs`). The
manifests in [`broken/`](broken/) break the app on purpose.

**A pod that cannot start: an image tag that does not exist.** This Deployment has its own name and labels, so the working app
keeps serving while you look at it:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-tag.yaml | kubectl apply -f -
kubectl get pods
kubectl describe pod -l app=sketchcart-web-bad-tag
kubectl get events --sort-by=.metadata.creationTimestamp
kubectl logs -l app=sketchcart-web-bad-tag
```

`get pods` shows the new pod as `ErrImagePull`, then `ImagePullBackOff`, with `READY 0/1`: the first is a failed attempt to pull
the image, the second says Kubernetes is waiting longer between attempts. The Events at the end of `describe` name the image it
tried to pull and why it failed, and `get events` lists the same events for the whole namespace in time order. In the portal,
they are under **Kubernetes resources** > **Events**. AKS keeps an event for one hour only, so look soon after something fails.
`kubectl logs` has nothing useful to show: the container never started, so there is no app output yet. Fix the tag in place
(`kubectl set image` is fine for a throwaway Deployment like this one; the real app changes through its file), and when the pod
is ready, remove the broken Deployment:

```bash
kubectl set image deployment/sketchcart-web-bad-tag sketchcart-web="$REGISTRY.azurecr.io/sketchcart-web:1.0"
kubectl rollout status deployment/sketchcart-web-bad-tag
kubectl delete deployment sketchcart-web-bad-tag
```

**A container that restarts again and again: a liveness probe that fails.** The probe of
[`broken/deployment-bad-liveness.yaml`](broken/deployment-bad-liveness.yaml) asks for `/healthz`, a path the app does not have, so
Kubernetes keeps killing a healthy container:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-liveness.yaml | kubectl apply -f -
kubectl get pods --watch
```

`RESTARTS` climbs; press `Ctrl+C` when it is above 2. The status may change to `CrashLoopBackOff`, which means that Kubernetes
waits before the next start. Look first at the pod's events and its logs:

```bash
POD=$(kubectl get pod -l app=sketchcart-web-bad-liveness --output jsonpath='{.items[0].metadata.name}')
kubectl describe pod "$POD"
kubectl logs "$POD" --previous
kubectl delete deployment sketchcart-web-bad-liveness
```

You can also copy the pod's name from the list and type `POD=` followed by it.
The Events at the end of `describe` name the failed liveness probe and the restart. `--previous` prints the log of the container
that was killed; the current one has only just started. The request lines in that log show `GET /healthz` answered with a 404.
Scaling up, shortening the probe's delay or draining the node would not help: the probe asks for a path that does not exist.

**A pod that is running but never ready: a readiness probe that fails.** In
[`broken/deployment-bad-readiness.yaml`](broken/deployment-bad-readiness.yaml) only the readiness probe is wrong, and the file has a
Service of its own, so you can see what the failure does:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-readiness.yaml | kubectl apply -f -
kubectl get pods -l app=sketchcart-web-bad-readiness
kubectl describe pod -l app=sketchcart-web-bad-readiness
kubectl get endpoints sketchcart-web
kubectl get endpoints sketchcart-web-bad-readiness
kubectl delete deployment,service sketchcart-web-bad-readiness
```

The pod shows `READY 0/1` and `RESTARTS 0`: a failed readiness probe takes the pod out of the Service and does nothing else. The
probe's path and its failure message are in `describe pod`. The shop's Service lists three addresses, while the Service of the
broken pod has none to send to (`ENDPOINTS` is empty or says `<none>`).

### Troubleshoot service connectivity in AKS

Now every pod is healthy and the shop still does not open. If you are starting here, run `./start-at.sh troubleshoot`. Load the
names, set `IP`, open the address in your browser and look at the list of addresses the Service sends to:

```bash
source .env
IP=$(kubectl get service sketchcart-web --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
echo "http://$IP"
kubectl get endpoints sketchcart-web
```

The shop opens, and there are three addresses with port 8000, one per pod. Both problems below change the real Service of the
shop, so it is closed for a while.

**A Service that reaches nothing: a selector that matches no pod.** This manifest replaces the real Service with one whose
selector says `sketchcart-webs`, while the pods are labelled `sketchcart-web`:

```bash
kubectl apply -f broken/service-wrong-selector.yaml
kubectl get pods
```

Refresh the page in your browser: it does not load. The pods are all `Running` and `1/1`: nothing is wrong with them, and
Kubernetes printed no error, because a Service whose selector matches nothing is valid. Check what the Service points at and
compare it with the pods' labels:

```bash
kubectl describe service sketchcart-web
kubectl get endpoints sketchcart-web
kubectl get endpointslices -l kubernetes.io/service-name=sketchcart-web
kubectl get pods --show-labels
```

`describe service` shows the `Selector`, and `Endpoints:` has no address (it is empty or says `<none>`, depending on the
`kubectl` version). A Service sends traffic only to the pods that its selector selects, and none of the pods carry that label.
`Endpoints` is the object that lists the pod addresses a Service sends to, and here the list is empty. The Endpoints API has
been deprecated since Kubernetes 1.33 (it is still supported), so `kubectl` may print a notice about it, and EndpointSlices are
the newer objects behind it: the commands above show both. The list of EndpointSlices can also show pods that are not ready.
Compare three things with the pods: the Service's selector with the pods' labels, the endpoints with the pods that are Ready,
and `targetPort` with the container's port.

Do the check from inside the cluster, not from your workstation, which does not use the cluster's DNS:

```bash
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/sketchcart-web:1.0" --command -- \
  python -c "import time, socket; time.sleep(3); print(socket.gethostbyname('sketchcart-web'))"
```

It prints the Service's cluster address: the name resolves, so DNS is not the problem here. The empty endpoints are.

Apply the correct Service again, then refresh the page: the shop is back.

```bash
kubectl apply -f service.yaml
kubectl describe service sketchcart-web
```

**A Service with the wrong port.** [`broken/service-wrong-targetport.yaml`](broken/service-wrong-targetport.yaml) has the right
selector but sends to port 9000, while the container listens on 8000. This time the endpoints are not empty:

```bash
kubectl apply -f broken/service-wrong-targetport.yaml
kubectl get endpoints sketchcart-web
```

`get endpoints` lists the pods' addresses with port 9000 behind them, and the page does not load. Compare 9000 with the port in
the last line of [`sketchcart-web/Dockerfile`](sketchcart-web/Dockerfile): the app listens on 8000. The `containerPort: 8000` of
`deployment.yaml` says the same, but it is only a note and does not change where the app listens. A Service can find every pod and
still send to a port nothing listens on. Put the correct Service back and refresh the page:

```bash
kubectl apply -f service.yaml
```

To sum up, where to look first:

| What you see | Look first at |
|---|---|
| One service cannot reach another | the Service and its Endpoints |
| A pod restarts again and again | its container logs (`--previous`), then its events |
| A readiness probe fails | the pod description |

## Clean up

```bash
az group delete --name rg-demo-ai200-aks --yes --no-wait
```

Deleting the group deletes the registry and the cluster, and the `MC_` resource group AKS made for the cluster's resources.
The cluster's nodes are billed by the time they exist, and the Service's public IP too, so do this as soon as you are done.
In the portal: **Resource groups** > `rg-demo-ai200-aks` > **Delete resource group**, type the name and confirm.

**Coming back later?** `./setup.sh` makes the registry again, and `./start-at.sh` followed by `deploy`, `scale`, `update`,
`config` or `troubleshoot` also makes the cluster and what the labs before yours make (the table above).

`az aks get-credentials` added the cluster to your `kubectl` configuration. Remove it, and delete `.env` and the rendered copy of the
Deployment (with its backup), which name resources that no longer exist:

```bash
kubectl config delete-context aks-sketchcart
rm -f .env deployment.rendered.yaml deployment.rendered.yaml.bak
```
