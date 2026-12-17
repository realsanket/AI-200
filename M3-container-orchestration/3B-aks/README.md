# 3B · Azure Kubernetes Service

Azure Kubernetes Service (AKS) gives you a Kubernetes cluster whose control plane Azure runs for you, on nodes that are virtual
machines in your subscription. In this section you create a cluster, deploy a highly available Python API to it from YAML
manifests (the version page: three pods behind one public address, a second Service that only the cluster can reach, and an
autoscaler that adds pods when the CPU is busy), roll out a new version by changing the manifest and roll it back, give the pods
settings and a secret, and troubleshoot a pod that will not start, a container that restarts again and again, a pod that is never
ready, and a Service that reaches nothing. The page shows the version, the image tag, the message, whether a secret arrived, and
which pod answered, so you can see every step.

![What you build in this section: an AKS cluster that pulls the version page from your registry and runs it as a Deployment of three pods behind a public Service, an internal Service and an autoscaler](images/what-you-build.png)

**An AKS cluster costs money for as long as it exists, even when nothing is running on it.** The nodes are virtual machines billed by
the time they exist, and the Service gets a public IP address. Delete the resource group as soon as you finish (see
[Clean up](#clean-up)).

## Starting state

This section starts from a registry that already holds the image, because Azure Container Registry is taught in its own
section. `setup.sh` makes it, off camera:

- a resource group, `rg-demo-ai200-m3-aks`
- a container registry with two images built from [`version-page/`](version-page/): `version-page:1.0` and `version-page:2.0`
- the `Microsoft.ContainerService` resource provider, registered in your subscription

The cluster is not made by the script: creating it is the first lab. Both images come from the same folder. In a real project
a new version means changed code; here the build argument `APP_VERSION` stands in for that, so one folder gives you the page as
version 1.0 and as version 2.0. The build argument `IMAGE_TAG` is the tag, shown on the page too.

```bash
az login
./setup.sh
```

`setup.sh` takes an optional resource group and location (`./setup.sh <resource-group> <location>`; the defaults are
`rg-demo-ai200-m3-aks` and `eastus2`) and writes the names the labs use into `.env`. Run `source .env` in every new terminal.
You also need `kubectl`; if you do not have it, `az aks install-cli` installs it.

## Lectures

| Lecture | What it uses |
|---|---|
| AKS: nodes, pods, deployments and services | no files: a concept |
| Create an AKS cluster | README section below |
| Deploy a Python API using Kubernetes manifests | [`deployment.yaml`](deployment.yaml), [`service.yaml`](service.yaml), [`service-internal.yaml`](service-internal.yaml), [`hpa.yaml`](hpa.yaml), [`job.yaml`](job.yaml), [`load.py`](load.py) |
| Perform a rolling update and inspect rollout status | [`deployment.yaml`](deployment.yaml) (the rendered copy of it is the file you edit), README section below |
| Kubernetes ConfigMaps and Secrets | [`configmap.yaml`](configmap.yaml), README section below |
| Troubleshoot failed pods, logs, events and service connectivity | [`broken/deployment-bad-tag.yaml`](broken/deployment-bad-tag.yaml), [`broken/deployment-bad-liveness.yaml`](broken/deployment-bad-liveness.yaml), [`broken/deployment-bad-readiness.yaml`](broken/deployment-bad-readiness.yaml), [`broken/service-wrong-selector.yaml`](broken/service-wrong-selector.yaml), [`broken/service-wrong-targetport.yaml`](broken/service-wrong-targetport.yaml), [`version-page/Dockerfile`](version-page/Dockerfile) (the request lines of the log) |

The labs continue from one another: each starts from what the one before it left running.

### Create an AKS cluster

```bash
source .env
az aks create --resource-group "$RESOURCE_GROUP" --name aks-version-page \
  --node-count 2 --generate-ssh-keys --attach-acr "$REGISTRY" --output none
```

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
disks, the network). Check that the cluster is ready, then connect `kubectl` to it:

```bash
az aks show --resource-group "$RESOURCE_GROUP" --name aks-version-page --query provisioningState --output tsv
az aks nodepool list --resource-group "$RESOURCE_GROUP" --cluster-name aks-version-page \
  --query "[].{Count:count, Mode:mode, NodePool:name}" --output table

az aks get-credentials --resource-group "$RESOURCE_GROUP" --name aks-version-page
kubectl get nodes
az aks check-acr --resource-group "$RESOURCE_GROUP" --name aks-version-page --acr "$REGISTRY.azurecr.io"
```

`provisioningState` says `Succeeded`. The node pool list shows one system pool with two nodes. `get-credentials` downloads the
cluster's connection details into your `kubectl` configuration (`~/.kube/config`), and from then on `kubectl` talks to the
cluster directly. `kubectl get nodes` lists the two nodes, `Ready`. `Ready` only proves the nodes are up: `az aks check-acr`
proves they can reach the registry. These `az aks` commands manage the cluster in Azure; from the next lab on, the app goes in as YAML.

### Deploy a Python API using Kubernetes manifests

Open [`deployment.yaml`](deployment.yaml): a Deployment that asks for three pods (`replicas: 3`) of the version page, each with
two probes on `/health`. The `readinessProbe` decides when a pod may get traffic, and the `livenessProbe` decides when Kubernetes
restarts the container; its `initialDelaySeconds: 5` gives the app five seconds to start before the first check. (A third kind,
the startup probe, protects an app that is slow to start.) Open [`service.yaml`](service.yaml): a Service of type `LoadBalancer`, which gives the pods one public IP
address (port 80 outside, 8000 in the container). Its `selector` is how it finds its pods: it must match the pods' `app` label.

The Deployment has a placeholder for your registry, so make a copy with your registry filled in, and apply the copy:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" deployment.yaml > deployment.rendered.yaml
kubectl apply -f deployment.rendered.yaml
kubectl apply -f service.yaml
kubectl rollout status deployment/version-page
kubectl get pods --output wide
```

`deployment.rendered.yaml` is `deployment.yaml` with your registry filled in (git ignores it). It is the file you edit and apply
from now on: a workload is a manifest kept in a file, not a string of `kubectl run` and `kubectl create` commands. In a real
project the manifests live in Git and a pipeline applies them. `az aks` manages the cluster, not the workload.

`kubectl apply` returns at once; the pods take a few seconds to pull the image and start. `rollout status` waits until all three
are ready. `get pods -o wide` lists three pods, and its `NODE` column shows which node each one landed on. Now wait for the
Service's public address, then call it:

```bash
kubectl get service version-page --watch
```

`EXTERNAL-IP` says `<pending>` until Azure has made the address; press `Ctrl+C` when it shows an IP.

```bash
IP=$(kubectl get service version-page --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
curl -s "http://$IP"
for i in $(seq 1 30); do curl -s "http://$IP" | grep "Answered by"; done | sort | uniq -c
kubectl get pods
```

The page shows version 1.0, image tag 1.0, `Message: not set`, `Secret set: no` and the pod that answered. The loop sends 30
requests and counts them by the `Answered by` line: three different names, one per pod, each answering some of the requests.
They are the names `kubectl get pods` lists.

**A Service that only the cluster can reach.** `service.yaml` made a `LoadBalancer`, which has a public address.
[`service-internal.yaml`](service-internal.yaml) puts a second Service over the same pods with the type `ClusterIP`, which has
none:

```bash
kubectl apply -f service-internal.yaml
kubectl get service
```

`version-page-internal` is type `ClusterIP` and its `EXTERNAL-IP` is `<none>`, while `version-page` has the public address. Your
workstation cannot call it, so test it from a pod inside the cluster. The `kubectl run` here is a throwaway test client that is
removed when it ends; the app itself is deployed from the manifest:

```bash
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/version-page:1.0" --command -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://version-page-internal').read().decode())"
```

It prints the version page's HTML, answered by one of the pods. ClusterIP publishes no public IP; the separate public Service still exposes the same pods. For a genuinely internal-only API, omit that public Service and check other deliberately configured routes. ClusterIP is not an access-control policy by itself.

**More pods when the CPU is busy.** A Deployment holds a number of pods and does not react to load. A HorizontalPodAutoscaler
changes that number: [`hpa.yaml`](hpa.yaml) keeps between 3 and 6 pods and adds pods when the average CPU use passes 50 percent
of what the pods request (`requests.cpu: 100m` in `deployment.yaml`). It reads the pods' CPU from the metrics server, which AKS
runs in `kube-system`. Apply it, then send load from your workstation:

```bash
kubectl apply -f hpa.yaml
kubectl get hpa version-page
python load.py "http://$IP" --seconds 120 --workers 20
kubectl get hpa version-page
kubectl get pods
```

`get hpa` shows the pods' CPU use against the 50 percent target, and the replica count. Watch the count while the load runs. If sustained CPU use exceeds the target, the autoscaler can increase the count above 3, up to 6. If it does not, check metrics and the actual load. When the load is gone, scale-down takes time. A VerticalPodAutoscaler adjusts resource requests for each pod rather than the number of pods; it is not configured in this lab. One caution
from the Kubernetes documentation: once an autoscaler manages a Deployment, remove `replicas` from its manifest, because applying
the file again sets the count back to that number. This lab keeps `replicas: 3` so the first deploy gives three pods, and
`minReplicas: 3` is the same number, so applying the file again only sets the count back to the floor.

**A batch workload is a manifest too.** A Job starts a container that runs to the end and stops. [`job.yaml`](job.yaml) is applied
the same way as the Deployment:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" job.yaml | kubectl apply -f -
kubectl wait --for=condition=complete job/version-page-batch --timeout=60s
kubectl get jobs
kubectl logs job/version-page-batch
kubectl delete job version-page-batch
```

`get jobs` lists it with `COMPLETIONS` of `1/1` once it has finished, and the log is the line the container printed, `batch run
finished`. A Job is for work that ends; a Deployment is for work that keeps running. For example, a batch process generating embeddings could use a Job manifest with a different image or command. Keep that manifest in source control and apply it from a deployment pipeline. Infrastructure templates such as Bicep provision the Azure cluster; the Kubernetes YAML describes the workload to run in it.

### Perform a rolling update and inspect rollout status

Image `version-page:2.0` is already in the registry. In a second terminal, start a loop that asks for the version once a second
and counts runs of the same answer, so you can see the switch:

```bash
IP=$(kubectl get service version-page --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
for i in $(seq 1 60); do
  if BODY=$(curl -fsS --max-time 5 "http://$IP"); then
    printf '%s\n' "$BODY" | grep '<h1>' || printf '%s\n' 'Response missing version heading'
  else
    printf '%s\n' 'Request failed'
  fi
  sleep 1
done | uniq -c
```

In the first terminal, do the three steps of a rollout by manifest: change the image tag in the file, apply the file, and check the
rollout. Open `deployment.rendered.yaml` in VS Code and change the image line from `version-page:1.0` to `version-page:2.0`. The
same edit, typed:

```bash
sed -i.bak 's|version-page:1.0|version-page:2.0|' deployment.rendered.yaml
kubectl apply -f deployment.rendered.yaml
kubectl rollout status deployment/version-page
kubectl get replicasets
kubectl rollout history deployment/version-page
```

Changing the image changes the pod template, so the Deployment creates a second ReplicaSet. The default rolling-update budgets are 25% for `maxSurge` (rounded up) and 25% for `maxUnavailable` (rounded down). At three desired pods, that allows one extra pod and zero unavailable pods; with another desired count, the budgets may differ. `rollout status` waits for completion. `get replicasets` should then show the old ReplicaSet with zero desired pods and the new one with the current desired count, which may vary with the HPA. `rollout history` lists the revisions. The observer should show version 1.0 and eventually version 2.0. Keep any failed requests or missing headings visible: the observation is useful evidence but not a proof of zero downtime.

Now go back:

```bash
kubectl rollout undo deployment/version-page
kubectl rollout status deployment/version-page
kubectl rollout history deployment/version-page
curl -s "http://$IP" | grep "<h1>"
```

`rollout undo` puts the previous revision's pod template back, and Kubernetes rolls that out the same way. The page says
`Version 1.0` again, and the history gains a new revision number: an undo is a new rollout, not a step back in time.

The file is the source of truth: you changed it, applied it and checked the rollout. `kubectl set image` can change the live
Deployment too, but then the file no longer says what runs. Deleting the Deployment and creating it again, or scaling it to zero
first, would interrupt the traffic: a rolling update needs neither. Now that the cluster runs 1.0 again, put the file back so it
says what the cluster runs:

```bash
sed -i.bak 's|version-page:2.0|version-page:1.0|' deployment.rendered.yaml
```

### Kubernetes ConfigMaps and Secrets

A ConfigMap and a Secret keep settings out of the image. The Deployment already refers to both by name
(`envFrom` the ConfigMap `version-page-settings`; `APP_SECRET` from the key `app-secret` of the Secret `version-page-secret`),
marked `optional` so that the pods could start before either existed. Create the ConfigMap, then look at the page:

```bash
kubectl apply -f configmap.yaml
kubectl get configmap version-page-settings --output yaml
curl -s "http://$IP" | grep -E "Message|Secret"
```

[`configmap.yaml`](configmap.yaml) holds `APP_MESSAGE: "Hello from AKS"`, but the page still says `Message: not set`: a pod reads
its environment variables when its container starts, so the running pods have not seen the new object. Create the Secret too
(there is no secret file in this repository: the value comes from the command), then start new pods:

```bash
kubectl create secret generic version-page-secret --from-literal=app-secret=made-up-value
kubectl rollout restart deployment/version-page
kubectl rollout status deployment/version-page
curl -s "http://$IP" | grep -E "Message|Secret"
```

The pods are replaced one by one with the same rolling update, and the page now shows `Message: Hello from AKS` and
`Secret set: yes`, never the secret's value. A value on the command line stays in your shell history, so for a real secret use
`--from-file` or keep it in a vault. A Secret is not encrypted by being a Secret: its data is only base64-encoded, and anyone
who can read the object can decode it:

```bash
kubectl get secret version-page-secret
kubectl get secret version-page-secret --output jsonpath='{.data.app-secret}'
kubectl get secret version-page-secret --output jsonpath='{.data.app-secret}' | base64 --decode
```

`get secret` lists its name, type and number of keys. The second command prints the encoded value, the third the original text.
That is why a Secret manifest with values never goes into git, and why who may read Secrets in the cluster matters.

### Troubleshoot failed pods, logs, events and service connectivity

Ask in this order: which pod is unhealthy and what word does it show (`kubectl get pods`), what the cluster says about it
(`kubectl describe`, the Events at the bottom, and `kubectl get events`), and what the app itself says (`kubectl logs`). The
manifests in [`broken/`](broken/) break the app on purpose.

**A pod that cannot start: an image tag that does not exist.** This Deployment has its own name and labels, so the working app
keeps serving while you look at it:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-tag.yaml | kubectl apply -f -
kubectl get pods
kubectl describe pod -l app=version-page-bad-tag
kubectl get events --sort-by=.metadata.creationTimestamp
kubectl logs -l app=version-page-bad-tag
```

`get pods` shows the new pod as `ErrImagePull`, then `ImagePullBackOff`, with `READY 0/1`: the first is a failed attempt to pull
the image, the second says Kubernetes is waiting longer between attempts. The Events at the end of `describe` name the image it
tried to pull and why it failed, and `get events` lists the same events for the whole namespace in time order. `kubectl logs`
has nothing useful to show: the container never started, so there is no app output yet. Fix the tag in place (`kubectl set image`
is fine for a throwaway Deployment like this one; the real app changes through its file), and when the pod is ready, remove the
broken Deployment:

```bash
kubectl set image deployment/version-page-bad-tag version-page="$REGISTRY.azurecr.io/version-page:1.0"
kubectl rollout status deployment/version-page-bad-tag
kubectl delete deployment version-page-bad-tag
```

**A container that restarts again and again: a liveness probe that fails.** The probe of
[`broken/deployment-bad-liveness.yaml`](broken/deployment-bad-liveness.yaml) asks for `/healthz`, a path the app does not have, so
Kubernetes keeps killing a healthy container:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-liveness.yaml | kubectl apply -f -
kubectl get pods --watch
```

`RESTARTS` climbs; press `Ctrl+C` when it is above 2. Look first at the pod's events and its logs:

```bash
POD=$(kubectl get pod -l app=version-page-bad-liveness --output jsonpath='{.items[0].metadata.name}')
kubectl describe pod "$POD"
kubectl logs "$POD" --previous
kubectl delete deployment version-page-bad-liveness
```

The Events at the end of `describe` name the failed liveness probe and the restart. `--previous` prints the log of the container
that was killed; the current one has only just started. The request lines in that log show `GET /healthz` answered with a 404.
Scaling up, shortening the probe's delay or draining the node would not help: the probe asks for a path that does not exist.

**A pod that is running but never ready: a readiness probe that fails.** In
[`broken/deployment-bad-readiness.yaml`](broken/deployment-bad-readiness.yaml) only the readiness probe is wrong, and the file has a
Service of its own, so you can see what the failure does:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" broken/deployment-bad-readiness.yaml | kubectl apply -f -
kubectl get pods -l app=version-page-bad-readiness
kubectl describe pod -l app=version-page-bad-readiness
kubectl get endpoints version-page-bad-readiness
kubectl delete deployment,service version-page-bad-readiness
```

The pod shows `READY 0/1` and `RESTARTS 0`: a failed readiness probe takes the pod out of the Service and does nothing else. The
probe's path and its failure message are in `describe pod`, and the Service has no address to send to (`ENDPOINTS` is `<none>`).

**A Service that reaches nothing: a selector that matches no pod.** This manifest replaces the real Service with one whose
selector says `version-pages`, while the pods are labelled `version-page`:

```bash
kubectl apply -f broken/service-wrong-selector.yaml
curl -s -o /dev/null -w "%{http_code}\n" --max-time 10 "http://$IP"
kubectl get pods
```

The request does not return `200` and the pods are all `Running` and `1/1`: nothing is wrong with them, and Kubernetes printed
no error, because a Service whose selector matches nothing is valid. Check what the Service points at and compare it with the
pods' labels:

```bash
kubectl describe service version-page
kubectl get endpoints version-page
kubectl get endpointslices -l kubernetes.io/service-name=version-page
kubectl get pods --show-labels
```

`describe service` shows the `Selector` and `Endpoints: <none>`. A Service sends traffic only to the pods that its selector
selects, and none of the pods carry that label. `Endpoints` is the object that lists the pod addresses a Service sends to, and
`<none>` is the empty list. The Endpoints API has been deprecated since Kubernetes 1.33 (it is still supported), so `kubectl` may
print a notice about it, and EndpointSlices are the newer objects behind it: the commands above show both. Compare three things
with the pods: the Service's selector with the pods' labels, the endpoints with the pods that are Ready, and `targetPort` with the
container's port.

Do the check from inside the cluster, not from your workstation, which does not use the cluster's DNS:

```bash
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/version-page:1.0" --command -- \
  python -c "import socket; print(socket.gethostbyname('version-page'))"
```

It prints the Service's cluster address: the name resolves, so DNS is not the problem here. The empty endpoints are. Now try HTTP from inside the cluster through the same Service, which has a cluster address even though it also has a public IP:

```bash
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/version-page:1.0" --command -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://version-page', timeout=5).read().decode())"
```

Expect the request to fail or time out. DNS alone is not evidence that the Service can route to a ready pod. After restoring, repeat the internal HTTP check as well as the public one.

Apply the correct Service again and confirm the page returns:

```bash
kubectl apply -f service.yaml
kubectl describe service version-page
kubectl get endpointslices -l kubernetes.io/service-name=version-page
kubectl run tmp-client --rm -it --restart=Never --image="$REGISTRY.azurecr.io/version-page:1.0" --command -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://version-page', timeout=5).read().decode())"
curl -fsS -o /dev/null -w "%{http_code}\n" "http://$IP"
```

**A Service with the wrong port.** [`broken/service-wrong-targetport.yaml`](broken/service-wrong-targetport.yaml) has the right
selector but sends to port 9000, while the container listens on 8000. This time the endpoints are not empty:

```bash
kubectl apply -f broken/service-wrong-targetport.yaml
kubectl get endpoints version-page
curl -s -o /dev/null -w "%{http_code}\n" --max-time 10 "http://$IP"
kubectl apply -f service.yaml
```

`get endpoints` lists the pods' addresses with port 9000 behind them, and the request still does not return `200`: compare 9000 with
the `containerPort: 8000` of `deployment.yaml`. A Service can find every pod and still send to a port nothing listens on. The
last command puts the correct Service back.

To sum up, where to look first:

| What you see | Look first at |
|---|---|
| One service cannot reach another | the Service and its Endpoints |
| A pod restarts again and again | its container logs (`--previous`), then its events |
| A readiness probe fails | the pod description |

## Clean up

```bash
az group delete --name rg-demo-ai200-m3-aks --yes --no-wait
```

Deleting the group deletes the registry and the cluster, and the `MC_` resource group AKS made for the cluster's resources.
The cluster's nodes are billed by the time they exist, and the Service's public IP too, so do this as soon as you are done.

`az aks get-credentials` added the cluster to your `kubectl` configuration. Remove it, and delete `.env` and the rendered copy of the
Deployment (with its backup), which name resources that no longer exist:

```bash
kubectl config delete-context aks-version-page
rm -f .env deployment.rendered.yaml deployment.rendered.yaml.bak
```
