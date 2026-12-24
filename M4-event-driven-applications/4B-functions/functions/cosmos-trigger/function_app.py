import logging

import azure.functions as func

app = func.FunctionApp()


# No create_lease_container_if_not_exists: a program that signs in with Microsoft Entra may not create containers.
@app.function_name(name="react_to_conversation")
@app.cosmos_db_trigger(arg_name="documents", database_name="support", container_name="conversations",
                       connection="CosmosConnection", lease_container_name="leases")
def react_to_conversation(documents: func.DocumentList):
    for doc in documents:
        logging.info("%s %s %s", doc["conversationId"], doc["id"], doc.get("status"))
