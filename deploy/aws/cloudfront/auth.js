// Viewer request, TrueForge and the harness: the team password (basic auth), then pass the request on without it.
function handler(event) {
  var req = event.request;
  var h = req.headers.authorization;
  if (!h || h.value !== "Basic <base64 of user:password>") {
    return { statusCode: 401, statusDescription: "Unauthorized",
      headers: { "www-authenticate": { value: 'Basic realm="MSME Close Desk"' } } };
  }
  delete req.headers.authorization;
  return req;
}
