import argparse
import os
import time

from model import SipClient,TestInput
from scheduler import SipScheduler,Seed
from threading import Thread
from constant import CORPUS_DIR,MUST_HAVE_SYMBOLS,FORZEN_SYMBOLS,MAX_PRIORITY
from utils import default_msg
from generator import Tree
from loguru import logger


def seed2headers(tree:Tree,fake_user:str,username:str,server_ip:str,port:int) -> dict[str,str]:
    raw_headers = tree.dump()
    raw_headers = raw_headers.replace(b"__FAKESENDER__",fake_user.encode("utf-8"))
    raw_headers = raw_headers.replace(b"__SENDER__",username.encode("utf-8"))
    raw_headers = raw_headers.replace(b"__HOST__",server_ip.encode("utf-8"))
    raw_headers = raw_headers.replace(b"__PORT__",str(port).encode("utf-8"))

    raw_headers = raw_headers.decode()

    headers = {}
    for header in raw_headers.split("\r\n"):
        if ":" in header:
            key,value = header.split(":",1)
            if key in headers:
                headers[key] += "\r\n" + header
            else:
                headers[key] = value

    return headers

if __name__ == "__main__":
    parser = argparse.ArgumentParser("SIPAnt, a SIP fuzzer fuzzing parsing ambiguity between User Agent and Proxy")
    parser.add_argument("--username","-u", type=str, default="attacker")
    parser.add_argument("--auth_username","-au", type=str)
    parser.add_argument("--password","-p", type=str, default="attacker")
    parser.add_argument("--fake_user","-f", type=str, default="admin")
    #parser.add_argument("--receiver","-r", type=str, required=True)
    parser.add_argument("--domain","-d", type=str, required=True)
    parser.add_argument("--server_ip","-s", type=str)
    parser.add_argument("--port","-P", type=int,default=5060)
    parser.add_argument("--method","-m", type=str, default="MESSAGE")
    parser.add_argument("--type","-t", type=str,choices=["text","call"], required=False)
    parser.add_argument("--limit", type=str, required=False)
    parser.add_argument("--corpus_dir","-c", type=str, default=CORPUS_DIR,required=False)
    parser.add_argument("--seed_dir","-sd", type=str, required=False)
    parser.add_argument('receivers', nargs='+', help='receivers')

    
    
    parser.add_argument("--log_file","-lf", type=str, default="logs/fuzz.log")
    parser.add_argument("--log_level","-l", type=str, choices=["DEBUG","INFO","WARNING","ERROR","CRITICAL"], default="DEBUG")
    parser.add_argument("--log_file_size","-ls", type=str, default="4 MB")

    args = parser.parse_args()

    logger.add(args.log_file,level=args.log_level,rotation=args.log_file_size)


    if args.corpus_dir is None and args.seed_dir is None:
        raise ValueError("Either corpus_dir or seed_dir must be provided")


    assert args.method in ["MESSAGE","INVITE","UPDATE","REGISTER","PUBLISH","REFER"]

    if args.method == "MESSAGE":
        if args.type is None:
            args.type = "text"
        assert args.type == "text"
    elif args.method == "INVITE" or args.method == "UPDATE" or args.method == "REFER":
        if args.type is None:
            args.type = "call"
        assert args.type == "call"
    elif args.method == "REGISTER" or args.method == "PUBLISH" :
        assert args.type in ["text","call"]

    username = args.username
    auth_username = args.auth_username
    password = args.password
    fake_user = args.fake_user
    domain = args.domain
    if args.server_ip is None:
        server_ip = domain
    else:
        server_ip = args.server_ip
    port = args.port

    # Fuzzing Loop
    start_time = time.time()
    client = SipClient(server_ip, port,time_out=1)
    

    client.set_auth(username, password, auth_username)
    client.connect()
    
    fuzz_scheduler = SipScheduler(args.corpus_dir,must_have_token_list=MUST_HAVE_SYMBOLS,frozen_symbol=FORZEN_SYMBOLS)

    fuzz_thread = Thread(target=client.fuzz_thread,args=(fuzz_scheduler,))
    fuzz_thread.start()


    if args.seed_dir is not None:
        for seed_file in os.listdir(args.seed_dir):
            seed_data = open(args.seed_dir+"/"+seed_file, "rb").read()
            tree = Tree(serialized_data=seed_data)
            seed = Seed(tree=tree,priority=0)
            headers = seed2headers(tree,fake_user,username,server_ip,port)
            if args.method == "MESSAGE":
                headers["Content-Type"] = "text/plain"
                body_msg = default_msg(testcase=tree)
                test_input = TestInput(method=args.method,priority=0,headers=headers,body=body_msg,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
            else:
                test_input = TestInput(method=args.method,priority=0,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
                client.fuzzing_queue.put(test_input)

        end_input = TestInput(method="TESTEND",priority=MAX_PRIORITY+1,headers={},receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        client.fuzzing_queue.put(end_input)
        fuzz_thread.join()
        exit(0)

    if args.limit is not None:
        limit = int(args.limit)
    else:
        limit = None

    while limit is None or limit > 0:
        # seed_id, seed = fuzz_scheduler.get_next_message(method=args.method,receiver=username,sender=fake_user,fake_sender=fake_user,sip_server=server_ip,sip_server_port=port)

        seed = fuzz_scheduler.get_next_seed()

        headers = seed2headers(seed.tree,fake_user,username,server_ip,port)

        if args.method == "MESSAGE":
            headers["Content-Type"] = "text/plain"
            body_msg = default_msg(testcase=seed.tree)
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,body=body_msg,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "INVITE":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "UPDATE":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "REGISTER":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "PUBLISH":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "REINVITE":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        elif args.method == "REFER":
            test_input = TestInput(method=args.method,priority=seed.priority,headers=headers,receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)

        if client.fuzzing_queue.qsize() > 20:
            time.sleep(1)

        client.fuzzing_queue.put(test_input)

        if limit is not None:
            logger.info(f"Generated {int(args.limit) - limit} / {args.limit} testcases")

        if limit is not None:   
            limit -= 1


    # Send a TESTEND message to the server to indicate the end of the fuzzing
    if limit is not None:
        test_input = TestInput(method="TESTEND",priority=MAX_PRIORITY+1,headers={},receivers=args.receivers,type=args.type,fake_sender=fake_user,seed=seed)
        client.fuzzing_queue.put(test_input)
        fuzz_thread.join()

    end_time = time.time()
    logger.info(f"Fuzzing time: {end_time - start_time} seconds")