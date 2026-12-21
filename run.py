"""Local launcher or container entry point. No registration or outbound requests."""
import argparse
import threading
import http.client
import json
from pathlib import Path
import webbrowser

from waitress import serve

from atlas.geo import Geography
from atlas.pipeline import reopen
from atlas.server import create_app


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8458)
    parser.add_argument("--open",action="store_true")
    parser.add_argument("--container",action="store_true",help="Bind the simulation to all interfaces for a managed container.")
    parser.add_argument("--hosted",action="store_true",help="Require secure session cookies behind HTTPS.")
    parser.add_argument("--private-run",type=Path)
    parser.add_argument("--layers",type=Path)
    args=parser.parse_args()
    if args.container and (args.private_run or args.layers or args.open):
        parser.error("Use the packaged simulation alone in the public container.")
    if args.hosted and not args.container:
        parser.error("Hosted mode requires --container behind an HTTPS proxy.")
    url=f"http://127.0.0.1:{args.port}"
    if args.open and not args.container and not args.private_run and not args.layers:
        # A second double-click reuses only a matching local demo. No redirects or proxy.
        conn=http.client.HTTPConnection("127.0.0.1",args.port,timeout=1.5)
        try:
            conn.request("GET","/health")
            health=json.loads(conn.getresponse().read(2048))
            if (isinstance(health,dict) and health.get("app")=="parcel-atlas-cme434"
                    and health.get("mode")=="simulation" and health.get("ok") is True):
                webbrowser.open(url)
                return
        except (OSError,ValueError,http.client.HTTPException):
            pass
        finally:
            conn.close()
    geo=Geography(args.layers) if args.layers else Geography()
    base=reopen(geo,args.private_run) if args.private_run else None
    app=create_app(geo=geo,base=base,allow_private=bool(args.private_run),hosted=args.hosted)
    host="0.0.0.0" if args.container else "127.0.0.1"
    print(f"Parcel Atlas | {url} | Press Ctrl+C to stop",flush=True)
    if args.open:
        threading.Timer(.9,lambda:webbrowser.open(url)).start()
    serve(app,host=host,port=args.port,threads=5,max_request_body_size=3400000)


if __name__=="__main__":
    main()
