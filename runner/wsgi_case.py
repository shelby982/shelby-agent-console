"""One request in a sandboxed project copy. No TCP listener."""
import io, json, os, sys, contextlib
from wsgiref.util import setup_testing_defaults
from urllib.parse import urlsplit

def run():
    req=json.load(sys.stdin)
    uri=urlsplit(req["url"])
    body=req["body"].encode()
    env={}
    setup_testing_defaults(env)
    env.update(REQUEST_METHOD=req["method"],PATH_INFO=uri.path,QUERY_STRING=uri.query,
               CONTENT_TYPE=req["type"],CONTENT_LENGTH=str(len(body)),HTTP_HOST=uri.netloc)
    env["wsgi.input"]=io.BytesIO(body)
    env["wsgi.url_scheme"]="https"
    response={}
    output=io.BytesIO()
    def start(status,headers,exc_info=None):
        response["status"]=int(status.split()[0])
        return output.write
    sys.path.insert(0,os.getcwd())
    with contextlib.redirect_stdout(sys.stderr):
        from app import application
        iterator=application(env,start)
        try:
            for chunk in iterator:
                output.write(chunk)
                if output.tell()>65536:
                    raise ValueError("response too large")
        finally:
            if hasattr(iterator,"close"):
                iterator.close()
    response["data"]=json.loads(output.getvalue())
    print(json.dumps(response,allow_nan=False))

if __name__=="__main__":
    run()
