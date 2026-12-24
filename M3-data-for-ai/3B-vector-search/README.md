# 3B · Embeddings and vector search with Cosmos DB

Our made-up online shop SketchCart has a few help articles, and customers ask for them in their own words. This section turns each article into an
embedding (a list of numbers that stands for its meaning), stores it in Azure Cosmos DB next to its text, and finds the articles
nearest in meaning to a question: "I want to stop paying" should find the article on cancelling a subscription by its meaning,
though the two share no useful word.
The five articles are in [data/articles.json](data/articles.json):

| ID | Content |
|---|---|
| DOC-01 | How to reset your password |
| DOC-02 | How to configure two-factor authentication |
| DOC-03 | How to download an invoice |
| DOC-04 | How to cancel a subscription |
| DOC-05 | How to update payment details |

![What you build in this section: help articles embedded by a Foundry model and stored with their vectors in Cosmos DB containers that a question searches](images/what-you-build.png)

## Starting state

This section starts from an Azure Cosmos DB for NoSQL account with an empty database in it. Cosmos DB has its own section; here it
is only the place the vectors go, so `setup.sh` makes it:

```bash
./setup.sh                 # or: ./setup.sh <resource-group> <location>
```

It makes the resource group `rg-demo-ai200-vectors` (default; location `eastus2`), a Cosmos DB account with a random suffix in
its name, a database called `support`, and a data role for you on the account so the scripts can sign in with `az login`. It
writes the values the scripts need into `.env` and prints the account name. It does not make the embedding model or the
container: those are the labs below.

You need an Azure subscription, the Azure CLI signed in (`az login`) and Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Lectures

| Lecture | Files |
|---|---|
| Overview: Embeddings and vector search | no files: a concept |
| Understanding embeddings: representing meaning as numbers | no files: a concept (the [notes below](#embeddings-the-notes-before-the-first-lab)) |
| Deploy an embedding model in Microsoft Foundry and generate our first embedding | this README, [01-embed-one.py](01-embed-one.py), [.env.example](.env.example) |
| Understanding vector similarity, distance and top K | no files: a concept (the [notes before the container](#similarity-distance-and-indexes-the-notes-behind-the-labs)) |
| Exact and approximate vector search | no files: a concept (the same notes) |
| Document chunking before generating embeddings | no files: a concept |
| Create a vector-enabled Cosmos DB container | [02-create-vector-container.py](02-create-vector-container.py), [vector-embedding-policy.json](vector-embedding-policy.json), [indexing-policy.json](indexing-policy.json), [indexing-policy-diskann.json](indexing-policy-diskann.json) |
| Generate and store document embeddings in Cosmos DB | [03-store-embeddings.py](03-store-embeddings.py), [make-fixture.py](make-fixture.py), [data/articles.json](data/articles.json) |
| Perform semantic similarity searches using Cosmos DB | [04-search.py](04-search.py) |

**Starting later in the section?** Each lab continues from the one before it. `start-at.sh` makes everything the labs before yours make,
with the same commands, and writes the names into `.env`; then run `source .env`.

| Lab | What it starts from |
|---|---|
| Deploy an embedding model in Microsoft Foundry and generate our first embedding | `./setup.sh` |
| Create a vector-enabled Cosmos DB container | the deployed model, or `./start-at.sh container` |
| Generate and store document embeddings in Cosmos DB | the empty `articles` container, or `./start-at.sh store` |
| Perform semantic similarity searches using Cosmos DB | the five articles with their vectors, or `./start-at.sh search` (needs the Python environment above) |

### Embeddings: the notes before the first lab

**An embedding is a list of numbers.** A model reads a sentence and returns a fixed-length list of numbers that stands for its
meaning (1,536 numbers for `text-embedding-3-small`). In Cosmos DB the list is stored as a JSON array of numbers inside the item,
next to the text: not a Base64 string, and not the sentence. The model fixes the length, and the container's vector policy has to
say the same number.

### Deploy an embedding model in Microsoft Foundry and generate our first embedding

An embedding model turns text into numbers and nothing else: it does not answer. You deploy it once, give the deployment a name,
and call it by that name.

In the Foundry portal ([ai.azure.com](https://ai.azure.com), with the **New Foundry** toggle on):

1. Create a project: name it, open **Advanced options**, choose the resource group `rg-demo-ai200-vectors` and a location,
   then **Create project**.
2. Open **Build**, then **Catalog**, then **Model Catalog**, and search for `text-embedding-3-small`.
3. Select **Deploy**, then **Default settings**. Note the **deployment name**: your code uses it, not the model name.

The same with the CLI:

```bash
GROUP=rg-demo-ai200-vectors
LOCATION=eastus2
FOUNDRY=foundry-sketchcart-$RANDOM$RANDOM   # --custom-domain has to be unique across Azure

az cognitiveservices account create --name "$FOUNDRY" --resource-group "$GROUP" \
  --kind AIServices --sku S0 --location "$LOCATION" --custom-domain "$FOUNDRY" \
  --assign-identity --allow-project-management true

az cognitiveservices account project create --name "$FOUNDRY" --resource-group "$GROUP" \
  --project-name vectors-project --location "$LOCATION"

az cognitiveservices account deployment create --name "$FOUNDRY" --resource-group "$GROUP" \
  --deployment-name text-embedding-3-small \
  --model-name text-embedding-3-small --model-version 1 --model-format OpenAI \
  --sku-capacity 1 --sku-name GlobalStandard

az cognitiveservices account deployment show --name "$FOUNDRY" --resource-group "$GROUP" \
  --deployment-name text-embedding-3-small --query properties.provisioningState --output tsv
```

If `deployment create` fails with `DeploymentModelNotSupported`, the model, version or deployment type is not available in your
region. `az cognitiveservices model list --location "$LOCATION"` shows what is.

**Sign in with Microsoft Entra, no API key.** Calling a deployment needs the **Foundry User** role on the Foundry resource. Owner and
Contributor do not allow it. Assign it to yourself (this uses the role's id, because the role was recently renamed from Azure AI
User).

If you made the project in the Foundry portal and your account may assign roles, the portal has already given you the role:
check it in the Foundry resource under **Access control (IAM)** > **View my access**. The command below is for the CLI path, or
for when the role is missing. After the portal path, set the two names it uses first:

```bash
GROUP=rg-demo-ai200-vectors
FOUNDRY=<your-foundry-resource-name>
```

```bash
az role assignment create \
  --role "53ca6127-db72-4b80-b1b0-d745d6d5456d" \
  --assignee-object-id "$(az ad signed-in-user show --query id --output tsv)" \
  --assignee-principal-type User \
  --scope "$(az cognitiveservices account show --name "$FOUNDRY" --resource-group "$GROUP" --query id --output tsv)"
```

A role assignment can take a few minutes to take effect. A deployed app uses its managed identity with the same role.

Put the endpoint and the deployment name in `.env` (`setup.sh` created the file; see [.env.example](.env.example)):

```text
AZURE_OPENAI_ENDPOINT=https://<your-foundry-resource-name>.openai.azure.com
EMBEDDING_DEPLOYMENT=text-embedding-3-small
```

Then embed one sentence:

```bash
python 01-embed-one.py
```

```text
text      : How to reset your password
model     : <the model name the service reports>
length    : <n> numbers
first five: [<five numbers>]
tokens    : <n>
```

Write down the length. The model decides it (for `text-embedding-3-small`, 1,536 by default), and the container you create later in this section
must be told the same number.

Now embed the question that the search lab asks:

```bash
python 01-embed-one.py "Forgot my login password"
```

The text is different and the list has the same length: every text becomes a list of that size.

### Similarity, distance and indexes: the notes behind the labs

**Closeness is measured by a distance function** that you choose in the vector policy:

| Function | Reads as | Closer means |
|---|---|---|
| `cosine` | from -1 to +1 | a higher score |
| `dotproduct` | from -infinity to +infinity | a higher score |
| `euclidean` | from 0 up | a lower score |

The vectors of `text-embedding-3-small` all have length 1, so the three functions put the articles in the same order, and only the
score you see is different. `ORDER BY VectorDistance(...)` puts the most similar first with each of them, so the query needs no
`DESC`.

**Top K is two steps.** `ORDER BY VectorDistance(...)` ranks every article against the question, and `TOP K` keeps the first K. The
five most similar articles are `SELECT TOP 5 ... ORDER BY VectorDistance(...)`. Always write the `TOP`: without it the query tries to
return many more results, and costs more RUs and time than it needs to. Offset paging, grouping and the consistency level do not
rank anything.

**A vector index serves the distance queries on its path.** Without one, `VectorDistance` reads every vector. There are three types:

| Type | Search | Dimension limit | When to use it |
|---|---|---|---|
| `flat` | exact (brute force), 100% recall | 505 | small, focused searches |
| `quantizedFlat` | brute force over compressed vectors, recall slightly under 100% | 4,096 | recommended when a search covers 50,000 vectors or fewer |
| `diskANN` | approximate, high recall | 4,096 | the best choice when a search covers more than 50,000 vectors |

`quantizedFlat` and `diskANN` need at least 1,000 vectors; with fewer, Cosmos DB scans every vector instead. Quantizing and the
DiskANN graph exist to cut the RUs of a vector query, so when a vector query's RU charge spikes, the fix is the index type (for
example from `flat` to `quantizedFlat` or `diskANN`) and its tuning, not a composite index (that is for filters and sorts on
ordinary properties) and not Strong consistency (which makes reads cost more). The optional `quantizationByteSize` of a
`quantizedFlat` or `diskANN` index (1 to 512, chosen by the service if you leave it out) sets how coarse the quantizing is: a larger
value can mean more accurate results at a higher RU cost. Compare recall and the request charge on realistic embeddings before and
after any change; Learn warns that randomly generated vectors are a poor test.

**The vector policy and the vector index are fixed when the container is created.** The settings of an existing policy or index
cannot be changed in place: Learn's wording for the way out is to make a new container, or to drop the index and add it again with
the new settings. This section makes a second container to compare.

### Create a vector-enabled Cosmos DB container

There is nothing to switch on in the account: Cosmos DB for NoSQL has vector indexing and search by default. What the container
needs are two policies, and **both are set when the container is created**:

- [vector-embedding-policy.json](vector-embedding-policy.json) says what the numbers are: the property that holds them
  (`/embedding`), their type (`float32`), how closeness is measured (`cosine`: from -1 to +1, higher is closer) and their length
  (`dimensions`), which must equal the length from the previous lab.
- [indexing-policy.json](indexing-policy.json) adds the vector index, and leaves the vector path out of the normal index so
  inserts stay cheap. The index type here is `quantizedFlat`: `flat` cannot index 1,536 dimensions (its limit is 505), and
  `quantizedFlat` is recommended when a search covers 50,000 vectors or fewer. `quantizedFlat` and `diskANN` only start to index at
  1,000 vectors; below that Cosmos DB scans every vector, which is fine for five articles.

Put the two files side by side and check that they match: the vector policy names the path `/embedding`, and the vector index in
the indexing policy names the same path, `/embedding`. The same path is also in `excludedPaths`, which keeps the vector out of the
normal index.

If you move to a model with a different length, you create a new container and move the data. The partition key is `/id`, and the
container has its own throughput, because vector search is not supported on a shared-throughput database.

Create it with the Azure CLI, signed in as yourself, from the two policy files:

```bash
source .env                                # GROUP and ACCOUNT, written by setup.sh
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name articles --partition-key-path /id --throughput 400 \
  --vector-embeddings @vector-embedding-policy.json --idx @indexing-policy.json
```

The answer is JSON that describes the new container, with its `vectorEmbeddingPolicy` and its `vectorIndexes`.

If the Azure CLI says `unrecognized arguments: --vector-embeddings`, the extension `cosmosdb-preview` is installed and replaces
this command. Remove it with `az extension remove --name cosmosdb-preview`. Without that extension, update an older Azure CLI.
`start-at.sh` uses the same option.

The same from Python. Creating a container is a management operation, and Cosmos DB refuses it for a Microsoft Entra sign-in
through the Python SDK (a 403), so [02-create-vector-container.py](02-create-vector-container.py) uses the account key. Read it
into the environment for this one command; it is not saved in any file:

```bash
export COSMOS_KEY="$(az cosmosdb keys list --name "$ACCOUNT" --resource-group "$GROUP" --query primaryMasterKey --output tsv)"
python 02-create-vector-container.py
unset COSMOS_KEY
```

```text
Container     : articles
Vector policy : {'vectorEmbeddings': [{'path': '/embedding', ...}]}
Vector index  : [{'path': '/embedding', 'type': 'quantizedFlat'}]
```

#### The same container with a diskANN index

[indexing-policy-diskann.json](indexing-policy-diskann.json) is the same policy with one change: the vector index type is
`diskANN` instead of `quantizedFlat`. The vector policy file stays the same, so what changes is only how the container finds
neighbors; the data, the path and the distance function are the same. Create a second container with it, store the same
five articles, search, and delete it:

```bash
az cosmosdb sql container create --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name articles-diskann --partition-key-path /id --throughput 400 \
  --vector-embeddings @vector-embedding-policy.json --idx @indexing-policy-diskann.json
COSMOS_CONTAINER=articles-diskann python 03-store-embeddings.py
COSMOS_CONTAINER=articles-diskann python 04-search.py
az cosmosdb sql container delete --account-name "$ACCOUNT" --resource-group "$GROUP" \
  --database-name support --name articles-diskann --yes
```

(A value set in the shell wins over `.env`, so the `COSMOS_CONTAINER=` prefix points each script at the second container for that
one command.) The output of the search is the same kind as before. With five articles both containers scan every vector, because
five is under the 1,000 vectors that `quantizedFlat` and `diskANN` need, so this lab cannot show a difference between the two. The
difference shows only above 1,000 vectors, and Learn says randomly generated vectors are a poor test, so the lab does not fake a
large container.

### Generate and store document embeddings in Cosmos DB

```bash
python 03-store-embeddings.py
```

One embeddings request turns all five article texts into vectors, and each article is stored with its vector in the `embedding`
property. Before it saves anything, the script checks that it got one vector for each article, as long as the container's vector policy says:

```text
stored DOC-01: How to reset your password (list of <n> numbers)
stored DOC-02: How to configure two-factor authentication (list of <n> numbers)
...
```

In the portal, open **Data Explorer**, then `articles`, then **Items**, and open one article. The `embedding` property is an array of
numbers, one number per dimension. It is stored that way on purpose: the vector index reads a numeric array, and a Base64 string
would not be a vector at all.

Check that the numbers belong to the text: run `python 01-embed-one.py` (by itself it embeds the title of DOC-01) and compare its
first five numbers with the first five of DOC-01.

From here on the scripts sign in to Cosmos DB with `az login` and your data role, as `setup.sh` set it up.

**No model to deploy?** The repository holds no saved embeddings, so without a model you follow this lab and the search lab by
watching. [make-fixture.py](make-fixture.py) can save the embeddings of the five articles and of the question
"Forgot my login password" to `data/embeddings.json`, exactly as a deployment returned them (the file records which model).
The file exists only after you have run it with a deployment of your own:

```bash
python make-fixture.py
```

Without a model of your own, use `./setup.sh` and create the container with the command of the lab before:
`./start-at.sh store` would try to deploy the model.

With `data/embeddings.json` in place and `AZURE_OPENAI_ENDPOINT` left empty in `.env`, `03-store-embeddings.py` and
`04-search.py` read the vectors from the file and need no model. The fixture only answers its one saved question; ask anything
else and you need a deployment.

### Perform semantic similarity searches using Cosmos DB

```bash
python 04-search.py
python 04-search.py "I want to stop paying"
python 04-search.py --k 5
python 04-search.py "Will it rain tomorrow?"
```

"I want to stop paying" is the test of meaning: "Forgot my login password" shares the word password with the article it should
find.

The script embeds the question with the same model that embedded the articles, then runs one query:

```sql
SELECT TOP @k c.id, c.content, VectorDistance(c.embedding, @embedding) AS score
FROM c
ORDER BY VectorDistance(c.embedding, @embedding)
```

`VectorDistance` appears twice: in `SELECT` to show the score, in `ORDER BY` to rank by it. With `cosine`, a higher score is closer,
and the closest comes first. `ORDER BY` ranks and `TOP` cuts: `TOP` keeps the best three (`--k 5` keeps the best five, which with
five articles is all of them, ranked); always use it, or the search returns many more results and costs more
RUs. The output is the three nearest articles with their scores and the request charge of the query:

```text
Question: Forgot my login password

1. <score>  <id>  <content>
2. <score>  <id>  <content>
3. <score>  <id>  <content>

Request charge: <n.nn> RU
```

The password article should come first. The scores and the order of the other two come from your embedding model; they are not
fixed numbers.

For "Will it rain tomorrow?" three articles come back again, although none fits: `TOP` says how many, not how good. Compare the
first score with the one of the first search.

Run the same query once without `TOP`:

```bash
python 04-search.py --no-top
```

The Python library for Cosmos DB has a check that stops a vector search without `TOP` or `LIMIT` with an error that asks for one.
On a container as small as this one, you may get all five articles instead. On a container with many vectors, a query without
`TOP` would read and return far more, and cost many more RUs and much more time. That is why the `TOP` is always there.

## Clean up

```bash
az group delete --name rg-demo-ai200-vectors --yes --no-wait
```

**Coming back later?** `./setup.sh` makes the group, the Cosmos DB account and the database again. `./start-at.sh container`,
`store` or `search` also makes what the labs before yours make (the table above).

Cost: the container has 400 RU/s of its own, billed for every hour it exists, unless the account has the free-tier discount
(first 1000 RU/s free, one account per subscription, chosen when the account is created; `setup.sh` does not choose it). The
embedding deployment is billed by the tokens you send, so five short articles and a few questions cost very little. If you delete
the group and want to reuse the Foundry resource's name straight away, purge the deleted resource first
(`az cognitiveservices account purge`).
