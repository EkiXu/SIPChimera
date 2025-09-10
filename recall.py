from generator import Tree
import base64
import gzip
import argparse
import hashlib
from loguru import logger
import datetime

def message2seed(history_message:str) -> tuple[Tree,str]:
        msg = history_message.strip(" |")

        if not msg.startswith("H"):
            msg = msg[32+1:]

        if msg.find(" ") == -1:
            data = msg
        else:
            data = msg[:msg.index(" ")]
        #print(data)
        data = base64.b64decode(data)

        serialize_data = gzip.decompress(data)

        t = Tree(serialized_data=serialize_data.decode())

        return t,hashlib.md5(serialize_data).hexdigest()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    subparsers = parser.add_subparsers(dest="mode")

    text_parser = subparsers.add_parser("text")
    text_parser.add_argument("--history_file", "-f", type=str, required=True)
    text_parser.add_argument("--output_dir", "-o", type=str, default="solutions")

    call_parser = subparsers.add_parser("call")
    call_parser.add_argument("--time", "-t", type=str, required=True)
    call_parser.add_argument("--log_file", "-f", type=str, required=True)
    call_parser.add_argument("--output_dir", "-o", type=str, default="solutions")
    call_parser.add_argument("--delta", "-d", type=int, default=4)

    args = parser.parse_args()

    if args.mode == "text":
        lines = open(args.history_file, "r").readlines()
        for line in lines:
            if line.find("||H") != -1:
                message = line[line.find("||H"):line.find("||",line.find("||H")+3)+2]
                logger.info(f"Found message: {message}")    
                if len(message) < 4:
                    continue
                tree,seed_id = message2seed(message)
                logger.info(f"Found seed {seed_id}: {tree.dump().decode()}")
                with open(args.output_dir+"/"+seed_id+".json", "w") as f:
                    f.write(tree.serialize())
            else:
                pass
    elif args.mode == "call":
        '''
        2025-07-14 09:29:53.441 | INFO     | model.SipClient:fuzz_thread:945 - Fuzzing call seed: H4sIABHOdGgC/+1cXW/bNhT9K5mBdcBStc3D+uC4H17sLEKd2otT9GEt7hiLroTIkkJS2YIi/e0lVde2mq5BOpzbSOFTDMnh8SXPvbxf5PvOLM61zGgWC6Wl6XS3OqWZBzuPO/e3OirP3ZP3nXORujc9bYQyT92rRJORapFk1Zu5SLW0TyOZSiNpIdTpxlP73fNEJ0ZGGw9ncZJGSmb20V9rgKNJONBAgKsjG1V+/8BZmaaXby/vb0zRpB8iBejtHY32geO/UW8yjknSWir7H+EAOVekZEGk5RntjQ8P+7QBG9jvlJKazrUv5EFOZiYWMhBRpKD63//z1fgYiTB9PYVSLi8MjaAYGF7VmPUUz13HpEAXcoZcDXGi87Q08tVRiF10RXEiVVDY7dEyQJyVsvqMBF0BwulcWdBnZIVSF1AwJhy8IG7fKVUya+D+UtPSZwwYlfZk0lgum5isxlYfwFYBjuHGD7R8t5CZ0Tw+zkNa4jXcq1lKwTNpu2RNqFg0fMoqeQoXwzXS4tSEeYhDqeF0ETg1Hs9iuZB4Glvz2R9NDvo0CP8Ij2mbAnrQcD5X8gAlOGXiWG8Ej2fQLG5+vNQDD19p4evphHaQKBYAOfzBcf93ZFrJsOwdG/HKalU0gVNmSFvyFemiRBepuAhcPgbJCC6cszK3Xwu0UUn2Dgk0cKZ4iCQ5l6fntvyzyMh/DS1nrxDJTVy/5a+68WbQiin0O9qd2NGgo2+1dzvrceO1oqK1nq/Gehpv/8PrONgbj8YvfU3mB+di4fmKlWthWezCAdIsuQsONEa/rCXirCXxe/Q1SZ5J8LkMH4SRzExiLvAL1NCYtta9MPGdMte3eEyUnEul2FtlNnDb0StzRSBoiZGju2EaTgJ4Z4N1nWIpIqmgusoAsWb4vaVEDWf0JyGgqwLXk5XbFGfnQZkpaTfScxnRxkepZ6KwfxveSvEE7b7H6ETtDdZqB95tdd1PgKpFDRyItM1WWmBp9ClVElTdFnZALlu/SzVUaiEsV3DbQrm+IhKSH3xA+lNvqFigDXER55mkpKDcxBbTAQMhKzQ4L5wQTxgM4i5PESHOtSlyrj7hLoGxGBxrO2FAAYgOxtNjIp7eWrsujs9JNs/RFgeM8RyeAN8ksdD6n1xFjc/iuoWxGKmsbGegyxM9U8kJfv9Bjj8Xp9IuVIaNf4n2+y+G0+HLwfAIp65XDHZSdHk2Bl/Y860Wt7+M4xsHb3ujewtqn18U9Fa1gvZU9HyxyherfnCxatqSahXYnuLp1fZELEdk7bMqPquCznjAF0UnhfbBpg82/Uk1f1LNB5x3IOCsc3Bf5Qvfgnmd4+JmCZrMtuPDw6+1Iz4dHoZUYbbi5gt3ecznm8mIJZK9gxehfed50bZcI9aeRlufW/C5BfbcQo8JBjz+b48eP4LrT5eLXz4V4xtcfIPLbW1wYeht4ehrqTkGXoG8AnkF+h+NYRrYGdb6a6bW0YLJT2XmMvlch0F4AJmOS6yEaXIdpEW5980FqtaG5QigSItYZOWiumv0J/qZfiWibfqbfqEP+NN/30JHmnywe0Fc9/v4uqy/3afxSTIniyvN0BwoyBypkpcfAZ1fPNt+aQAA
        '''
        timestamp = datetime.datetime.strptime(args.time, "%Y-%m-%d_%H:%M:%S")
        logger.info(f"Timestamp: {timestamp}")

        delta = datetime.timedelta(seconds=args.delta)
        possible_time_range = [timestamp-delta,timestamp+delta]

        for line in open(args.log_file, "r").readlines():
            log_time = line.split("|")[0].strip()
            try:
                log_time = datetime.datetime.strptime(log_time, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                continue
            logger.info(f"Log time: {log_time}")
            if log_time > possible_time_range[1]:
                break
            if log_time < possible_time_range[0]:
                continue

            if line.find("Fuzzing call seed") == -1:
                continue
            message = line[line.find("Fuzzing call seed: ")+len("Fuzzing call seed: "):]

            logger.info(f"message: {message}")
            tree,seed_id = message2seed(message)
            logger.info(f"Found seed {seed_id}: {tree.dump().decode()}")
            with open(args.output_dir+"/"+seed_id+".json", "w") as f:
                f.write(tree.serialize())