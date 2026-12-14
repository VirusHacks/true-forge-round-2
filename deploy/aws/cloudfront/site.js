// Viewer request, the web app on S3: the team password, then /clients -> /clients/index.html (a static export).
function handler(event) {
  var req = event.request;
  var h = req.headers.authorization;
  if (!h || h.value !== "Basic <base64 of user:password>") {
    return { statusCode: 401, statusDescription: "Unauthorized",
      headers: { "www-authenticate": { value: 'Basic realm="MSME Close Desk"' } } };
  }
  delete req.headers.authorization;
  var uri = req.uri;
  if (uri.endsWith("/")) { req.uri = uri + "index.html"; }
  else if (uri.split("/").pop().indexOf(".") === -1) { req.uri = uri + "/index.html"; }
  return req;
}
