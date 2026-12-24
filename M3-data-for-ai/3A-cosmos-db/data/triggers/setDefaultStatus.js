function setDefaultStatus() {
    var request = getContext().getRequest();
    var item = request.getBody();
    if (!("status" in item)) {
        item["status"] = "new";
    }
    request.setBody(item);
}
