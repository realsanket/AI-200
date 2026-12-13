# 3B · Azure Kubernetes Service

Azure Kubernetes Service (AKS) gives you a Kubernetes cluster whose control plane Azure runs for you, on nodes that are virtual
machines in your subscription. In this section you create a cluster, deploy a highly available Python API to it (the version
page, three pods behind one public address), roll out a new version and roll it back, give the pods settings and a secret, and
troubleshoot a pod that will not start and a Service that reaches nothing. The page shows the version, the image tag, the
message, whether a secret arrived, and which pod answered, so you can see every step.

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
| Deploy a Python API using Kubernetes manifests | [`deployment.yaml`](deployment.yaml), [`service.yaml`](service.yaml) |
| Perform a rolling update and inspect rollout status | [`deployment.yaml`](deployment.yaml), README section below |
| Kubernetes ConfigMaps and Secrets | [`configmap.yaml`](configmap.yaml), README section below |
| Troubleshoot failed pods, logs, events and service connectivity | [`broken/deployment-bad-tag.yaml`](broken/deployment-bad-tag.yaml), [`broken/service-wrong-selector.yaml`](broken/service-wrong-selector.yaml) |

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
proves they can reach the registry.

### Deploy a Python API using Kubernetes manifests

Open [`deployment.yaml`](deployment.yaml): a Deployment that asks for three pods (`replicas: 3`) of the version page, each with
a readiness probe on `/health` so a pod only gets traffic when it answers. Open [`service.yaml`](service.yaml): a Service of type
`LoadBalancer`, which gives the pods one public IP address (port 80 outside, 8000 in the container). Its `selector` is how it
finds its pods: it must match the pods' `app` label.

The Deployment has a placeholder for your registry, so fill it in as you apply it:

```bash
sed "s|<REGISTRY>|$REGISTRY|g" deployment.yaml | kubectl apply -f -
kubectl apply -f service.yaml
kubectl rollout status deployment/version-page
kubectl get pods --output wide
```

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

### Perform a rolling update and inspect rollout status

Image `version-page:2.0` is already in the registry. In a second terminal, start a loop that asks for the version once a second
and counts runs of the same answer, so you can see the switch:

```bash
IP=$(kubectl get service version-page --output jsonpath='{.status.loadBalancer.ingress[0].ip}')
for i in $(seq 1 60); do curl -s "http://$IP" | grep "<h1>"; sleep 1; done | uniq -c
```

In the first terminal, point the Deployment at the new image. In `kubectl set image` the name after the Deployment is the
*container's* name from the manifest (`version-page`), not the Deployment's:

```bash
kubectl set image deployment/version-page version-page="$REGISTRY.azurecr.io/version-page:2.0"
kubectl rollout status deployment/version-page
kubectl get replicasets
kubectl rollout history deployment/version-page
```

Changing the image changes the pod template, so the Deployment creates a second ReplicaSet and moves pods over a few at a time
(by default, `maxSurge` and `maxUnavailable` of 25%): new pods start, and old pods are only removed once the new ones are
ready. `rollout status` follows it until it finishes and then prints that the Deployment was successfully rolled out. `get
replicasets` shows the old ReplicaSet at 0 pods and the new one at 3. `rollout history` lists the two revisions. The loop in the
second terminal prints the `Version 1.0` line, then the `Version 2.0` line, and the page never stopped answering.

Now go back:

```bash
kubectl rollout undo deployment/version-page
kubectl rollout status deployment/version-page
kubectl rollout history deployment/version-page
curl -s "http://$IP" | grep "<h1>"
```

`rollout undo` puts the previous revision's pod template back, and Kubernetes rolls that out the same way. The page says
`Version 1.0` again, and the history gains a new revision number: an undo is a new rollout, not a step back in time.

`kubectl set image` changed the live Deployment, not the file: `deployment.yaml` still says `1.0`, and applying it again
would set the image to 1.0 whatever the cluster has.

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
(`kubectl describe`, the Events at the bottom, and `kubectl get events`), and what the app itself says (`kubectl logs`). Two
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
has nothing useful to show: the container never started, so there is no app output yet. Fix the tag in place, and when the
pod is ready, remove the broken Deployment:

```bash
kubectl set image deployment/version-page-bad-tag version-page="$REGISTRY.azurecr.io/version-page:1.0"
kubectl rollout status deployment/version-page-bad-tag
kubectl delete deployment version-page-bad-tag
```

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
kubectl get endpointslices -l kubernetes.io/service-name=version-page
kubectl get pods --show-labels
```

`describe service` shows the `Selector` and `Endpoints: <none>`. A Service sends traffic only to the pods that its selector
selects, and none of the pods carry that label. Apply the correct Service again and the page returns:

```bash
kubectl apply -f service.yaml
kubectl describe service version-page
curl -s -o /dev/null -w "%{http_code}\n" "http://$IP"
```

## Clean up

```bash
az group delete --name rg-demo-ai200-m3-aks --yes --no-wait
```

Deleting the group deletes the registry and the cluster, and the `MC_` resource group AKS made for the cluster's resources.
The cluster's nodes are billed by the time they exist, and the Service's public IP too, so do this as soon as you are done.

`az aks get-credentials` added the cluster to your `kubectl` configuration. Remove it, and delete `.env`, which names resources
that no longer exist:

```bash
kubectl config delete-context aks-version-page
rm .env
```
