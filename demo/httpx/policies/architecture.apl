# httpx layering, from its package structure: the client sits on top of the transports.
layer api        = "httpx/_api.py"
layer client     = "httpx/_client.py"
layer transports = "httpx/_transports/**"
deny transports -> client severity high
deny transports -> api severity critical
