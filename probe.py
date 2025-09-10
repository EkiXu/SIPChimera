from model import SipClient
import argparse



if __name__ == "__main__":


    parser = argparse.ArgumentParser()
    parser.add_argument("--username", "-u", type=str, default="admin")
    parser.add_argument("--password", "-p", type=str, default="admin")
    parser.add_argument("--receiver", "-r", type=str, required=True)
    parser.add_argument("--domain", "-d", type=str, required=True)
    parser.add_argument("--port", "-P", type=int, default=5060)
    parser.add_argument("--type", "-t", type=str, default="text")
    parser.add_argument("--message", "-s", type=str, default="This is a probe message")
    args = parser.parse_args()

    sip_client = SipClient(args.domain, args.port)
    sip_client.set_auth(args.username, args.password)
    sip_client.connect()

    sip_client.no_cnonce = True

    #assert sip_client.sync_register(expires=30)


    if args.type == "text":
        sip_client.sync_message(args.receiver, args.message ,{"Content-Type": "text/plain","From": f"<sip:{args.username}@{args.domain}>",'Identity':'eyJhbGciOiJFUzI1NiIsInR5cCI6InBhc3Nwb3J0In0.eyJvcmlnIjoic2lwOmFsaWNlQGV4YW1wbGUub3JnIiwiZGVzdCI6InNpcDpib2JAZXhhbXBsZS5jb20iLCJpYXQiOjE3NTM3NzYyNzR9.-L-eNAkp7MIC8aaMawQVrh6TXwo8nk13LGufRUgifkF5JgFS562VyZvXDLdS2g_FNsKPBmn_-ZS5tRy0WhgZiw;info=<https://cert.example.org/passport.crt>;alg=ES256'})
    elif args.type == "call":
        sip_client.sync_invite(args.receiver,{"From": f"<sip:{args.username}@{args.domain}>"})
    else:
        raise ValueError(f"Invalid type: {args.type}")


    
    pass